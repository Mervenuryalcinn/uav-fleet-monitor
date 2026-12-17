"""Parola özeti, JWT ve giriş deneme sınırlayıcı.

Tasarım notları
  * Parolalar PBKDF2-HMAC-SHA256 (200.000 tur, kullanıcı başına rastgele tuz)
    ile saklanır; karşılaştırma sabit zamanlıdır (hmac.compare_digest).
  * Oturum belirteci (access token) yalnızca Authorization başlığında taşınır.
  * <img> ve WebSocket başlık gönderemediği için bunlara URL'de 60 sn geçerli,
    tek bir kaynağa kısıtlı (scope) "bilet" verilir. Uzun ömürlü belirteç
    URL'ye, dolayısıyla erişim loglarına hiç düşmez.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass

import jwt

from .config import settings

PBKDF2_ITERATIONS = 200_000
ALGORITHM = "HS256"
ROLES = {"operator", "viewer"}


def hash_password(password: str, *, salt: bytes | None = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
    return hmac.compare_digest(candidate, base64.b64decode(digest_b64))


# Kullanıcı yoksa da aynı süreyi harcamak için (kullanıcı adı tahminini zorlaştırır)
DUMMY_HASH = hash_password("zamanlama-esitleme")


@dataclass(frozen=True)
class Principal:
    username: str
    role: str
    scope: str = "session"


def create_token(username: str, role: str, *, ttl_s: int, scope: str = "session") -> str:
    now = int(time.time())
    payload = {"sub": username, "role": role, "scope": scope, "iat": now, "exp": now + ttl_s}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str) -> Principal:
    """Geçersiz/süresi dolmuş belirteçte jwt.PyJWTError fırlatır."""
    data = jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
    if data.get("role") not in ROLES:
        raise jwt.InvalidTokenError("geçersiz rol")
    return Principal(data["sub"], data["role"], data.get("scope", "session"))


class LoginLimiter:
    """Kayan pencere: bir IP+kullanıcı adı çifti pencere içinde en fazla N kez yanlış girebilir."""

    def __init__(self, max_attempts: int, window_s: int) -> None:
        self.max_attempts = max_attempts
        self.window_s = window_s
        self._fails: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._fails[key]
        while q and now - q[0] > self.window_s:
            q.popleft()
        return q

    def retry_after(self, key: str) -> int:
        now = time.monotonic()
        q = self._prune(key, now)
        if len(q) < self.max_attempts:
            return 0
        return int(self.window_s - (now - q[0])) + 1

    def fail(self, key: str) -> None:
        self._fails[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._fails.pop(key, None)


login_limiter = LoginLimiter(settings.login_max_attempts, settings.login_window_s)
