"""Filo telemetri simülatörü.

Gerçek araç yerine, her biri basit bir durum makinesi olan sanal İHA'lar üretir:

    patrol ──(batarya < %25)──> returning ──(üsse vardı)──> charging ──(%100)──> patrol
    patrol/idle ──(görev gönderildi)──> mission ──(son noktaya vardı)──> patrol

Bu modül I/O yapmaz; yalnızca durum üretir. Yayın ve kalıcılık main.py'deki
döngüde yapılır. Böylece simülatör kolayca test edilebilir.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

EARTH_KM_PER_DEG = 111.32
LOW_BATTERY = 25.0
LINK_DEGRADED = 40.0

MODELS = ["Keşif-S", "Keşif-M", "Gözcü-L"]


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine mesafesi (km)."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


@dataclass
class SimEvent:
    vehicle_id: str
    level: str
    code: str
    message: str


@dataclass
class SimVehicle:
    id: str
    name: str
    model: str
    home_lat: float
    home_lon: float
    lat: float
    lon: float
    cruise_kmh: float
    alt_m: float = 0.0
    speed_kmh: float = 0.0
    heading_deg: float = 0.0
    battery_pct: float = 100.0
    link_quality: float = 100.0
    status: str = "idle"
    waypoints: list[tuple[float, float]] = field(default_factory=list)
    wp_index: int = 0
    _link_flag: bool = False

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "model": self.model,
            "lat": round(self.lat, 6),
            "lon": round(self.lon, 6),
            "alt_m": round(self.alt_m, 1),
            "speed_kmh": round(self.speed_kmh, 1),
            "heading_deg": round(self.heading_deg, 1),
            "battery_pct": round(self.battery_pct, 1),
            "link_quality": round(self.link_quality, 1),
            "status": self.status,
            "waypoints": [(round(a, 6), round(b, 6)) for a, b in self.waypoints[self.wp_index:]],
            "home": (self.home_lat, self.home_lon),
        }


class FleetSimulator:
    def __init__(self, base_lat: float, base_lon: float, count: int = 5,
                 speedup: float = 10.0, seed: int | None = None) -> None:
        self.base_lat = base_lat
        self.base_lon = base_lon
        self.speedup = speedup
        self.rng = random.Random(seed)
        self.tick_count = 0
        self.vehicles: dict[str, SimVehicle] = {}
        for i in range(count):
            vid = f"IHA-{i + 1:02d}"
            v = SimVehicle(
                id=vid,
                name=f"İHA {i + 1:02d}",
                model=MODELS[i % len(MODELS)],
                home_lat=base_lat,
                home_lon=base_lon,
                lat=base_lat,
                lon=base_lon,
                cruise_kmh=self.rng.uniform(110, 170),
                battery_pct=self.rng.uniform(55, 100),
            )
            self._start_patrol(v)
            self.vehicles[vid] = v

    # ---- komutlar -------------------------------------------------------
    def assign_mission(self, vehicle_id: str, waypoints: list[tuple[float, float]]) -> SimEvent:
        v = self.vehicles[vehicle_id]
        v.waypoints = list(waypoints)
        v.wp_index = 0
        v.status = "mission"
        return SimEvent(v.id, "info", "MISSION_STARTED",
                        f"{v.name}: {len(waypoints)} noktalı görev başladı")

    def return_to_base(self, vehicle_id: str) -> SimEvent:
        v = self.vehicles[vehicle_id]
        self._go_home(v)
        return SimEvent(v.id, "info", "RTL", f"{v.name}: üsse dönüş komutu alındı")

    # ---- iç mantık -------------------------------------------------------
    def _random_point(self, radius_km: float) -> tuple[float, float]:
        r = radius_km * math.sqrt(self.rng.random())
        theta = self.rng.uniform(0, 2 * math.pi)
        dlat = (r * math.cos(theta)) / EARTH_KM_PER_DEG
        dlon = (r * math.sin(theta)) / (EARTH_KM_PER_DEG * math.cos(math.radians(self.base_lat)))
        return self.base_lat + dlat, self.base_lon + dlon

    def _start_patrol(self, v: SimVehicle) -> None:
        v.waypoints = [self._random_point(self.rng.uniform(8, 28)) for _ in range(4)]
        v.wp_index = 0
        v.status = "patrol"

    def _go_home(self, v: SimVehicle) -> None:
        v.waypoints = [(v.home_lat, v.home_lon)]
        v.wp_index = 0
        v.status = "returning"

    def _move(self, v: SimVehicle, dt_s: float) -> bool:
        """Aracı aktif hedefe doğru ilerletir. Hedefe varıldıysa True döner."""
        target = v.waypoints[v.wp_index]
        remaining = distance_km(v.lat, v.lon, *target)
        step = v.cruise_kmh * dt_s / 3600.0
        v.heading_deg = bearing_deg(v.lat, v.lon, *target)
        if remaining <= step:
            v.lat, v.lon = target
            return True
        rad = math.radians(v.heading_deg)
        v.lat += step * math.cos(rad) / EARTH_KM_PER_DEG
        v.lon += step * math.sin(rad) / (EARTH_KM_PER_DEG * math.cos(math.radians(v.lat)))
        return False

    def step(self, dt_s: float) -> list[SimEvent]:
        """Simülasyonu dt_s gerçek saniye kadar ilerletir, oluşan olayları döndürür."""
        sim_dt = dt_s * self.speedup
        self.tick_count += 1
        events: list[SimEvent] = []

        for v in self.vehicles.values():
            if v.status == "charging":
                v.speed_kmh, v.alt_m = 0.0, 0.0
                v.battery_pct = min(100.0, v.battery_pct + 0.5 * sim_dt)
                if v.battery_pct >= 100.0:
                    self._start_patrol(v)
                    events.append(SimEvent(v.id, "info", "PATROL_STARTED", f"{v.name}: şarj tamam, devriyeye çıktı"))
            else:
                arrived = self._move(v, sim_dt)
                v.speed_kmh = v.cruise_kmh + self.rng.uniform(-4, 4)
                v.alt_m = max(0.0, min(3000.0, (v.alt_m or 1200) + self.rng.uniform(-15, 15)))
                v.battery_pct = max(0.0, v.battery_pct - 0.012 * sim_dt)

                if arrived:
                    v.wp_index += 1
                    if v.wp_index >= len(v.waypoints):
                        if v.status == "returning":
                            v.status, v.waypoints, v.wp_index = "charging", [], 0
                            events.append(SimEvent(v.id, "info", "LANDED", f"{v.name}: üsse indi, şarj ediliyor"))
                        elif v.status == "mission":
                            events.append(SimEvent(v.id, "info", "MISSION_DONE", f"{v.name}: görev tamamlandı"))
                            self._start_patrol(v)
                        else:
                            self._start_patrol(v)

                if v.battery_pct < LOW_BATTERY and v.status in {"patrol", "mission"}:
                    self._go_home(v)
                    events.append(SimEvent(v.id, "warning", "LOW_BATTERY",
                                           f"{v.name}: batarya %{v.battery_pct:.0f}, üsse dönüyor"))

            # Bağlantı kalitesi mesafeyle düşer, üzerine gürültü eklenir
            d = distance_km(v.lat, v.lon, v.home_lat, v.home_lon)
            v.link_quality = max(0.0, min(100.0, 100 - d * 1.6 + self.rng.uniform(-6, 6)))
            if v.link_quality < LINK_DEGRADED and not v._link_flag:
                v._link_flag = True
                events.append(SimEvent(v.id, "critical", "LINK_DEGRADED",
                                       f"{v.name}: veri bağı zayıf (%{v.link_quality:.0f})"))
            elif v.link_quality > LINK_DEGRADED + 10 and v._link_flag:
                v._link_flag = False
                events.append(SimEvent(v.id, "info", "LINK_RESTORED", f"{v.name}: veri bağı normale döndü"))

        return events

    def snapshot(self) -> list[dict]:
        return [v.snapshot() for v in self.vehicles.values()]
