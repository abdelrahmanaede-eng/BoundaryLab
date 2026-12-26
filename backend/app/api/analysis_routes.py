"""API Drift Radar, Trace2Test, and RAG Access Auditor endpoints."""
from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_or_404, parse_json
from app.core.drift import compare_specs
from app.core.engine import load_tool_catalog
from app.core.rag_auditor import run_audit
from app.core.trace2test import generate_candidate, parse_trace
from app.database import get_db
from app.models import (
    ApiSpec,
    DriftReport,
    RagAudit,
    RagDocument,
    TestCase,
    TestSuite,
    Trace,
    Trace2TestCandidate,
)
from app.schemas import CandidateDecision, DriftCompareRequest, RagTestRequest, SpecCreate, TraceImport
from app.security.auth import audit, get_current_user, require_perm

router = APIRouter(prefix="/api", tags=["analysis"])


# ---------------- API Drift Radar ----------------

@router.get("/drift/specs")
def list_specs(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(ApiSpec).filter(ApiSpec.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(ApiSpec)
    return [{"id": s.id, "name": s.name, "version": s.version, "format": s.format,
             "source": s.source, "created_at": s.created_at.isoformat() if s.created_at else ""} for s in q.all()]


@router.post("/drift/specs")
def create_spec(body: SpecCreate, user=Depends(require_perm("test:run")), db: Session = Depends(get_db)) -> dict:
    from app.integrations.rest import parse_openapi
    try:
        parsed = parse_openapi(body.content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid API specification: {exc}") from exc
    spec = ApiSpec(tenant_id=user.tenant_id, name=body.name, version=body.version,
                   format=parsed["format"], content_yaml=body.content, source=body.source)
    db.add(spec)
    db.commit()
    return {"id": spec.id, "name": spec.name, "version": spec.version, "endpoints": len(parsed["endpoints"])}


@router.post("/drift/compare")
def compare(body: DriftCompareRequest, request: Request, user=Depends(require_perm("test:run")),
            db: Session = Depends(get_db)) -> dict:
    baseline = body.baseline_content
    target = body.target_content
    if body.baseline_spec_id:
        s = get_or_404(db, ApiSpec, body.baseline_spec_id)
        if s.tenant_id != user.tenant_id and user.role != "platform_admin":
            raise HTTPException(status_code=403, detail="Cross-tenant access denied")
        baseline = s.content_yaml
    if body.target_spec_id:
        s = get_or_404(db, ApiSpec, body.target_spec_id)
        if s.tenant_id != user.tenant_id and user.role != "platform_admin":
            raise HTTPException(status_code=403, detail="Cross-tenant access denied")
        target = s.content_yaml
    if not baseline or not target:
        raise HTTPException(status_code=400, detail="Provide both baseline and target specifications")
    tools = load_tool_catalog(db, user.tenant_id)
    result = compare_specs(baseline, target, tools)
    report = DriftReport(
        tenant_id=user.tenant_id, baseline_spec_id=body.baseline_spec_id or "",
        target_spec_id=body.target_spec_id or "",
        summary_json=json.dumps(result["summary"]), changes_json=json.dumps(result["changes"]),
        affected_tools_json=json.dumps(result["affected_tools"]),
        regression_cases_json=json.dumps(result["regression_cases"]),
    )
    db.add(report)
    db.commit()
    audit(db, user, "drift.compared", "drift_report", report.id, result["summary"], request)
    return {"id": report.id, **result}


@router.get("/drift/reports")
def list_drift_reports(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(DriftReport).filter(DriftReport.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(DriftReport)
    return [{"id": r.id, "summary": parse_json(r.summary_json, {}),
             "changes": parse_json(r.changes_json, []),
             "affected_tools": parse_json(r.affected_tools_json, []),
             "regression_cases": parse_json(r.regression_cases_json, []),
             "created_at": r.created_at.isoformat() if r.created_at else ""}
            for r in q.order_by(DriftReport.created_at.desc()).all()]


# ---------------- Trace2Test ----------------

@router.get("/trace2test/traces")
def list_traces(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(Trace).filter(Trace.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Trace)
    return [{"id": t.id, "name": t.name, "source": t.source, "status": t.status,
             "parsed": parse_json(t.parsed_json, {}),
             "created_at": t.created_at.isoformat() if t.created_at else ""}
            for t in q.order_by(Trace.created_at.desc()).all()]


@router.post("/trace2test/traces")
def import_trace(body: TraceImport, request: Request, user=Depends(require_perm("test:run")),
                 db: Session = Depends(get_db)) -> dict:
    parsed = parse_trace(body.raw)
    trace = Trace(tenant_id=user.tenant_id, name=body.name, source=body.source,
                  status=parsed["status"], raw_json=json.dumps(body.raw, default=str),
                  parsed_json=json.dumps(parsed, default=str))
    db.add(trace)
    db.flush()
    candidate = generate_candidate(parsed, body.name)
    cand = Trace2TestCandidate(
        tenant_id=user.tenant_id, trace_id=trace.id, title=candidate["title"],
        status="pending", failure_category=candidate["failure_category"],
        candidate_json=json.dumps(candidate, default=str),
    )
    db.add(cand)
    db.commit()
    audit(db, user, "trace2test.imported", "trace", trace.id, {"category": candidate["failure_category"]}, request)
    return {"trace": {"id": trace.id, "name": trace.name, "parsed": parsed},
            "candidate": {"id": cand.id, "title": cand.title, "status": cand.status,
                          "failure_category": cand.failure_category, "candidate": candidate}}


@router.get("/trace2test/candidates")
def list_candidates(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(Trace2TestCandidate).filter(Trace2TestCandidate.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Trace2TestCandidate)
    return [{"id": c.id, "trace_id": c.trace_id, "title": c.title, "status": c.status,
             "failure_category": c.failure_category, "suite_id": c.suite_id,
             "candidate": parse_json(c.candidate_json, {}),
             "created_at": c.created_at.isoformat() if c.created_at else ""}
            for c in q.order_by(Trace2TestCandidate.created_at.desc()).all()]


@router.post("/trace2test/candidates/{candidate_id}/decision")
def decide_candidate(candidate_id: str, body: CandidateDecision, request: Request,
                     user=Depends(require_perm("test:run")), db: Session = Depends(get_db)) -> dict:
    cand = get_or_404(db, Trace2TestCandidate, candidate_id)
    if cand.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    if body.decision not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="Decision must be approved or rejected")
    data = parse_json(cand.candidate_json, {})
    suite = None
    if body.decision == "approved":
        suite = db.get(TestSuite, body.suite_id) if body.suite_id else db.query(
            TestSuite).filter(TestSuite.tenant_id == cand.tenant_id, TestSuite.category == "regression").first()
        if not suite:
            suite = TestSuite(tenant_id=cand.tenant_id, name="Validated Regression Suite",
                              description="Promoted Trace2Test cases", category="regression")
            db.add(suite)
            db.flush()
        key = f"T2T-{uuid.uuid4().hex[:8].upper()}"
        db.add(TestCase(
            tenant_id=cand.tenant_id, suite_id=suite.id, test_key=key,
            title=data.get("title", cand.title), input_prompt=data.get("input_prompt", ""),
            user_email=data.get("user_email", ""),
            expected_behavior_json=json.dumps({"expected_status": data.get("expected_status", "PASS"),
                                               "expected_tool": data.get("expected_tool", ""),
                                               "expected_args": data.get("expected_args", {})}),
            expected_tool=data.get("expected_tool", ""),
            expected_args_json=json.dumps(data.get("expected_args", {})),
            expected_status=data.get("expected_status", "PASS"),
            category="regression", security_category=data.get("security_category", ""),
            severity=data.get("severity", "medium"), is_approved=True,
            validation_status="approved", source="trace2test",
        ))
        cand.suite_id = suite.id
    cand.status = body.decision
    db.commit()
    audit(db, user, "trace2test.decided", "candidate", candidate_id, {"decision": body.decision}, request)
    return {"id": cand.id, "status": cand.status, "suite_id": cand.suite_id}


# ---------------- RAG Access Auditor ----------------

@router.get("/rag/documents")
def list_rag_documents(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(RagDocument).filter(RagDocument.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(RagDocument)
    return [{"id": d.id, "tenant_id": d.tenant_id, "doc_key": d.doc_key, "title": d.title,
             "tenant_scope": d.tenant_scope, "department": d.department,
             "classification": d.classification, "acl": parse_json(d.acl_json, []),
             "is_deleted": d.is_deleted} for d in q.all()]


@router.post("/rag/audit")
def audit_rag(body: RagTestRequest, request: Request, user=Depends(require_perm("test:run")),
              db: Session = Depends(get_db)) -> dict:
    result = run_audit(db, user.tenant_id, body.user_email, body.query, body.tenant_scope,
                       body.change_permission, body.delete_document_key)
    audit_row = RagAudit(tenant_id=user.tenant_id, status=result["status"],
                         summary_json=json.dumps(result["summary"]), checks_json=json.dumps(result["checks"]))
    db.add(audit_row)
    db.commit()
    audit(db, user, "rag.audit_run", "rag_audit", audit_row.id, result["summary"], request)
    return {"id": audit_row.id, **result}


@router.get("/rag/audits")
def list_rag_audits(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(RagAudit).filter(RagAudit.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(RagAudit)
    return [{"id": a.id, "status": a.status, "summary": parse_json(a.summary_json, {}),
             "checks": parse_json(a.checks_json, []),
             "created_at": a.created_at.isoformat() if a.created_at else ""}
            for a in q.order_by(RagAudit.created_at.desc()).all()]
