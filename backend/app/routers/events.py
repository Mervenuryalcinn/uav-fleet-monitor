from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Event
from ..schemas import EventOut
from ..security import Principal

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[EventOut])
def list_events(
    limit: int = Query(50, ge=1, le=500),
    level: Literal["info", "warning", "critical"] | None = None,
    vehicle_id: str | None = None,
    db: Session = Depends(get_db),
    _: Principal = Depends(current_user),
):
    q = select(Event).order_by(Event.id.desc()).limit(limit)
    if level:
        q = q.where(Event.level == level)
    if vehicle_id:
        q = q.where(Event.vehicle_id == vehicle_id)
    return db.scalars(q).all()
