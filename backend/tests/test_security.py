from app.security import LoginLimiter, hash_password, verify_password


def test_password_hash_roundtrip():
    h = hash_password("gizli", iterations=1000)
    assert h.startswith("pbkdf2_sha256$1000$")
    assert verify_password("gizli", h)
    assert not verify_password("Gizli", h)
    assert not verify_password("gizli", "bozuk-ozet")


def test_same_password_different_salt():
    assert hash_password("a", iterations=1000) != hash_password("a", iterations=1000)


def test_limiter_blocks_after_max():
    lim = LoginLimiter(max_attempts=2, window_s=60)
    assert lim.retry_after("k") == 0
    lim.fail("k")
    lim.fail("k")
    assert lim.retry_after("k") > 0
    lim.reset("k")
    assert lim.retry_after("k") == 0


def test_requires_login(client):
    assert client.get("/api/vehicles").status_code == 401
    assert client.get("/api/vehicles", headers={"Authorization": "Bearer sahte"}).status_code == 401


def test_viewer_cannot_command_or_diagnose(client, viewer):
    wp = {"waypoints": [{"lat": 39.96, "lon": 32.86}]}
    assert client.post("/api/vehicles/IHA-01/mission", json=wp, headers=viewer).status_code == 403
    assert client.post("/api/vehicles/IHA-01/rtl", headers=viewer).status_code == 403
    assert client.post("/api/diagnostics/dns", json={"hostname": "x"}, headers=viewer).status_code == 403
    assert client.get("/api/audit", headers=viewer).status_code == 403


def test_ticket_cannot_be_used_as_session(client, viewer):
    t = client.post("/api/auth/ticket", json={"scope": "ws"}, headers=viewer).json()["ticket"]
    assert client.get("/api/vehicles", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_bad_ticket_scope_rejected(client, viewer):
    assert client.post("/api/auth/ticket", json={"scope": "admin"}, headers=viewer).status_code == 422


def test_bruteforce_is_rate_limited(client):
    bad = {"username": "saldirgan", "password": "yanlis"}
    codes = [client.post("/api/auth/login", json=bad).status_code for _ in range(4)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429
    # Kullanıcı adının var olup olmadığı sızmaz: aynı mesaj
    r = client.post("/api/auth/login", json={"username": "yok-boyle-biri", "password": "x"})
    assert r.json()["detail"] == "Kullanıcı adı ya da parola hatalı."
