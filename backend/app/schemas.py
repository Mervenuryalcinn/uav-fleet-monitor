from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["idle", "patrol", "mission", "returning", "charging"]
Level = Literal["info", "warning", "critical"]


class VehicleState(BaseModel):
    id: str
    name: str
    model: str
    lat: float
    lon: float
    alt_m: float
    speed_kmh: float
    heading_deg: float
    battery_pct: float
    link_quality: float
    status: Status
    waypoints: list[tuple[float, float]] = []
    home: tuple[float, float]


class TelemetryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ts: datetime
    lat: float
    lon: float
    alt_m: float
    speed_kmh: float
    battery_pct: float
    link_quality: float
    status: str


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    ts: datetime
    vehicle_id: str | None
    level: Level
    code: str
    message: str


class Waypoint(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class MissionIn(BaseModel):
    waypoints: list[Waypoint] = Field(min_length=1, max_length=20)


class MissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: str
    created_at: datetime
    waypoints: list
    status: str


class TcpCheckIn(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(ge=1, le=65535)
    timeout_s: float = Field(default=2.0, gt=0, le=10)


class DnsCheckIn(BaseModel):
    hostname: str = Field(min_length=1, max_length=253)


class HttpCheckIn(BaseModel):
    url: str = Field(pattern=r"^https?://", max_length=2048)
    timeout_s: float = Field(default=3.0, gt=0, le=10)


class CheckResult(BaseModel):
    ok: bool
    latency_ms: float | None = None
    detail: str
    data: dict | list | None = None
