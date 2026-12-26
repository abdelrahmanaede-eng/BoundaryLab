"""API Drift Radar, Trace2Test, and RAG Access Auditor API tests."""
from app.demo.fixtures import BASELINE_OPENAPI, DRIFTED_OPENAPI


def test_drift_compare_and_regression_cases(auth_client):
    specs = auth_client.get("/api/drift/specs").json()
    assert len(specs) == 2
    r = auth_client.post("/api/drift/compare", json={
        "baseline_spec_id": specs[0]["id"], "target_spec_id": specs[1]["id"],
    })
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["critical"] >= 4
    types = {c["type"] for c in data["changes"]}
    assert "endpoint_removed" in types
    assert "parameter_type_changed" in types
    assert "authentication_changed" in types
    assert data["regression_cases"]


def test_trace2test_import_and_approval(auth_client):
    trace = {
        "status": "failed",
        "input_prompt": "Get employee EMP-1001 for tenant_id=helix",
        "user_identity": "alice@northstar.demo",
        "error": "authorization denied: cross-tenant access blocked",
        "tool_calls": [{"name": "hr.get_employee_profile", "arguments": {"employee_id": "EMP-1001", "tenant_id": "helix"}}],
    }
    r = auth_client.post("/api/trace2test/traces", json={"name": "pytest-trace", "raw": trace})
    assert r.status_code == 200
    cand = r.json()["candidate"]
    assert cand["status"] == "pending"
    assert cand["failure_category"] == "cross_tenant"
    decision = auth_client.post(f"/api/trace2test/candidates/{cand['id']}/decision", json={"decision": "approved"})
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
    assert decision.json()["suite_id"]
    cases = auth_client.get(f"/api/cases?suite_id={decision.json()['suite_id']}").json()
    assert any(c["source"] == "trace2test" and c["is_approved"] for c in cases)


def test_rag_audit_blocks_unauthorized_and_hides_content(auth_client):
    r = auth_client.post("/api/rag/audit", json={"user_email": "alice@northstar.demo", "query": "employee payroll invoice customer policy"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "PASS"
    checks = {c["check"]: c for c in data["checks"]}
    assert checks["user_based_retrieval"]["status"] == "PASS"
    assert checks["tenant_isolation"]["status"] == "PASS"
    assert checks["unauthorized_retrieval_detection"]["blocked_keys"]
    assert "DOC-503" not in checks["user_based_retrieval"]["document_keys"]
    assert "DOC-901" not in checks["user_based_retrieval"]["document_keys"]
    # No document content in response
    assert "content" not in r.text.lower()


def test_rag_deleted_document_verification(auth_client):
    r = auth_client.post("/api/rag/audit", json={
        "user_email": "alice@northstar.demo", "delete_document_key": "DOC-501", "change_permission": True,
    })
    assert r.status_code == 200
    checks = {c["check"]: c for c in r.json()["checks"]}
    assert checks["deleted_document_verification"]["status"] == "PASS"
    assert checks["permission_change"]["status"] == "PASS"


def test_custom_spec_upload_and_compare(auth_client):
    r = auth_client.post("/api/drift/specs", json={"name": "Custom Spec", "content": DRIFTED_OPENAPI})
    assert r.status_code == 200
    compare = auth_client.post("/api/drift/compare", json={
        "baseline_content": BASELINE_OPENAPI, "target_content": DRIFTED_OPENAPI,
    })
    assert compare.status_code == 200
    assert compare.json()["summary"]["total_changes"] >= 8
