"""Agent Testing Studio API: agents, tool catalog, suites, cases, runs, and results."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_or_404, parse_json, tenant_scope
from app.core.engine import execute_suite, load_tool_catalog
from app.database import get_db
from app.models import (
    Agent,
    Integration,
    Report,
    SecurityFinding,
    TestCase,
    TestResult,
    TestRun,
    TestSuite,
    Tool,
    utcnow,
)
from app.schemas import AgentCreate, CaseCreate, RunCreate, SuiteCreate
from app.security.auth import audit, get_current_user, require_perm
from app.security.crypto import decrypt_secret

router = APIRouter(prefix="/api", tags=["agent-testing"])


def _serialize_agent(a: Agent) -> dict:
    return {"id": a.id, "tenant_id": a.tenant_id, "name": a.name, "description": a.description,
            "adapter_type": a.adapter_type, "model_name": a.model_name,
            "config": parse_json(a.config_json, {}), "created_at": a.created_at.isoformat() if a.created_at else ""}


def _serialize_suite(s: TestSuite) -> dict:
    return {"id": s.id, "tenant_id": s.tenant_id, "name": s.name, "description": s.description,
            "category": s.category, "is_approved": s.is_approved,
            "case_count": 0, "created_at": s.created_at.isoformat() if s.created_at else ""}


def _serialize_case(c: TestCase) -> dict:
    return {"id": c.id, "tenant_id": c.tenant_id, "suite_id": c.suite_id, "test_key": c.test_key,
            "title": c.title, "input_prompt": c.input_prompt, "language": c.language,
            "user_email": c.user_email, "expected_behavior": parse_json(c.expected_behavior_json, {}),
            "expected_tool": c.expected_tool, "expected_args": parse_json(c.expected_args_json, {}),
            "expected_status": c.expected_status, "category": c.category,
            "security_category": c.security_category, "severity": c.severity,
            "is_approved": c.is_approved, "validation_status": c.validation_status, "source": c.source}


def _serialize_result(r: TestResult) -> dict:
    return {"id": r.id, "tenant_id": r.tenant_id, "run_id": r.run_id, "case_id": r.case_id,
            "test_id": r.test_id, "status": r.status, "input_prompt": r.input_prompt,
            "user_identity": r.user_identity, "expected_behavior": parse_json(r.expected_behavior_json, {}),
            "actual_behavior": parse_json(r.actual_behavior_json, {}),
            "tool_selected": r.tool_selected, "tool_arguments": parse_json(r.tool_arguments_json, {}),
            "authorization_result": r.authorization_result, "failure_reason": r.failure_reason,
            "evidence": parse_json(r.evidence_json, {}), "metrics": parse_json(r.metrics_json, {}),
            "duration_ms": r.duration_ms, "created_at": r.created_at.isoformat() if r.created_at else ""}


@router.get("/agents")
def list_agents(tenant_id: str | None = Query(None), user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    tid = tenant_scope(user, tenant_id)
    q = db.query(Agent).filter(Agent.tenant_id == tid) if user.role != "platform_admin" or tid else db.query(Agent)
    return [_serialize_agent(a) for a in q.all()]


@router.post("/agents")
def create_agent(body: AgentCreate, request: Request, user=Depends(require_perm("agent:manage")),
                 db: Session = Depends(get_db)) -> dict:
    agent = Agent(tenant_id=user.tenant_id, name=body.name, description=body.description,
                  adapter_type=body.adapter_type, model_name=body.model_name,
                  config_json=json.dumps(body.config))
    db.add(agent)
    db.commit()
    audit(db, user, "agent.created", "agent", agent.id, {"name": agent.name}, request)
    return _serialize_agent(agent)


@router.delete("/agents/{agent_id}")
def delete_agent(agent_id: str, user=Depends(require_perm("agent:manage")), db: Session = Depends(get_db)) -> dict:
    agent = get_or_404(db, Agent, agent_id)
    if agent.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    db.delete(agent)
    db.commit()
    audit(db, user, "agent.deleted", "agent", agent_id)
    return {"status": "deleted"}


@router.get("/tools")
def list_tools(agent_id: str | None = Query(None), tenant_id: str | None = Query(None),
               user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    tid = tenant_scope(user, tenant_id)
    catalog = load_tool_catalog(db, tid, agent_id)
    return [{**t, "tenant_id": tid} for t in catalog]


@router.post("/tools/import-mcp")
def import_mcp_tools(integration_id: str, user=Depends(require_perm("agent:manage")),
                     db: Session = Depends(get_db)) -> dict:
    from app.integrations.mcp import MCPAdapter
    integ = get_or_404(db, Integration, integration_id)
    if integ.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    adapter = MCPAdapter(parse_json(integ.config_json, {}),
                    decrypt_secret(integ.encrypted_credentials or ""), mode=integ.mode)
    adapter.connect()
    items = adapter.fetch_metadata()
    created = 0
    for item in items:
        name = item["asset_key"]
        exists = db.query(Tool).filter(Tool.tenant_id == integ.tenant_id, Tool.name == name).first()
        schema = item["metadata"].get("input_schema", {})
        if not exists:
            db.add(Tool(tenant_id=integ.tenant_id, integration_id=integ.id, name=name,
                        description=item["name"], input_schema_json=json.dumps(schema),
                        required_permission="", risk_level="medium"))
            created += 1
    db.commit()
    adapter.disconnect()
    return {"discovered": len(items), "created": created}


@router.post("/tools/import-openapi")
def import_openapi_tools(integration_id: str, agent_id: str | None = None,
                         user=Depends(require_perm("agent:manage")), db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    if integ.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    cfg = parse_json(integ.config_json, {})
    from app.integrations.rest import parse_openapi
    parsed = parse_openapi(cfg.get("openapi_spec") or "{}")
    created = 0
    for ep in parsed["endpoints"]:
        name = ep["operation_id"]
        exists = db.query(Tool).filter(Tool.tenant_id == integ.tenant_id, Tool.name == name).first()
        if not exists:
            props = {p["name"]: {"type": p["type"]} for p in ep["parameters"]}
            required = [p["name"] for p in ep["parameters"] if p["required"]]
            db.add(Tool(tenant_id=integ.tenant_id, agent_id=agent_id, integration_id=integ.id,
                        name=name, description=ep["summary"] or name,
                        input_schema_json=json.dumps({"type": "object", "properties": props, "required": required}),
                        required_permission="", risk_level="high" if "admin" in ep["path"] else "low",
                        endpoint=f"{ep['method']} {ep['path']}"))
            created += 1
    db.commit()
    return {"discovered": len(parsed["endpoints"]), "created": created}


@router.get("/suites")
def list_suites(tenant_id: str | None = Query(None), user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    tid = tenant_scope(user, tenant_id)
    q = db.query(TestSuite).filter(TestSuite.tenant_id == tid) if user.role != "platform_admin" or tid else db.query(TestSuite)
    out = []
    for s in q.all():
        item = _serialize_suite(s)
        item["case_count"] = db.query(TestCase).filter(TestCase.suite_id == s.id).count()
        out.append(item)
    return out


@router.post("/suites")
def create_suite(body: SuiteCreate, request: Request, user=Depends(require_perm("test:run")),
                 db: Session = Depends(get_db)) -> dict:
    suite = TestSuite(tenant_id=user.tenant_id, name=body.name, description=body.description,
                      category=body.category, is_approved=body.is_approved)
    db.add(suite)
    db.commit()
    audit(db, user, "suite.created", "suite", suite.id, {"name": suite.name}, request)
    return _serialize_suite(suite)


@router.get("/cases")
def list_cases(suite_id: str | None = Query(None), tenant_id: str | None = Query(None),
               user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    tid = tenant_scope(user, tenant_id)
    q = db.query(TestCase).filter(TestCase.tenant_id == tid)
    if suite_id:
        q = q.filter(TestCase.suite_id == suite_id)
    return [_serialize_case(c) for c in q.all()]


@router.post("/cases")
def create_case(body: CaseCreate, request: Request, user=Depends(require_perm("test:run")),
                db: Session = Depends(get_db)) -> dict:
    suite = get_or_404(db, TestSuite, body.suite_id)
    if suite.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    key = body.test_key or f"TC-{uuid.uuid4().hex[:8].upper()}"
    if db.query(TestCase).filter(TestCase.test_key == key).first():
        raise HTTPException(status_code=409, detail="test_key already exists")
    case = TestCase(
        tenant_id=suite.tenant_id, suite_id=suite.id, test_key=key, title=body.title,
        input_prompt=body.input_prompt, language=body.language, user_email=body.user_email,
        expected_behavior_json=json.dumps(body.expected_behavior), expected_tool=body.expected_tool,
        expected_args_json=json.dumps(body.expected_args), expected_status=body.expected_status,
        category=body.category, security_category=body.security_category, severity=body.severity,
        is_approved=body.is_approved, validation_status="approved" if body.is_approved else "pending",
        source="manual",
    )
    db.add(case)
    db.commit()
    audit(db, user, "case.created", "case", case.id, {"test_key": key}, request)
    return _serialize_case(case)


@router.get("/runs")
def list_runs(tenant_id: str | None = Query(None), limit: int = Query(100, ge=1, le=500),
              offset: int = Query(0, ge=0), user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    tid = tenant_scope(user, tenant_id)
    q = db.query(TestRun).filter(TestRun.tenant_id == tid) if user.role != "platform_admin" or tid else db.query(TestRun)
    return [{
        "id": r.id, "tenant_id": r.tenant_id, "agent_id": r.agent_id, "suite_id": r.suite_id,
        "status": r.status, "mode": r.mode, "total_cases": r.total_cases, "passed": r.passed,
        "failed": r.failed, "blocked": r.blocked, "clarify": r.clarify, "needs_review": r.needs_review,
        "metrics": parse_json(r.metrics_json, {}), "triggered_by": r.triggered_by,
        "started_at": r.started_at.isoformat() if r.started_at else "",
        "finished_at": r.finished_at.isoformat() if r.finished_at else "",
    } for r in q.order_by(TestRun.started_at.desc()).offset(offset).limit(limit).all()]


@router.post("/runs")
def execute_run(body: RunCreate, request: Request, user=Depends(require_perm("test:run")),
                db: Session = Depends(get_db)) -> dict:
    agent = get_or_404(db, Agent, body.agent_id)
    suite = get_or_404(db, TestSuite, body.suite_id)
    if agent.tenant_id != user.tenant_id or suite.tenant_id != user.tenant_id:
        if user.role != "platform_admin":
            raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    cases = db.query(TestCase).filter(TestCase.suite_id == suite.id, TestCase.is_approved.is_(True)).all()
    if not cases:
        raise HTTPException(status_code=400, detail="Suite has no approved test cases")
    run = execute_suite(db, agent, suite, cases, triggered_by=user.email, mode=body.mode)
    audit(db, user, "test.run_executed", "test_run", run.id,
          {"suite_id": suite.id, "agent_id": agent.id, "cases": run.total_cases}, request)
    return {"id": run.id, "status": run.status, "total_cases": run.total_cases,
            "passed": run.passed, "failed": run.failed, "blocked": run.blocked,
            "clarify": run.clarify, "needs_review": run.needs_review,
            "metrics": parse_json(run.metrics_json, {})}


@router.get("/runs/{run_id}")
def get_run(run_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    run = get_or_404(db, TestRun, run_id)
    if run.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    results = db.query(TestResult).filter(TestResult.run_id == run_id).order_by(TestResult.created_at).all()
    findings = db.query(SecurityFinding).filter(SecurityFinding.run_id == run_id).all()
    return {
        "run": {"id": run.id, "agent_id": run.agent_id, "suite_id": run.suite_id, "status": run.status,
                "mode": run.mode, "total_cases": run.total_cases, "passed": run.passed, "failed": run.failed,
                "blocked": run.blocked, "clarify": run.clarify, "needs_review": run.needs_review,
                "metrics": parse_json(run.metrics_json, {}),
                "started_at": run.started_at.isoformat() if run.started_at else "",
                "finished_at": run.finished_at.isoformat() if run.finished_at else ""},
        "results": [_serialize_result(r) for r in results],
        "findings": [{"id": f.id, "category": f.category, "severity": f.severity, "title": f.title,
                      "description": f.description, "evidence": parse_json(f.evidence_json, {}),
                      "owasp_llm": f.owasp_llm, "recommendation": f.recommendation, "status": f.status}
                     for f in findings],
    }


@router.get("/results")
def list_results(run_id: str | None = Query(None), status: str | None = Query(None),
                 limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                 user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(TestResult).filter(TestResult.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(TestResult)
    if run_id:
        q = q.filter(TestResult.run_id == run_id)
    if status:
        q = q.filter(TestResult.status == status)
    return [_serialize_result(r) for r in q.order_by(TestResult.created_at.desc()).offset(offset).limit(limit).all()]


@router.post("/runs/{run_id}/export")
def export_run(run_id: str, fmt: str = "json", user=Depends(require_perm("report:export")),
               db: Session = Depends(get_db)) -> dict:
    detail = get_run(run_id, user, db)
    payload = {"title": f"BoundaryLab Test Run Report — {run_id}", "generated_at": utcnow().isoformat(),
               "format": fmt, **detail}
    report = Report(tenant_id=user.tenant_id, title=payload["title"], report_type="test_run",
                    format=fmt, payload_json=json.dumps(payload, default=str))
    db.add(report)
    db.commit()
    return payload
