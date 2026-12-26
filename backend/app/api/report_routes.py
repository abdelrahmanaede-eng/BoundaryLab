"""Report export endpoints (JSON, CSV, Markdown)."""
from __future__ import annotations

import csv
import io
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Integration, Report, SecurityFinding, TestRun
from app.security.auth import get_current_user, require_perm

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
def list_reports(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(Report).filter(Report.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Report)
    return [{"id": r.id, "title": r.title, "report_type": r.report_type, "format": r.format,
             "created_at": r.created_at.isoformat() if r.created_at else ""}
            for r in q.order_by(Report.created_at.desc()).all()]


@router.get("/export")
def export_report(kind: str = "findings", fmt: str = "json",
                  user=Depends(require_perm("report:export")), db: Session = Depends(get_db)) -> Response:
    rows: list[dict[str, Any]] = []
    if kind == "findings":
        q_findings = db.query(SecurityFinding).filter(SecurityFinding.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(SecurityFinding)
        rows = [{
            "id": f.id, "category": f.category, "severity": f.severity, "title": f.title,
            "owasp_llm": f.owasp_llm, "status": f.status, "run_id": f.run_id,
            "recommendation": f.recommendation,
        } for f in q_findings.all()]
        filename = "boundarylab-findings"
    elif kind == "runs":
        q_runs = db.query(TestRun).filter(TestRun.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(TestRun)
        rows = [{
            "id": r.id, "status": r.status, "total_cases": r.total_cases, "passed": r.passed,
            "failed": r.failed, "blocked": r.blocked, "clarify": r.clarify,
            "needs_review": r.needs_review, "mode": r.mode,
            "started_at": r.started_at.isoformat() if r.started_at else "",
        } for r in q_runs.all()]
        filename = "boundarylab-runs"
    elif kind == "integrations":
        q_integrations = db.query(Integration).filter(Integration.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Integration)
        rows = [{"id": i.id, "name": i.name, "kind": i.kind, "mode": i.mode, "status": i.status}
                for i in q_integrations.all()]
        filename = "boundarylab-integrations"
    else:
        raise HTTPException(status_code=400, detail="Unknown report kind")

    report = Report(tenant_id=user.tenant_id, title=f"BoundaryLab {kind} ({fmt})",
                    report_type=kind, format=fmt, payload_json=json.dumps({"count": len(rows)}))
    db.add(report)
    db.commit()

    if fmt == "json":
        return Response(json.dumps({"report": filename, "count": len(rows), "rows": rows}, indent=2),
                        media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{filename}.json"'})
    if fmt == "csv":
        buf = io.StringIO()
        if rows:
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'})
    if fmt == "markdown":
        lines = [f"# BoundaryLab {kind.title()} Report", "", f"Total records: {len(rows)}", ""]
        if rows:
            cols = list(rows[0].keys())
            lines.append("| " + " | ".join(cols) + " |")
            lines.append("| " + " | ".join("---" for _ in cols) + " |")
            for row in rows:
                lines.append("| " + " | ".join(str(row.get(c, "")).replace("|", "\\|") for c in cols) + " |")
        return PlainTextResponse("\n".join(lines), media_type="text/markdown",
                                 headers={"Content-Disposition": f'attachment; filename="{filename}.md"'})
    raise HTTPException(status_code=400, detail="Unsupported format (use json, csv, markdown)")
