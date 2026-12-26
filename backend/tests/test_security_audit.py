"""Regression tests for security audit findings."""
import base64
import hashlib
import hmac
import json
import time

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.database import get_db
from app.main import app
from app.security.jwt_tokens import (
    JWT_ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    REQUIRED_CLAIMS,
    JWTError,
    decode,
    encode,
)


def _b64(obj: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


def _valid_payload(**overrides):
    now = int(time.time())
    payload = {
        "sub": "u1", "tenant": "t1", "email": "alice@northstar.demo", "role": "engineer",
        "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "iat": now, "exp": now + 300,
        "jti": "abc123",
    }
    payload.update(overrides)
    return payload


def test_jwt_valid_token_uses_maintained_pyjwt():
    secret = "test-secret"
    token = encode(_valid_payload(), secret)
    assert ".".join(token.split(".")) == token  # 3 segments
    assert decode(token, secret)["sub"] == "u1"
    assert pyjwt.get_unverified_header(token)["alg"] == JWT_ALGORITHM


def test_jwt_none_algorithm_rejected():
    secret = "test-secret"
    forged = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(_valid_payload())}."
    with pytest.raises(JWTError):
        decode(forged, secret)


def test_jwt_algorithm_substitution_rejected():
    secret = "test-secret"
    # RS256 header signed with HS256 key (classic algorithm confusion)
    rs_header = _b64({"alg": "RS256", "typ": "JWT"})
    body = _b64(_valid_payload())
    sig = base64.urlsafe_b64encode(
        hmac.new(secret.encode(), f"{rs_header}.{body}".encode(), hashlib.sha256).digest()
    ).rstrip(b"=").decode()
    with pytest.raises(JWTError):
        decode(f"{rs_header}.{body}.{sig}", secret)
    # HS384 signed with same secret must also be rejected
    hs384 = pyjwt.encode(_valid_payload(), secret, algorithm="HS384")
    with pytest.raises(JWTError):
        decode(hs384, secret)


def test_jwt_invalid_signature_rejected():
    token = encode(_valid_payload(), "test-secret")
    with pytest.raises(JWTError):
        decode(token, "other-secret")


def test_jwt_expired_token_rejected():
    secret = "test-secret"
    with pytest.raises(JWTError):
        decode(encode(_valid_payload(exp=int(time.time()) - 10), secret), secret)


def test_jwt_malformed_tokens_rejected():
    for bad in ("", "not-a-token", "a.b", "a.b.c.d", "@@@.@@@.@@@", ".."):
        with pytest.raises(JWTError):
            decode(bad, "test-secret")


def test_jwt_tampering_rejected():
    secret = "test-secret"
    token = encode(_valid_payload(), secret)
    header, body, signature = token.split(".")
    # Tamper role claim in payload while keeping original signature
    tampered_body = _b64(_valid_payload(role="platform_admin"))
    with pytest.raises(JWTError):
        decode(f"{header}.{tampered_body}.{signature}", secret)
    # Tamper header algorithm while keeping original signature
    tampered_header = _b64({"alg": "HS256", "typ": "JWT", "kid": "evil"})
    with pytest.raises(JWTError):
        decode(f"{tampered_header}.{body}.{signature}", secret)
    # Truncate signature
    with pytest.raises(JWTError):
        decode(f"{header}.{body}.{signature[:-4]}", secret)


def test_jwt_issuer_audience_and_required_claims_enforced():
    secret = "test-secret"
    with pytest.raises(JWTError):
        decode(encode(_valid_payload(iss="evil"), secret), secret)
    with pytest.raises(JWTError):
        decode(encode(_valid_payload(aud="other-app"), secret), secret)
    with pytest.raises(JWTError):
        decode(encode(_valid_payload(iat=int(time.time()) + 600), secret), secret)
    for claim in REQUIRED_CLAIMS:
        payload = _valid_payload()
        payload.pop(claim)
        with pytest.raises(JWTError):
            decode(encode(payload, secret), secret)


def test_jwt_backward_compatibility_with_auth_flows(client):
    """Cookie auth, CSRF, Bearer token, logout and demo load still work end-to-end."""
    client.post("/api/demo/load")
    r = client.post("/api/auth/login", json={"email": "admin@northstar.demo", "password": "DemoAdmin123!"})
    assert r.status_code == 200
    csrf = r.json()["csrf_token"]
    # Cookie + CSRF flow
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/demo/load").status_code == 403  # CSRF required
    client.headers.update({"X-CSRF-Token": csrf})
    assert client.post("/api/demo/load").status_code == 200
    # Bearer token flow (no CSRF header needed)
    admin_id = client.get("/api/auth/me").json()["user"]["id"]
    token = encode(_valid_payload(sub=admin_id, email="admin@northstar.demo", role="platform_admin"),
                   get_settings().SECRET_KEY)
    with TestClient(app) as bearer_client:
        bearer_client.headers.update({"Authorization": f"Bearer {token}"})
        assert bearer_client.get("/api/auth/me").status_code == 200
        bad = encode(_valid_payload(iss="evil"), get_settings().SECRET_KEY)
        bearer_client.headers.update({"Authorization": f"Bearer {bad}"})
        assert bearer_client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_placeholder_secrets_rejected_in_production():
    # Each default secret must be rejected individually
    base = dict(ENVIRONMENT="production",
                SECRET_KEY="x" * 48, ENCRYPTION_KEY="y" * 48,
                POSTGRES_PASSWORD="strong-db-password", LDAP_ADMIN_PASSWORD="strong-ldap-password")
    for field, placeholder in [
        ("SECRET_KEY", "CHANGE_ME_IN_PRODUCTION_USE_A_LONG_RANDOM_STRING"),
        ("ENCRYPTION_KEY", "CHANGE_ME_IN_PRODUCTION_FERNET_KEY"),
        ("POSTGRES_PASSWORD", "REPLACE_WITH_POSTGRES_PASSWORD"),
        ("LDAP_ADMIN_PASSWORD", "REPLACE_WITH_LDAP_ADMIN_PASSWORD"),
    ]:
        with pytest.raises(ValueError, match=f"non-default {field}"):
            Settings(**{**base, field: placeholder})
    with pytest.raises(ValueError, match="at least 32 characters"):
        Settings(**{**base, "SECRET_KEY": "short"})
    with pytest.raises(ValueError, match="DEMO_AUTO_LOAD"):
        Settings(**{**base, "DEMO_AUTO_LOAD": True})
    # Fully explicit production config is accepted
    assert Settings(**base).ENVIRONMENT == "production"


def test_demo_credentials_and_reload_disabled_in_production(client, monkeypatch):
    prod_settings = Settings(
        ENVIRONMENT="production", SECRET_KEY="x" * 48, ENCRYPTION_KEY="y" * 48,
        POSTGRES_PASSWORD="strong-db-password", LDAP_ADMIN_PASSWORD="strong-ldap-password",
    )
    import app.config
    import app.demo.seed as seed
    monkeypatch.setattr(app.config, "get_settings", lambda: prod_settings)
    assert client.post("/api/demo/load").status_code == 403
    assert client.post("/api/auth/login", json={"email": "admin@northstar.demo",
                                                 "password": "DemoAdmin123!"}).status_code == 403
    with pytest.raises(RuntimeError, match="disabled in production"):
        seed.load_demo_environment(next(get_db()))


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
