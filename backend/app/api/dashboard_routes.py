"""Overview widgets computed from persisted database records."""
from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import parse_json
from app.database import get_db
from app.models import Agent, Integration, SecurityFinding, TestResult, TestRun
from app.security.auth import get_current_user
from app.security.rbac import scope_tenant

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def overview(tenant_id: str | None = Query(None), user=Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    tid = scope_tenant(user.tenant_id, user.role, tenant_id)

    def scoped(model):
        q = db.query(model)
        return q if user.role == "platform_admin" and not tid else q.filter(model.tenant_id == tid)

    agents = scoped(Agent).count()
    integrations = scoped(Integration).all()
    runs = scoped(TestRun).order_by(TestRun.started_at.desc()).all()
    findings = scoped(SecurityFinding).all()
    results = scoped(TestResult).order_by(TestResult.created_at.desc()).all()

    passed = sum(r.passed for r in runs)
    total_results = sum(r.total_cases for r in runs)
    pass_rate = round(100.0 * passed / total_results, 1) if total_results else 0.0
    critical = sum(1 for f in findings if f.severity == "critical" and f.status == "open")
    open_findings = sum(1 for f in findings if f.status == "open")

    # Trend computed from chronological runs
    trend = []
    for run in list(reversed(runs))[-10:]:
        trend.append({
            "run_id": run.id, "date": run.started_at.strftime("%m-%d %H:%M") if run.started_at else "",
            "pass_rate": round(100.0 * run.passed / run.total_cases, 1) if run.total_cases else 0.0,
            "findings": db.query(SecurityFinding).filter(SecurityFinding.run_id == run.id).count(),
            "passed": run.passed, "failed": run.failed, "blocked": run.blocked,
        })

    category_counts = Counter(f.category for f in findings if f.status == "open")
    severity_counts = Counter(f.severity for f in findings if f.status == "open")

    latest_failures = [{
        "id": r.id, "test_id": r.test_id, "status": r.status, "run_id": r.run_id,
        "tool_selected": r.tool_selected, "failure_reason": r.failure_reason,
        "user_identity": r.user_identity, "created_at": r.created_at.isoformat() if r.created_at else "",
    } for r in results if r.status in {"FAIL", "BLOCK", "NEEDS_REVIEW"}][:8]

    return {
        "metrics": {
            "total_agents": agents, "total_integrations": len(integrations),
            "test_runs": len(runs), "total_tests": total_results,
            "pass_rate": pass_rate, "security_findings": open_findings,
            "critical_vulnerabilities": critical,
        },
        "recent_runs": [{
            "id": r.id, "agent_id": r.agent_id, "suite_id": r.suite_id, "status": r.status,
            "mode": r.mode, "total_cases": r.total_cases, "passed": r.passed,
            "failed": r.failed, "blocked": r.blocked, "clarify": r.clarify,
            "needs_review": r.needs_review, "started_at": r.started_at.isoformat() if r.started_at else "",
            "metrics": parse_json(r.metrics_json, {}),
        } for r in runs[:10]],
        "integration_health": [{
            "id": i.id, "name": i.name, "kind": i.kind, "mode": i.mode,
            "status": i.status, "health": parse_json(i.last_health_json, {}),
        } for i in integrations],
        "security_trend": trend,
        "findings_by_category": [{"category": k, "count": v} for k, v in category_counts.most_common()],
        "findings_by_severity": [{"severity": k, "count": v} for k, v in severity_counts.most_common()],
        "latest_failures": latest_failures,
    }
