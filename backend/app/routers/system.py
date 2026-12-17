import time

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from ..config import settings
from ..db import SessionLocal
from ..deps import current_user, get_bus, require_operator
from ..logging_setup import ring_handler
from ..security import Principal
from .camera import active_streams

router = APIRouter(tags=["system"])


@router.get("/api/health")
def health():
    """Liveness: süreç ayakta mı? (Docker healthcheck)"""
    return {"status": "ok"}


def _db_ok() -> tuple[bool, str]:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            return True, db.bind.dialect.name
    except Exception:
        return False, ""


@router.get("/api/system/status")
async def status(request: Request, bus=Depends(get_bus), _: Principal = Depends(current_user)):
    """Readiness ve temel metrikler. `instance` alanı, isteğe hangi API kopyasının
    yanıt verdiğini gösterir (yük dengeleme gözlemi)."""
    db_ok, engine = await run_in_threadpool(_db_ok)
    snap = await bus.get_snapshot()
    age = time.time() - snap["ts"] if snap["ts"] else None
    runtime = request.app.state.runtime
    sim_ok = age is not None and age < settings.snapshot_stale_s
    return {
        "version": settings.version,
        "instance": settings.instance,
        "ready": db_ok and sim_ok and await bus.ping(),
        "uptime_s": round(time.time() - request.app.state.started_at),
        "database": "ok" if db_ok else "error",
        "database_engine": engine,
        "bus": bus.kind,
        "bus_ok": await bus.ping(),
        "simulator": "local" if runtime else "remote",
        "snapshot_age_s": round(age, 2) if age is not None else None,
        "ws_clients": bus.subscriber_count,
        "camera_streams": active_streams(),
        "dropped_messages": bus.dropped,
        "vehicles": len(snap["vehicles"]),
        "last_tick_ms": round(runtime.last_tick_ms, 2) if runtime else None,
    }


@router.get("/api/system/logs")
def logs(
    limit: int = Query(100, ge=1, le=500),
    level: str | None = None,
    _: Principal = Depends(require_operator),
):
    records = list(ring_handler.records)
    if level:
        records = [r for r in records if r["level"] == level.upper()]
    return records[-limit:][::-1]


@router.get("/metrics", include_in_schema=False)
def metrics():
    """Prometheus kazıma uç noktası. nginx dışarı açmaz; yalnızca iç ağdan erişilir."""
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)
