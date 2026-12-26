"""Authentication, CSRF, password hashing, and RBAC tests."""
from app.security.auth import hash_password, verify_password
from app.security.crypto import decrypt_secret, encrypt_secret


def test_password_hashing():
    hashed = hash_password("CorrectHorseBatteryStaple!")
    assert hashed != "CorrectHorseBatteryStaple!"
    assert verify_password("CorrectHorseBatteryStaple!", hashed)
    assert not verify_password("wrong", hashed)


def test_credential_encryption():
    token = encrypt_secret({"bearer_token": "super-secret-value"})
    assert "super-secret-value" not in token
    assert decrypt_secret(token) == {"bearer_token": "super-secret-value"}


def test_login_and_csrf(client):
    client.post("/api/demo/load")
    r = client.post("/api/auth/login", json={"email": "admin@northstar.demo", "password": "wrong"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "admin@northstar.demo", "password": "DemoAdmin123!"})
    assert r.status_code == 200
    assert r.json()["csrf_token"]
    # State-changing request without CSRF header must be denied
    r = client.post("/api/users", json={"email": "new@demo.example", "full_name": "New", "password": "Password123!"})
    assert r.status_code == 403
    client.headers.update({"X-CSRF-Token": client.cookies.get("bl_csrf", "")})
    r = client.post("/api/users", json={"email": "new@demo.example", "full_name": "New User", "password": "Password123!", "role": "viewer"})
    assert r.status_code == 200


def test_viewer_cannot_create_user(client):
    client.post("/api/demo/load")
    r = client.post("/api/auth/login", json={"email": "viewer@helix.demo", "password": "DemoUser123!"})
    assert r.status_code == 200
    client.headers.update({"X-CSRF-Token": r.json()["csrf_token"]})
    r = client.post("/api/users", json={"email": "x@y.test", "full_name": "X", "password": "Password123!"})
    assert r.status_code == 403


def test_logout(client):
    client.post("/api/demo/load")
    r = client.post("/api/auth/login", json={"email": "admin@northstar.demo", "password": "DemoAdmin123!"})
    client.headers.update({"X-CSRF-Token": r.json()["csrf_token"]})
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401
