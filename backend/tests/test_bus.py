import asyncio
import os

import fakeredis
import pytest

from app.bus import InMemoryBus, RedisBus


async def _roundtrip(bus):
    sub = await bus.subscribe("telemetry")
    await asyncio.sleep(0.05)
    await bus.publish("telemetry", {"n": 1})
    msg = await asyncio.wait_for(sub.get(), 2)
    await bus.set_snapshot([{"id": "IHA-01"}])
    snap = await bus.get_snapshot()
    sub.close()
    await bus.close()
    return msg, snap


def test_inmemory_bus_roundtrip():
    msg, snap = asyncio.run(_roundtrip(InMemoryBus()))
    assert msg == {"n": 1}
    assert snap["vehicles"][0]["id"] == "IHA-01"


def test_redis_bus_roundtrip():
    msg, snap = asyncio.run(_roundtrip(RedisBus(client=fakeredis.FakeAsyncRedis(decode_responses=True))))
    assert msg == {"n": 1}
    assert snap["vehicles"][0]["id"] == "IHA-01" and snap["ts"] > 0


def test_slow_subscriber_drops_oldest():
    async def run():
        bus = InMemoryBus(queue_size=3)
        sub = await bus.subscribe("telemetry")
        for i in range(5):
            await bus.publish("telemetry", i)
        got = [await sub.get() for _ in range(3)]
        return got, bus.dropped

    got, dropped = asyncio.run(run())
    assert got == [2, 3, 4]
    assert dropped == 2


@pytest.mark.skipif(not os.getenv("REDIS_TEST_URL"), reason="gerçek Redis yok (CI'da çalışır)")
def test_real_redis_two_processes_share_messages():
    """İki ayrı RedisBus (iki süreci temsil eder) aynı kanalı paylaşır."""
    async def run():
        a, b = RedisBus(os.environ["REDIS_TEST_URL"]), RedisBus(os.environ["REDIS_TEST_URL"])
        sub = await b.subscribe("commands")
        await asyncio.sleep(0.1)
        await a.publish("commands", {"type": "rtl", "vehicle_id": "IHA-01"})
        msg = await asyncio.wait_for(sub.get(), 2)
        await a.set_snapshot([{"id": "IHA-02"}])
        snap = await b.get_snapshot()
        await a.close()
        await b.close()
        return msg, snap

    msg, snap = asyncio.run(run())
    assert msg["vehicle_id"] == "IHA-01"
    assert snap["vehicles"][0]["id"] == "IHA-02"
