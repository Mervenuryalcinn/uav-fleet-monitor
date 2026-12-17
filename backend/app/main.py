import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from .bus import create_bus
from .config import settings
from .db import Base, SessionLocal, engine
from .logging_setup import setup_logging
from .metrics import MetricsMiddleware
from .models import User
from .routers import auth, camera, diagnostics, events, system, vehicles, ws
from .runtime import build_runtime
from .security import ROLES, hash_password

setup_logging(settings.log_level, settings.log_file)
log = logging.getLogger("fleet")


def init_schema(attempts: int = 5) -> None:
    """Tabloları oluşturur. Birden çok kopya aynı anda başlarsa CREATE TABLE
    yarışabilir; bu durumda kısa bekleyip tekrar dener."""
    for i in range(attempts):
        try:
            Base.metadata.create_all(engine)
            return
        except (OperationalError, ProgrammingError, IntegrityError) as e:
            if i == attempts - 1:
                raise
            log.warning("Şema oluşturma yarıştı, tekrar deneniyor: %s", type(e).__name__)
            time.sleep(0.5 * (i + 1))


def seed_users() -> None:
    """SEED_USERS içindeki kullanıcıları, yoksa oluşturur. Var olanların parolasına dokunmaz.

    Her kullanıcı ayrı işlemde eklenir: iki API kopyası aynı anda başlarsa biri
    benzersizlik hatası alır ve bunu "zaten var" olarak kabul eder.
    """
    for entry in filter(None, (e.strip() for e in settings.seed_users.split(","))):
        try:
            username, password, role = entry.split(":")
        except ValueError:
            log.error("SEED_USERS hatalı girdi (kullanıcı:parola:rol olmalı): %s", entry)
            continue
        if role not in ROLES:
            log.error("Bilinmeyen rol '%s' (%s)", role, username)
            continue
        with SessionLocal() as db:
            if db.get(User, username) is not None:
                continue
            db.add(User(username=username, password_hash=hash_password(password), role=role))
            try:
                db.commit()
                log.info("Kullanıcı oluşturuldu: %s (%s)", username, role)
            except IntegrityError:
                db.rollback()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.warn_insecure_defaults()
    init_schema()
    seed_users()
    bus = create_bus(settings.redis_url)
    app.state.bus = bus
    app.state.started_at = time.time()
    app.state.runtime = None
    if settings.simulator_enabled:
        app.state.runtime = build_runtime(bus)
        await app.state.runtime.start()
    log.info("%s v%s hazır (örnek=%s, db=%s, bus=%s, simülatör=%s)", settings.app_name, settings.version,
             settings.instance, engine.dialect.name, bus.kind, "yerel" if app.state.runtime else "uzak")
    yield
    if app.state.runtime:
        await app.state.runtime.stop()
    await bus.close()


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Gerçek zamanlı İHA filo izleme servisi: REST, WebSocket, kamera yayını, ağ teşhis araçları.",
    lifespan=lifespan,
)

app.add_middleware(MetricsMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


for r in (system.router, auth.router, vehicles.router, camera.router, events.router, diagnostics.router, ws.router):
    app.include_router(r)
