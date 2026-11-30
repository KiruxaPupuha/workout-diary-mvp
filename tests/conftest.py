import pytest
from fastapi.testclient import TestClient

import app as app_module


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Чистая база на каждый тест."""
    monkeypatch.setattr(app_module, "DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app_module.app) as c:
        yield c


def register_and_login(client, username="ivan", password="Passw0rd!123"):
    client.post("/auth/register", json={"username": username, "password": password})
    token = client.post("/auth/login", json={"username": username, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def auth(client):
    return register_and_login(client)
