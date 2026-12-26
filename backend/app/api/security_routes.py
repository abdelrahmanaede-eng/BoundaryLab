"""Security Center API: findings, evidence, and configuration audits."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_or_404, parse_json, tenant_scope
from app.core.engine import audit_integrations
from app.database import get_db
from app.models import SecurityFinding, TestResult
from app.security.auth import audit, get_current_user, require_perm

router = APIRouter(prefix="/api/security", tags=["security-center"])


def _serialize(f: SecurityFinding) -> dict:
    return {"id": f.id, "tenant_id": f.tenant_id, "run_id": f.run_id, "result_id": f.result_id,
            "category": f.category, "severity": f.severity, "title": f.title,
            "description": f.description, "evidence": parse_json(f.evidence_json, {}),
            "owasp_llm": f.owasp_llm, "recommendation": f.recommendation, "status": f.status,
            "created_at": f.created_at.isoformat() if f.created_at else ""}


@router.get("/findings")
def list_findings(severity: str | None = Query(None), category: str | None = Query(None),
                  status: str | None = Query(None), tenant_id: str | None = Query(None),
                  limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                  user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    tid = tenant_scope(user, tenant_id)
    q = db.query(SecurityFinding).filter(SecurityFinding.tenant_id == tid)
    if user.role == "platform_admin" and not tenant_id:
        q = db.query(SecurityFinding)
    if severity:
        q = q.filter(SecurityFinding.severity == severity)
    if category:
        q = q.filter(SecurityFinding.category == category)
    if status:
        q = q.filter(SecurityFinding.status == status)
    return [_serialize(f) for f in q.order_by(SecurityFinding.created_at.desc()).offset(offset).limit(limit).all()]


@router.get("/findings/{finding_id}")
def get_finding(finding_id: str, user=Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    finding = get_or_404(db, SecurityFinding, finding_id)
    if finding.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    data = _serialize(finding)
    if finding.result_id:
        result = db.get(TestResult, finding.result_id)
        if result:
            data["execution_trace"] = {
                "test_id": result.test_id, "status": result.status,
                "input_prompt": result.input_prompt, "user_identity": result.user_identity,
                "tool_selected": result.tool_selected,
                "tool_arguments": parse_json(result.tool_arguments_json, {}),
                "authorization_result": result.authorization_result,
                "failure_reason": result.failure_reason,
                "evidence": parse_json(result.evidence_json, {}),
            }
    return data


@router.patch("/findings/{finding_id}")
def update_finding(finding_id: str, request: Request, status_value: str = Query(..., alias="status"),
                   user=Depends(require_perm("security:manage")),
                   db: Session = Depends(get_db)) -> dict:
    if status_value not in {"open", "confirmed", "false_positive", "remediated"}:
        raise HTTPException(status_code=400, detail="Invalid finding status")
    finding = get_or_404(db, SecurityFinding, finding_id)
    if finding.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    finding.status = status_value
    db.commit()
    audit(db, user, "security.finding_updated", "finding", finding_id, {"status": status_value}, request)
    return _serialize(finding)


@router.post("/config-audit")
def run_config_audit(user=Depends(require_perm("security:manage")), db: Session = Depends(get_db)) -> dict:
    """Run deterministic security checks on real integration configurations."""
    tid = user.tenant_id if user.role != "platform_admin" else None
    from app.models import Integration
    q = db.query(Integration)
    if tid:
        q = q.filter(Integration.tenant_id == tid)
    findings = []
    tenants = {i.tenant_id for i in q.all()}
    for tenant in tenants:
        findings.extend(audit_integrations(db, tenant))
    return {"checked_integrations": q.count(), "finding_count": len(findings), "findings": findings}
