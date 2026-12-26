"""Regression tests for security audit findings."""
import base64
import json
import time

import pytest

from app.config import Settings
from app.security.jwt_tokens import JWTError, decode, encode


def _b64(obj: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


def test_jwt_hs256_only_and_forgery_rejected():
    secret = "test-secret"
    token = encode({"sub": "u1", "exp": time.time() + 60}, secret)
    assert decode(token, secret)["sub"] == "u1"
    # alg=none attack
    forged = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64({'sub': 'admin', 'exp': time.time()+60})}."
    with pytest.raises(JWTError):
        decode(forged, secret)
    # wrong signing key
    with pytest.raises(JWTError):
        decode(token, "other-secret")
    # expired
    with pytest.raises(JWTError):
        decode(encode({"sub": "u1", "exp": time.time() - 10}, secret), secret)


def test_placeholder_secrets_rejected_in_production():
    with pytest.raises(ValueError, match="Production requires explicit"):
        Settings(ENVIRONMENT="production", SECRET_KEY="CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_STRING",
                 ENCRYPTION_KEY="CHANGE_ME_IN_PRODUCTION_FERNET_KEY")


def test_placeholder_secrets_ephemeral_in_dev():
    s = Settings(ENVIRONMENT="development", SECRET_KEY="CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_STRING",
                 ENCRYPTION_KEY="CHANGE_ME_IN_PRODUCTION_FERNET_KEY")
    assert s.SECRET_KEY != "CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_STRING"
    assert s.ENCRYPTION_KEY != "CHANGE_ME_IN_PRODUCTION_FERNET_KEY"


def test_csrf_required_for_demo_load_when_authenticated(client):
    client.post("/api/demo/load")
    r = client.post("/api/auth/login", json={"email": "admin@northstar.demo", "password": "DemoAdmin123!"})
    assert r.status_code == 200
    # Remove CSRF header -> demo reload must be denied despite valid session cookie
    client.headers.pop("X-CSRF-Token", None)
    assert client.post("/api/demo/load").status_code == 403
    client.headers.update({"X-CSRF-Token": r.json()["csrf_token"]})
    assert client.post("/api/demo/load").status_code == 200


def test_integration_idor_cross_tenant_denied(alice_client):
    # platform_admin sees both tenants; alice only sees northstar
    from app.database import SessionLocal
    from app.models import Integration, Tenant
    db = SessionLocal()
    try:
        helix_integ = db.query(Integration).join(
            Tenant, Integration.tenant_id == Tenant.id,
        ).filter(Tenant.slug == "helix").first()
        assert helix_integ is not None
        iid = helix_integ.id
    finally:
        db.close()
    for endpoint in ("metadata", "permissions", "scenarios"):
        assert alice_client.get(f"/api/integrations/{iid}/{endpoint}").status_code == 403
    assert alice_client.post(f"/api/integrations/{iid}/health").status_code == 403
    assert alice_client.post(f"/api/integrations/{iid}/disconnect").status_code == 403
    assert alice_client.delete(f"/api/integrations/{iid}").status_code == 403
    assert alice_client.post(f"/api/integrations/{iid}/mcp/call?name=hr.get_employee_profile").status_code == 403
    assert alice_client.post(f"/api/integrations/{iid}/rest/get?path=/v1/employees/EMP-1001").status_code == 403


def test_cross_tenant_spec_compare_denied(alice_client):
    from app.database import SessionLocal
    from app.models import ApiSpec, Tenant
    db = SessionLocal()
    try:
        helix = db.query(Tenant).filter(Tenant.slug == "helix").first()
        assert helix is not None
        foreign = ApiSpec(tenant_id=helix.id, name="Helix Spec", version="1.0.0",
                          format="openapi3",
                          content_yaml="openapi: 3.0.3\ninfo:\n  title: H\n  version: '1'\npaths: {}\n")
        db.add(foreign)
        db.commit()
        sid = foreign.id
    finally:
        db.close()
    r = alice_client.post("/api/drift/compare", json={"baseline_spec_id": sid, "target_spec_id": sid})
    assert r.status_code == 403


def test_mcp_call_rejects_unregistered_tool(auth_client):
    mcp = next(i for i in auth_client.get("/api/integrations").json() if i["kind"] == "mcp")
    r = auth_client.post(f"/api/integrations/{mcp['id']}/mcp/call?name=fin.admin_drop_tables", json={})
    assert r.status_code == 403


def test_ssrf_protection():
    from app.security.ssrf import validate_integration_url
    for bad in ["file:///etc/passwd", "http://169.254.169.254/latest/meta-data", "ftp://example.com",
                "https://evil.example.com/api", "http://127.0.0.1:8000/api/health"]:
        with pytest.raises(ValueError):
            validate_integration_url(bad)
