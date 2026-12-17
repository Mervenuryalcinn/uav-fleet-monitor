import asyncio
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal, get_db
from ..deps import audit, client_ip, current_user, get_bus, require_operator
from ..models import Mission, TelemetryPoint, Vehicle
from ..schemas import MissionIn, MissionOut, TelemetryOut, VehicleState
from ..security import Principal
from ..simulator import distance_km

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])


async def snapshot_vehicles(bus) -> list[dict]:
    return (await bus.get_snapshot())["vehicles"]


async def find_vehicle(bus, vehicle_id: str) -> dict:
    for v in await snapshot_vehicles(bus):
        if v["id"] == vehicle_id:
            return v
    raise HTTPException(404, f"Araç bulunamadı: {vehicle_id}")


@router.get("", response_model=list[VehicleState])
async def list_vehicles(bus=Depends(get_bus), _: Principal = Depends(current_user)):
    return await snapshot_vehicles(bus)


@router.get("/{vehicle_id}", response_model=VehicleState)
async def get_vehicle(vehicle_id: str, bus=Depends(get_bus), _: Principal = Depends(current_user)):
    return await find_vehicle(bus, vehicle_id)


@router.get("/{vehicle_id}/history", response_model=list[TelemetryOut])
def history(
    vehicle_id: str,
    minutes: int = Query(15, ge=1, le=24 * 60),
    limit: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
    _: Principal = Depends(current_user),
):
    if db.get(Vehicle, vehicle_id) is None:
        raise HTTPException(404, f"Araç bulunamadı: {vehicle_id}")
    since = datetime.now(UTC) - timedelta(minutes=minutes)
    rows = db.scalars(
        select(TelemetryPoint)
        .where(TelemetryPoint.vehicle_id == vehicle_id, TelemetryPoint.ts >= since)
        .order_by(TelemetryPoint.ts.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def _save_mission(vehicle_id: str, points: list[list[float]]) -> Mission:
    with SessionLocal() as db:
        m = Mission(vehicle_id=vehicle_id, waypoints=points, status="sent")
        db.add(m)
        db.commit()
        return m


@router.post("/{vehicle_id}/mission", response_model=MissionOut, status_code=202)
async def create_mission(
    vehicle_id: str,
    body: MissionIn,
    request: Request,
    bus=Depends(get_bus),
    user: Principal = Depends(require_operator),
):
    """Görevi doğrular, kaydeder ve simülatöre komut olarak iletir.

    202 Accepted döner: komut kuyruğa alındı; uygulandığında `MISSION_STARTED`
    olayı WebSocket'ten gelir.
    """
    v = await find_vehicle(bus, vehicle_id)
    if v["status"] == "charging" and v["battery_pct"] < 50:
        raise HTTPException(409, f"{v['name']} şarjda (%{v['battery_pct']:.0f}). En az %50 gerekli.")
    home_lat, home_lon = v["home"]
    for i, wp in enumerate(body.waypoints, start=1):
        d = distance_km(home_lat, home_lon, wp.lat, wp.lon)
        if d > settings.max_mission_range_km:
            raise HTTPException(
                422, f"{i}. nokta üsse {d:.1f} km uzakta; azami menzil {settings.max_mission_range_km:.0f} km."
            )
    points = [[wp.lat, wp.lon] for wp in body.waypoints]
    mission = await asyncio.to_thread(_save_mission, vehicle_id, points)
    await bus.publish("commands", {"type": "mission", "vehicle_id": vehicle_id, "waypoints": points,
                                   "by": user.username})
    await asyncio.to_thread(audit, user.username, "mission", f"{vehicle_id} ({len(points)} nokta)",
                            client_ip(request))
    return mission


@router.post("/{vehicle_id}/rtl", status_code=202)
async def return_to_launch(
    vehicle_id: str, request: Request, bus=Depends(get_bus), user: Principal = Depends(require_operator)
):
    v = await find_vehicle(bus, vehicle_id)
    if v["status"] in {"charging", "returning"}:
        raise HTTPException(409, f"{v['name']} zaten üste ya da üsse dönüyor.")
    await bus.publish("commands", {"type": "rtl", "vehicle_id": vehicle_id, "by": user.username})
    await asyncio.to_thread(audit, user.username, "rtl", vehicle_id, client_ip(request))
    return {"accepted": True}
