import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings
from .db import SessionLocal
from .models import AuditLog
from .security import Principal, decode_token

_bearer = HTTPBearer(auto_error=False)


def get_bus(request: Request):
    return request.app.state.bus


def client_ip(request: Request) -> str:
    # nginx arkasında gerçek istemci adresi X-Forwarded-For'dadır (nginx üzerine yazar).
    # Vekil yokken bu başlığa güvenmek, IP sınırlamasını atlatmaya izin verir.
    fwd = request.headers.get("x-forwarded-for")
    if settings.trust_proxy and fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else ""


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if creds is None:
        raise HTTPException(401, "Giriş yapman gerekiyor.", headers={"WWW-Authenticate": "Bearer"})
    try:
        p = decode_token(creds.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Oturumun süresi doldu, tekrar giriş yap.") from None
    except jwt.PyJWTError:
        raise HTTPException(401, "Geçersiz oturum.") from None
    if p.scope != "session":
        raise HTTPException(401, "Bu belirteç oturum için kullanılamaz.")
    return p


def require_operator(user: Principal = Depends(current_user)) -> Principal:
    if user.role != "operator":
        raise HTTPException(403, "Bu işlem için operatör yetkisi gerekiyor.")
    return user


def verify_ticket(ticket: str | None, expected_scope: str) -> Principal | None:
    """URL'de taşınan kısa ömürlü bileti doğrular. Geçersizse None."""
    if not ticket:
        return None
    try:
        p = decode_token(ticket)
    except jwt.PyJWTError:
        return None
    return p if p.scope == expected_scope else None


def audit(username: str, action: str, target: str = "", ip: str = "", success: bool = True) -> None:
    with SessionLocal() as db:
        db.add(AuditLog(username=username, action=action, target=target[:256], ip=ip, success=success))
        db.commit()
