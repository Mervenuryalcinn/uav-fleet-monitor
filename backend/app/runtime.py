"""Simülatörü çalıştıran arka plan servisi.

Görevleri:
  * her tikte simülasyonu ilerletmek, anlık görüntüyü (snapshot) güncellemek
    ve `telemetry` konusuna yayınlamak,
  * `commands` konusunu dinleyip görev / üsse dönüş komutlarını uygulamak,
  * olayları ve belirli aralıklarla telemetriyi veritabanına yazmak.

Tek süreçli kurulumda API ile aynı süreçte, Redis'li kurulumda ayrı bir
worker'da (app/worker.py) çalışır. Kod iki durumda da aynıdır.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from .config import settings
from .db import SessionLocal
from .metrics import EVENTS, TICK_SECONDS
from .models import Event, TelemetryPoint, Vehicle
from .simulator import FleetSimulator, SimEvent

log = logging.getLogger("fleet.runtime")


class FleetRuntime:
    def __init__(self, sim: FleetSimulator, bus) -> None:
        self.sim = sim
        self.bus = bus
        self.started_at = time.time()
        self.last_tick_ms = 0.0
        self._tasks: list[asyncio.Task] = []

    # ---- yaşam döngüsü ---------------------------------------------------
    def seed_vehicles(self) -> None:
        for v in self.sim.vehicles.values():
            with SessionLocal() as db:
                if db.get(Vehicle, v.id) is not None:
                    continue
                db.add(Vehicle(id=v.id, name=v.name, model=v.model, home_lat=v.home_lat, home_lon=v.home_lon))
                try:
                    db.commit()
                except IntegrityError:  # başka bir süreç aynı anda ekledi
                    db.rollback()

    async def start(self) -> None:
        self.seed_vehicles()
        await self.bus.set_snapshot(self.sim.snapshot())
        commands = await self.bus.subscribe("commands")
        self._tasks = [
            asyncio.create_task(self._loop(), name="fleet-loop"),
            asyncio.create_task(self._command_loop(commands), name="fleet-commands"),
        ]
        log.info("Simülatör başladı: %d araç, tik=%.2fs, bus=%s",
                 len(self.sim.vehicles), settings.tick_seconds, self.bus.kind)

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            try:
                await t
            except asyncio.CancelledError:
                pass
        log.info("Simülatör durdu")

    # ---- komutlar -------------------------------------------------------
    def apply_command(self, cmd: dict) -> list[SimEvent]:
        vid = cmd.get("vehicle_id")
        if vid not in self.sim.vehicles:
            log.warning("Bilinmeyen araç için komut yok sayıldı: %s", vid)
            return []
        by = cmd.get("by", "?")
        if cmd.get("type") == "mission":
            points = [tuple(p) for p in cmd["waypoints"]]
            ev = self.sim.assign_mission(vid, points)
        elif cmd.get("type") == "rtl":
            ev = self.sim.return_to_base(vid)
        else:
            log.warning("Bilinmeyen komut: %s", cmd.get("type"))
            return []
        ev.message += f" ({by})"
        return [ev]

    async def _command_loop(self, sub) -> None:
        while True:
            cmd = await sub.get()
            try:
                events = self.apply_command(cmd)
                if events:
                    await self.bus.set_snapshot(self.sim.snapshot())
                    await self.emit(events)
            except Exception:
                log.exception("Komut işlenemedi: %r", cmd)

    # ---- olaylar ve kalıcılık ---------------------------------------------
    @staticmethod
    def _store_events(events: list[SimEvent]) -> list[dict]:
        out = []
        with SessionLocal() as db:
            for e in events:
                row = Event(vehicle_id=e.vehicle_id, level=e.level, code=e.code, message=e.message)
                db.add(row)
                db.flush()
                out.append({
                    "id": row.id, "ts": row.ts.isoformat(), "vehicle_id": e.vehicle_id,
                    "level": e.level, "code": e.code, "message": e.message,
                })
            db.commit()
        return out

    async def emit(self, events: list[SimEvent]) -> None:
        payloads = await asyncio.to_thread(self._store_events, events)
        for p in payloads:
            EVENTS.labels(p["level"], p["code"]).inc()
            log.log(logging.WARNING if p["level"] != "info" else logging.INFO, "[%s] %s", p["code"], p["message"])
            await self.bus.publish("events", {"type": "event", "event": p})

    @staticmethod
    def _persist(snapshot: list[dict]) -> None:
        now = datetime.now(UTC)
        with SessionLocal() as db:
            db.add_all(
                TelemetryPoint(
                    vehicle_id=s["id"], ts=now, lat=s["lat"], lon=s["lon"], alt_m=s["alt_m"],
                    speed_kmh=s["speed_kmh"], heading_deg=s["heading_deg"],
                    battery_pct=s["battery_pct"], link_quality=s["link_quality"], status=s["status"],
                )
                for s in snapshot
            )
            db.commit()

    async def _loop(self) -> None:
        dt = settings.tick_seconds
        while True:
            t0 = time.perf_counter()
            try:
                events = self.sim.step(dt)
                snap = self.sim.snapshot()
                await self.bus.set_snapshot(snap)
                await self.bus.publish("telemetry", {
                    "type": "telemetry",
                    "ts": datetime.now(UTC).isoformat(),
                    "vehicles": snap,
                })
                if events:
                    await self.emit(events)
                if self.sim.tick_count % settings.persist_every == 0:
                    await asyncio.to_thread(self._persist, snap)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Simülasyon tikinde hata")
            elapsed = time.perf_counter() - t0
            self.last_tick_ms = elapsed * 1000
            TICK_SECONDS.observe(elapsed)
            await asyncio.sleep(max(0.0, dt - elapsed))


def build_runtime(bus) -> FleetRuntime:
    sim = FleetSimulator(settings.base_lat, settings.base_lon, settings.vehicle_count, settings.sim_speedup)
    return FleetRuntime(sim, bus)
