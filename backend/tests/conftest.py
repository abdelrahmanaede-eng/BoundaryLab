"""Pytest fixtures with an isolated SQLite database."""
from __future__ import annotations

import os
from pathlib import Path

TEST_DB = Path(__file__).resolve().parent / "test_boundarylab.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["DEMO_AUTO_LOAD"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"
os.environ["ENCRYPTION_KEY"] = "test-encryption-key-not-for-production"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.security.ratelimit import reset_rate_limits  # noqa: E402


@pytest.fixture()
def db_session():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = next(get_db())
    yield session
    session.close()


@pytest.fixture()
def client(db_session):
    reset_rate_limits()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth_client(client):
    """Authenticated platform_admin client with CSRF token."""
    r = client.post("/api/demo/load")
    assert r.status_code == 200, r.text
    r = client.post("/api/auth/login", json={"email": "admin@northstar.demo", "password": "DemoAdmin123!"})
    assert r.status_code == 200, r.text
    csrf = r.json()["csrf_token"]
    client.headers.update({"X-CSRF-Token": csrf})
    return client


@pytest.fixture()
def alice_client(client):
    client.post("/api/demo/load")
    r = client.post("/api/auth/login", json={"email": "alice@northstar.demo", "password": "DemoUser123!"})
    assert r.status_code == 200
    client.headers.update({"X-CSRF-Token": r.json()["csrf_token"]})
    return client
