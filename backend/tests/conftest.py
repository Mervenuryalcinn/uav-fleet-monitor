import os
import sys
import tempfile
from pathlib import Path

# Uygulama import edilmeden önce test ortamını hazırla
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["TICK_SECONDS"] = "0.05"
os.environ["PERSIST_EVERY"] = "1"
os.environ["VEHICLE_COUNT"] = "3"
os.environ["REDIS_URL"] = ""
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["LOGIN_MAX_ATTEMPTS"] = "3"
os.environ["SEED_USERS"] = "op:op-pass:operator,izle:izle-pass:viewer"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, user, pw):
    r = client.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def op(client):
    return _login(client, "op", "op-pass")


@pytest.fixture(scope="session")
def viewer(client):
    return _login(client, "izle", "izle-pass")
