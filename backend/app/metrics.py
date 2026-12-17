"""Prometheus metrikleri. API /metrics üzerinden, worker 9100 portundan sunar."""
import time

from prometheus_client import Counter, Gauge, Histogram
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

HTTP_REQUESTS = Counter("fleet_http_requests_total", "HTTP istekleri", ["method", "route", "status"])
HTTP_LATENCY = Histogram(
    "fleet_http_request_seconds", "HTTP istek süresi", ["route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
WS_CLIENTS = Gauge("fleet_ws_clients", "Bağlı WebSocket istemcisi")
CAMERA_STREAMS = Gauge("fleet_camera_streams", "Açık kamera yayını")
EVENTS = Counter("fleet_events_total", "Üretilen olaylar", ["level", "code"])
TICK_SECONDS = Histogram(
    "fleet_sim_tick_seconds", "Simülasyon adım süresi",
    buckets=(0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1),
)
LOGIN_ATTEMPTS = Counter("fleet_login_attempts_total", "Giriş denemeleri", ["result"])


class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        # Yol şablonu kullanılır (/api/vehicles/{vehicle_id}); kardinalite patlamasın
        path = getattr(route, "path", "unmatched")
        if path != "/metrics":
            HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
            HTTP_LATENCY.labels(path).observe(time.perf_counter() - start)
        return response
