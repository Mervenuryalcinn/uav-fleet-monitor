"""Uygulama ayarları. Tüm değerler ortam değişkenlerinden okunur (12-factor)."""
import logging
import os
import socket


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DEV_SECRET = "dev-secret-degistir"


class Settings:
    def __init__(self) -> None:
        self.app_name = "UAV Fleet Monitor"
        self.version = "2.0.0"
        self.instance = os.getenv("INSTANCE_NAME", socket.gethostname())

        # Veri
        self.database_url = os.getenv("DATABASE_URL", "sqlite:///./fleet.db")
        # Boşsa süreç içi mesaj aracı; doluysa Redis pub/sub (çok süreçli kurulum)
        self.redis_url = os.getenv("REDIS_URL", "")

        # Simülasyon
        self.simulator_enabled = _bool("SIMULATOR_ENABLED", True)
        self.vehicle_count = int(os.getenv("VEHICLE_COUNT", "5"))
        self.tick_seconds = float(os.getenv("TICK_SECONDS", "1.0"))
        self.sim_speedup = float(os.getenv("SIM_SPEEDUP", "10"))
        self.persist_every = int(os.getenv("PERSIST_EVERY", "5"))
        self.base_lat = float(os.getenv("BASE_LAT", "39.9520"))
        self.base_lon = float(os.getenv("BASE_LON", "32.8540"))
        self.max_mission_range_km = float(os.getenv("MAX_MISSION_RANGE_KM", "60"))
        self.snapshot_stale_s = float(os.getenv("SNAPSHOT_STALE_S", "5"))

        # Güvenlik
        self.jwt_secret = os.getenv("JWT_SECRET", DEV_SECRET)
        self.jwt_ttl_min = int(os.getenv("JWT_TTL_MIN", "480"))
        self.ticket_ttl_s = int(os.getenv("TICKET_TTL_S", "60"))
        # kullanıcı:parola:rol, virgülle ayrılır. Yalnızca ilk açılışta, kullanıcı yoksa eklenir.
        self.seed_users = os.getenv(
            "SEED_USERS", "operator:operator123:operator,izleyici:izleyici123:viewer"
        )
        self.login_max_attempts = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
        self.login_window_s = int(os.getenv("LOGIN_WINDOW_S", "60"))
        self.diagnostics_enabled = _bool("DIAGNOSTICS_ENABLED", True)
        # Yalnızca güvenilir bir ters vekil (nginx) arkasındayken açılmalı;
        # aksi halde istemci X-Forwarded-For yazarak IP'sini taklit edebilir.
        self.trust_proxy = _bool("TRUST_PROXY", False)

        # Kamera
        self.camera_fps = float(os.getenv("CAMERA_FPS", "8"))
        self.camera_max_streams = int(os.getenv("CAMERA_MAX_STREAMS", "4"))

        self.cors_origins = [
            o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
        ]
        self.log_level = os.getenv("LOG_LEVEL", "INFO")
        self.log_file = os.getenv("LOG_FILE", "")

    def warn_insecure_defaults(self) -> None:
        log = logging.getLogger("fleet.config")
        if self.jwt_secret == DEV_SECRET:
            log.warning("JWT_SECRET varsayılan değerde. Üretimde mutlaka değiştir.")


settings = Settings()
