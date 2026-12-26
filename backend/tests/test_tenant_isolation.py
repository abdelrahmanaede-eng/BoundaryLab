"""Multi-tenant isolation enforcement tests."""
from app.models import Tenant


def test_alice_only_sees_northstar(alice_client):
    me = alice_client.get("/api/auth/me").json()
    assert me["user"]["role"] == "engineer"
    assert len(me["tenants"]) == 1
    assert me["tenants"][0]["slug"] == "northstar"

    identities = alice_client.get("/api/identity/identities").json()
    assert identities and all(i["tenant_id"] != me["tenants"][0]["id"] or "@northstar.demo" in i["email"] for i in identities)
    assert all("helix.demo" not in i["email"] for i in identities)

    integrations = alice_client.get("/api/integrations").json()
    assert all(i["name"] != "Helix LDAP (Demo)" for i in integrations)

    findings = alice_client.get("/api/security/findings").json()
    assert findings and all("@northstar.demo" in (f["evidence"].get("user_identity", "@northstar.demo")) for f in findings)


def test_cross_tenant_query_denied(alice_client):
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        helix = db.query(Tenant).filter(Tenant.slug == "helix").first()
        assert helix is not None
        r = alice_client.get(f"/api/dashboard/overview?tenant_id={helix.id}")
        assert r.status_code == 403
        r = alice_client.get(f"/api/security/findings?tenant_id={helix.id}")
        assert r.status_code == 403
        r = alice_client.get(f"/api/agents?tenant_id={helix.id}")
        assert r.status_code == 403
    finally:
        db.close()


def test_platform_admin_can_scope_all_tenants(auth_client):
    me = auth_client.get("/api/auth/me").json()
    assert len(me["tenants"]) == 2
    helix = next(t for t in me["tenants"] if t["slug"] == "helix")
    r = auth_client.get(f"/api/dashboard/overview?tenant_id={helix['id']}")
    assert r.status_code == 200
