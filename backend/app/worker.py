"""Bağımsız simülatör servisi.

Redis'li kurulumda simülatör API'den ayrı, tek kopya olarak burada çalışır:

    python -m app.worker

API kopyaları komutları Redis `commands` kanalına yazar, bu süreç uygular ve
telemetriyi yayınlar. Metrikler 9100 portundan Prometheus'a açılır.
"""
import asyncio
import logging
import os
import signal

from prometheus_client import start_http_server

from .bus import create_bus
from .config import settings
from .logging_setup import setup_logging
from .main import init_schema
from .runtime import build_runtime

log = logging.getLogger("fleet.worker")


async def main() -> None:
    setup_logging(settings.log_level, settings.log_file)
    if not settings.redis_url:
        log.warning("REDIS_URL boş: worker yalnızca kendi sürecinde yayın yapar, API onu göremez.")
    init_schema()
    start_http_server(int(os.getenv("METRICS_PORT", "9100")))

    bus = create_bus(settings.redis_url)
    runtime = build_runtime(bus)
    await runtime.start()

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows
            pass
    try:
        await stop.wait()
    finally:
        await runtime.stop()
        await bus.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
