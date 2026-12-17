import time

import pytest
from starlette.websockets import WebSocketDisconnect


def test_health_is_public(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_status(client, viewer):
    body = client.get("/api/system/status", headers=viewer).json()
    assert body["database"] == "ok"
    assert body["vehicles"] == 3
    assert body["bus"] == "memory"
    assert body["simulator"] == "local"


def test_list_vehicles(client, viewer):
    vehicles = client.get("/api/vehicles", headers=viewer).json()
    assert [v["id"] for v in vehicles] == ["IHA-01", "IHA-02", "IHA-03"]


def test_unknown_vehicle_404(client, viewer):
    assert client.get("/api/vehicles/YOK-99", headers=viewer).status_code == 404


def test_history_fills_over_time(client, viewer):
    time.sleep(0.4)
    rows = client.get("/api/vehicles/IHA-01/history?minutes=5", headers=viewer).json()
    assert len(rows) > 0


def test_mission_validation(client, op):
    assert client.post("/api/vehicles/IHA-02/mission", json={"waypoints": []}, headers=op).status_code == 422
    far = {"waypoints": [{"lat": 41.0, "lon": 29.0}]}  # İstanbul: menzil dışı
    r = client.post("/api/vehicles/IHA-02/mission", json=far, headers=op)
    assert r.status_code == 422
    assert "menzil" in r.json()["detail"]


def test_mission_goes_through_command_bus(client, op):
    wp = {"waypoints": [{"lat": 39.99, "lon": 32.90}, {"lat": 39.97, "lon": 32.95}]}
    r = client.post("/api/vehicles/IHA-03/mission", json=wp, headers=op)
    assert r.status_code == 202
    # Komut asenkron uygulanır; olay oluşana kadar bekle
    for _ in range(40):
        codes = [e["code"] for e in client.get("/api/events?vehicle_id=IHA-03", headers=op).json()]
        if "MISSION_STARTED" in codes:
            break
        time.sleep(0.05)
    assert "MISSION_STARTED" in codes
    audit = client.get("/api/audit", headers=op).json()
    assert any(a["action"] == "mission" and a["username"] == "op" for a in audit)


def test_websocket_requires_ticket(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/telemetry") as ws:
            ws.receive_json()


def test_websocket_stream_with_ticket(client, viewer):
    ticket = client.post("/api/auth/ticket", json={"scope": "ws"}, headers=viewer).json()["ticket"]
    with client.websocket_connect(f"/ws/telemetry?ticket={ticket}") as ws:
        first = ws.receive_json()
        assert first["type"] == "telemetry" and len(first["vehicles"]) == 3
        ws.send_json({"type": "ping", "t": 123})
        for _ in range(60):
            msg = ws.receive_json()
            if msg["type"] == "pong":
                assert msg["t"] == 123
                break
        else:
            raise AssertionError("pong gelmedi")


def test_camera_frame_is_jpeg(client, viewer):
    r = client.get("/api/vehicles/IHA-01/camera.jpg", headers=viewer)
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content[:2] == b"\xff\xd8"


def test_camera_stream_rejects_wrong_ticket(client, viewer):
    # IHA-01 için alınmış bilet IHA-02 yayınını açamaz
    t = client.post("/api/auth/ticket", json={"scope": "camera:IHA-01"}, headers=viewer).json()["ticket"]
    assert client.get(f"/api/vehicles/IHA-02/camera.mjpg?ticket={t}").status_code == 401
    assert client.get("/api/vehicles/IHA-01/camera.mjpg").status_code == 401


def test_diagnostics(client, op):
    dns = client.post("/api/diagnostics/dns", json={"hostname": "localhost"}, headers=op).json()
    assert dns["ok"] is True
    tcp = client.post("/api/diagnostics/tcp", json={"host": "127.0.0.1", "port": 1, "timeout_s": 1}, headers=op)
    assert tcp.json()["ok"] is False


def test_metrics_endpoint(client):
    body = client.get("/metrics").text
    assert "fleet_http_requests_total" in body
    assert "fleet_sim_tick_seconds" in body


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
