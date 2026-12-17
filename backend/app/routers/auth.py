import asyncio
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..deps import audit, client_ip, current_user, require_operator
from ..metrics import LOGIN_ATTEMPTS
from ..models import AuditLog, User
from ..security import DUMMY_HASH, Principal, create_token, login_limiter, verify_password

router = APIRouter(prefix="/api", tags=["auth"])
log = logging.getLogger("fleet.auth")

_SCOPE_RE = re.compile(r"^(ws|camera:[A-Za-z0-9-]{1,16})$")


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class TicketIn(BaseModel):
    scope: str = Field(description='"ws" ya da "camera:<araç-id>"')


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    key = f"{ip}|{body.username.lower()}"
    wait = login_limiter.retry_after(key)
    if wait:
        LOGIN_ATTEMPTS.labels("blocked").inc()
        audit(body.username, "login", "engellendi", ip, success=False)
        raise HTTPException(429, f"Çok fazla hatalı deneme. {wait} sn sonra tekrar dene.",
                            headers={"Retry-After": str(wait)})

    user = db.get(User, body.username)
    # Kullanıcı yoksa da özet hesaplanır: yanıt süresinden kullanıcı adı sızmasın
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH) and user is not None
    if not ok:
        login_limiter.fail(key)
        LOGIN_ATTEMPTS.labels("fail").inc()
        audit(body.username, "login", "", ip, success=False)
        log.warning("Hatalı giriş denemesi: kullanıcı=%s ip=%s", body.username, ip)
        # Hangi alanın yanlış olduğu söylenmez
        raise HTTPException(401, "Kullanıcı adı ya da parola hatalı.")

    login_limiter.reset(key)
    LOGIN_ATTEMPTS.labels("success").inc()
    audit(user.username, "login", "", ip)
    ttl = settings.jwt_ttl_min * 60
    return {
        "access_token": create_token(user.username, user.role, ttl_s=ttl),
        "token_type": "bearer",
        "expires_in": ttl,
        "username": user.username,
        "role": user.role,
    }


@router.get("/auth/me")
def me(user: Principal = Depends(current_user)):
    return {"username": user.username, "role": user.role}


@router.post("/auth/ticket")
async def ticket(body: TicketIn, request: Request, user: Principal = Depends(current_user)):
    """WebSocket ve kamera yayını için 60 sn geçerli, tek kaynaklı bilet."""
    if not _SCOPE_RE.match(body.scope):
        raise HTTPException(422, "Geçersiz kapsam.")
    if body.scope.startswith("camera:"):
        await asyncio.to_thread(audit, user.username, "camera_open", body.scope[7:], client_ip(request))
    return {
        "ticket": create_token(user.username, user.role, ttl_s=settings.ticket_ttl_s, scope=body.scope),
        "expires_in": settings.ticket_ttl_s,
    }


@router.get("/audit")
def audit_log(
    limit: int = Query(100, ge=1, le=500),
    _: Principal = Depends(require_operator),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [
        {"id": r.id, "ts": r.ts.isoformat(), "username": r.username, "action": r.action,
         "target": r.target, "ip": r.ip, "success": r.success}
        for r in rows
    ]
