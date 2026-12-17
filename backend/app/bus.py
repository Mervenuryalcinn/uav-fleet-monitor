"""Mesaj katmanı (pub/sub + son durum anlık görüntüsü).

İki uygulama aynı arayüzü sunar:

* InMemoryBus  tek süreç; geliştirme ve testler için, bağımlılık yok.
* RedisBus     çok süreç; simülatör ayrı bir worker'da, API birden çok kopya
               halinde çalışabilir. Her süreç Redis'e TEK bir pub/sub
               bağlantısı açar ve gelen mesajları kendi içinde yerel
               abonelere dağıtır (fan-out).

Konular (topic):
    telemetry   simülatör -> istemciler   her tikte filo durumu
    events      simülatör -> istemciler   olay bildirimi
    commands    API -> simülatör          görev, üsse dönüş

Geri basınç: her abonenin kuyruğu sınırlıdır. Dolarsa en eski mesaj atılır
ve `dropped` sayacı artar. Yavaş bir istemci sistemi yavaşlatamaz.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict
from typing import Any

log = logging.getLogger("fleet.bus")


class Subscription:
    def __init__(self, bus: InMemoryBus, queue: asyncio.Queue) -> None:
        self._bus = bus
        self._queue = queue

    async def get(self) -> Any:
        return await self._queue.get()

    def close(self) -> None:
        self._bus._remove(self._queue)


class InMemoryBus:
    kind = "memory"

    def __init__(self, queue_size: int = 100) -> None:
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._queue_size = queue_size
        self._snapshot: dict = {"ts": 0.0, "vehicles": []}
        self.dropped = 0

    async def publish(self, topic: str, message: Any) -> None:
        self._fanout(topic, message)

    def _fanout(self, topic: str, message: Any) -> None:
        for q in list(self._subs.get(topic, ())):
            if q.full():
                try:
                    q.get_nowait()
                    self.dropped += 1
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(message)

    async def subscribe(self, *topics: str) -> Subscription:
        q: asyncio.Queue = asyncio.Queue(maxsize=self._queue_size)
        for t in topics:
            self._subs[t].add(q)
        return Subscription(self, q)

    def _remove(self, q: asyncio.Queue) -> None:
        for subs in self._subs.values():
            subs.discard(q)

    @property
    def subscriber_count(self) -> int:
        """Canlı yayın (telemetry) abonesi olan istemci sayısı."""
        return len(self._subs.get("telemetry", ()))

    async def set_snapshot(self, vehicles: list[dict]) -> None:
        self._snapshot = {"ts": time.time(), "vehicles": vehicles}

    async def get_snapshot(self) -> dict:
        return self._snapshot

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        pass


class RedisBus:
    kind = "redis"
    PREFIX = "fleet:"
    SNAPSHOT_KEY = "fleet:snapshot"

    def __init__(self, url: str | None = None, client: Any = None, queue_size: int = 100) -> None:
        if client is None:
            import redis.asyncio as redis

            client = redis.from_url(url, decode_responses=True)
        self.r = client
        self._local = InMemoryBus(queue_size)
        self._pubsub = None
        self._topics: set[str] = set()
        self._reader: asyncio.Task | None = None

    @property
    def dropped(self) -> int:
        return self._local.dropped

    @property
    def subscriber_count(self) -> int:
        return self._local.subscriber_count

    async def publish(self, topic: str, message: Any) -> None:
        await self.r.publish(self.PREFIX + topic, json.dumps(message))

    async def subscribe(self, *topics: str) -> Subscription:
        new = set(topics) - self._topics
        if new:
            if self._pubsub is None:
                self._pubsub = self.r.pubsub()
            await self._pubsub.subscribe(*(self.PREFIX + t for t in new))
            self._topics |= new
            if self._reader is None:
                self._reader = asyncio.create_task(self._read(), name="redis-reader")
        return await self._local.subscribe(*topics)

    async def _read(self) -> None:
        while True:
            try:
                msg = await self._pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("type") == "message":
                    channel = msg["channel"]
                    if isinstance(channel, bytes):
                        channel = channel.decode()
                    self._local._fanout(channel.removeprefix(self.PREFIX), json.loads(msg["data"]))
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Redis okuma hatası, 1 sn sonra yeniden denenecek")
                await asyncio.sleep(1)

    async def set_snapshot(self, vehicles: list[dict]) -> None:
        payload = json.dumps({"ts": time.time(), "vehicles": vehicles})
        await self.r.set(self.SNAPSHOT_KEY, payload, ex=30)

    async def get_snapshot(self) -> dict:
        raw = await self.r.get(self.SNAPSHOT_KEY)
        return json.loads(raw) if raw else {"ts": 0.0, "vehicles": []}

    async def ping(self) -> bool:
        try:
            return bool(await self.r.ping())
        except Exception:
            return False

    async def close(self) -> None:
        if self._reader:
            self._reader.cancel()
        if self._pubsub is not None:
            await self._pubsub.aclose()
        await self.r.aclose()


def create_bus(redis_url: str) -> InMemoryBus | RedisBus:
    return RedisBus(redis_url) if redis_url else InMemoryBus()
