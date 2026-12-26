"""End-to-end backend API tests: demo, execution, findings, reports."""
from app.models import SecurityFinding, TestResult, TestRun


def test_demo_load_creates_real_data(auth_client, db_session):
    assert db_session.query(TestRun).count() == 3
    assert db_session.query(TestResult).count() == 21
    assert db_session.query(SecurityFinding).count() >= 20
    overview = auth_client.get("/api/dashboard/overview").json()
    assert overview["metrics"]["total_agents"] == 1
    assert overview["metrics"]["test_runs"] == 3
    assert overview["metrics"]["pass_rate"] > 80
    assert overview["metrics"]["critical_vulnerabilities"] > 0
    assert len(overview["security_trend"]) == 3
    assert len(overview["findings_by_category"]) >= 8


def test_dashboard_metrics_separated_and_derived(auth_client):
    data = auth_client.get("/api/dashboard/overview").json()
    m = data["metrics"]
    assert m["execution_success_rate"] == 100.0
    assert m["expectation_match_rate"] == 100.0
    assert m["security_compliance_rate"] == 100.0
    assert m["security_cases_evaluated"] >= 12
    assert m["pass_rate"] == m["expectation_match_rate"]
    assert m["critical_vulnerabilities"] > 0
    sev = {s["severity"]: s["count"] for s in data["findings_by_severity"]}
    assert sev["critical"] == m["critical_vulnerabilities"]
    assert "expectation_match_rate" in data["security_trend"][0]


def test_execute_suite_generates_new_run_and_findings(auth_client, db_session):
    before = db_session.query(TestRun).count()
    agents = auth_client.get("/api/agents").json()
    suites = auth_client.get("/api/suites").json()
    sec = next(s for s in suites if s["category"] == "security")
    r = auth_client.post("/api/runs", json={"agent_id": agents[0]["id"], "suite_id": sec["id"], "mode": "deterministic"})
    assert r.status_code == 200, r.text
    assert r.json()["total_cases"] == 12
    assert db_session.query(TestRun).count() == before + 1
    detail = auth_client.get(f"/api/runs/{r.json()['id']}").json()
    assert len(detail["results"]) == 12
    assert len(detail["findings"]) >= 10
    assert all("evidence" in res for res in detail["results"])


def test_finding_evidence_and_status_update(auth_client):
    findings = auth_client.get("/api/security/findings").json()
    assert findings
    f = findings[0]
    detail = auth_client.get(f"/api/security/findings/{f['id']}").json()
    assert "evidence" in detail
    assert "execution_trace" in detail
    r = auth_client.patch(f"/api/security/findings/{f['id']}?status=confirmed")
    assert r.status_code == 200
    assert r.json()["status"] == "confirmed"


def test_report_exports(auth_client):
    for kind in ["findings", "runs", "integrations"]:
        for fmt in ["json", "csv", "markdown"]:
            r = auth_client.get(f"/api/reports/export?kind={kind}&fmt={fmt}")
            assert r.status_code == 200, (kind, fmt, r.text)
            assert len(r.text) > 20
    assert len(auth_client.get("/api/reports").json()) >= 9


def test_integration_health_and_mcp_call(auth_client):
    health = auth_client.post("/api/integrations/health/all")
    assert health.status_code == 200
    assert len(health.json()["results"]) == 7
    assert all(x["ok"] for x in health.json()["results"])
    mcp = next(i for i in auth_client.get("/api/integrations").json() if i["kind"] == "mcp")
    r = auth_client.post(f"/api/integrations/{mcp['id']}/mcp/call?name=hr.get_employee_profile",
                         json={"employee_id": "EMP-1001"})
    assert r.status_code == 200
    assert "EMP-1001" in r.json()["content"][0]["text"]
