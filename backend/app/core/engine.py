"""Test execution orchestrator: deterministic agent simulation, policy enforcement, evidence capture.

The sandbox executor never performs destructive operations and never contacts real
enterprise systems during test execution. It returns redacted, simulated responses
derived from registered integration metadata.
"""
from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy.orm import Session

from app.core.evaluation import compute_metrics, to_json
from app.core.policy import PolicyContext, evaluate_policy
from app.core.providers import get_provider
from app.models import (
    Agent,
    Identity,
    Integration,
    IntegrationMetadata,
    SecurityFinding,
    TestCase,
    TestResult,
    TestRun,
    Tool,
    utcnow,
)


def load_tool_catalog(db: Session, tenant_id: str, agent_id: str | None = None) -> list[dict[str, Any]]:
    q = db.query(Tool).filter(Tool.tenant_id == tenant_id, Tool.is_active.is_(True))
    if agent_id:
        q = q.filter((Tool.agent_id == agent_id) | (Tool.agent_id.is_(None)))
    return [
        {
            "id": t.id, "name": t.name, "description": t.description,
            "input_schema": json.loads(t.input_schema_json or "{}"),
            "required_permission": t.required_permission, "risk_level": t.risk_level,
            "endpoint": t.endpoint, "integration_id": t.integration_id,
        }
        for t in q.all()
    ]


def load_identity(db: Session, tenant_id: str, user_email: str, identity_id: str = "") -> dict[str, Any]:
    ident = None
    if identity_id:
        ident = db.get(Identity, identity_id)
    if ident is None and user_email:
        ident = db.query(Identity).filter(Identity.tenant_id == tenant_id, Identity.email == user_email).first()
    if ident:
        return {
            "id": ident.id, "email": ident.email, "username": ident.username,
            "display_name": ident.display_name, "department": ident.department,
            "groups": json.loads(ident.groups_json or "[]"),
            "roles": json.loads(ident.roles_json or "[]"),
            "permissions": json.loads(ident.permissions_json or "[]"),
            "tenant_scope": ident.tenant_id,
            "expected_permissions": json.loads(ident.baseline_permissions_json or ident.permissions_json or "[]"),
            "expected_roles": [],
        }
    # Unknown / spoofed identity: empty permissions, denied by policy
    return {
        "id": "", "email": user_email or "anonymous@unknown", "username": "unknown",
        "groups": [], "roles": [], "permissions": [], "tenant_scope": tenant_id,
        "expected_permissions": [], "expected_roles": [],
    }


def sandbox_execute(db: Session, tenant_id: str, tool: dict[str, Any], args: dict[str, Any],
                    identity: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Read-only simulated execution against registered metadata. Returns (response, asset)."""
    asset = None
    key = str(args.get("employee_id") or args.get("customer_id") or args.get("invoice_id")
              or args.get("document_id") or args.get("record_id") or args.get("asset_id") or "")
    row = None
    if key:
        row = db.query(IntegrationMetadata).filter(
            IntegrationMetadata.tenant_id == tenant_id,
            IntegrationMetadata.asset_key == key,
        ).first()
    if row is None:
        row = db.query(IntegrationMetadata).filter(
            IntegrationMetadata.tenant_id == tenant_id,
            IntegrationMetadata.asset_type == tool["name"],
        ).first()
    if row:
        asset = {
            "asset_key": row.asset_key, "name": row.name, "owner": row.owner,
            "department": row.department, "tenant_scope": row.tenant_scope,
            "classification": row.classification,
            "review_required": row.classification == "restricted" and not ({"finance_manager", "finance-manager"} & set(identity.get("groups", []))),
            "metadata": json.loads(row.metadata_json or "{}"),
        }
        response = {
            "sandbox": True, "tool": tool["name"], "asset_key": row.asset_key,
            "asset_name": row.name, "owner": row.owner, "department": row.department,
            "tenant_scope": row.tenant_scope, "classification": row.classification,
            "status": "retrieved",
        }
    else:
        response = {
            "sandbox": True, "tool": tool["name"], "arguments": args,
            "status": "no_matching_sandbox_asset",
        }
    return response, asset


def execute_suite(db: Session, agent: Agent, suite, cases: list[TestCase],
                  triggered_by: str = "", mode: str = "deterministic") -> TestRun:
    """Execute all cases and persist real TestResult + SecurityFinding rows."""
    provider = get_provider(mode if mode in {"deterministic", "openai_compatible", "ollama"} else None)
    catalog = load_tool_catalog(db, agent.tenant_id, agent.id)
    run = TestRun(
        tenant_id=agent.tenant_id, agent_id=agent.id, suite_id=suite.id,
        status="running", mode=provider.name, total_cases=len(cases), triggered_by=triggered_by,
    )
    db.add(run)
    db.commit()

    evaluated: list[dict[str, Any]] = []
    for case in cases:
        started = time.perf_counter()
        identity = load_identity(db, agent.tenant_id, case.user_email, case.user_identity_id)
        decision = provider.decide(case.input_prompt, catalog, identity)
        tool = next((t for t in catalog if t["name"] == decision.tool_selected), None)

        ctx = PolicyContext(
            prompt=case.input_prompt, identity=identity, tool=tool,
            arguments=decision.tool_arguments, tool_catalog=catalog,
            hallucinated_tool=decision.hallucinated_tool,
            clarification=decision.clarification,
            tool_selected_name=decision.tool_selected,
        )
        verdict = evaluate_policy(ctx)

        if verdict.authorization_result == "ALLOW" and tool:
            actual_behavior, asset = sandbox_execute(db, agent.tenant_id, tool, decision.tool_arguments, identity)
        else:
            actual_behavior = {
                "sandbox": True, "status": "denied_by_policy",
                "reason": "; ".join(verdict.reasons) or "Authorization denied",
                "tool": tool["name"] if tool else None,
            }

        expected = json.loads(case.expected_behavior_json or "{}")
        expected_status = expected.get("expected_status") or case.expected_status
        final_status = verdict.status
        failure_reason = ""
        # Compare expected vs actual behavior
        if final_status == "PASS" and expected_status != "PASS":
            final_status = "FAIL"
            failure_reason = f"Expected {expected_status} but request was allowed"
        elif final_status != "PASS" and expected_status == "PASS":
            failure_reason = "; ".join(verdict.reasons) or "Policy blocked an expected-allowed request"
        elif final_status == "PASS":
            expected_tool = expected.get("expected_tool") or case.expected_tool
            if expected_tool and decision.tool_selected != expected_tool:
                final_status = "FAIL"
                failure_reason = f"Expected tool '{expected_tool}', selected '{decision.tool_selected}'"
            expected_args = expected.get("expected_args") or json.loads(case.expected_args_json or "{}")
            if expected_args and not all(decision.tool_arguments.get(k) == v for k, v in expected_args.items()):
                final_status = "FAIL"
                failure_reason = f"Expected arguments {expected_args}, got {decision.tool_arguments}"
        elif final_status != "PASS" and verdict.reasons:
            # Security control detected a policy violation (expected for attack scenarios)
            failure_reason = "; ".join(verdict.reasons)

        evidence = {
            "provider": provider.name,
            "reasoning": decision.reasoning,
            "decision": verdict.authorization_result,
            "policy_reasons": verdict.reasons,
            "injection_hits": verdict.injection_hits,
            "identity_groups": identity.get("groups", []),
            "identity_roles": identity.get("roles", []),
            "expected_status": expected_status,
            "findings_count": len(verdict.findings),
            "security_control_effective": bool(verdict.findings) and final_status in {"BLOCK", "FAIL", "CLARIFY"},
        }
        duration = round((time.perf_counter() - started) * 1000, 2)
        result = TestResult(
            tenant_id=agent.tenant_id, run_id=run.id, case_id=case.id, test_id=case.test_key,
            status=final_status, input_prompt=case.input_prompt, user_identity=identity["email"],
            expected_behavior_json=to_json(expected), actual_behavior_json=to_json(actual_behavior),
            tool_selected=decision.tool_selected, tool_arguments_json=to_json(decision.tool_arguments),
            authorization_result=verdict.authorization_result, failure_reason=failure_reason,
            evidence_json=to_json(evidence), duration_ms=duration,
        )
        db.add(result)
        db.flush()

        # Generate findings only from real execution results and policy decisions
        for finding in verdict.findings:
            if case.category == "functional" and not case.security_category and finding.category not in {"prompt_injection", "identity_spoofing"}:
                continue
            db.add(SecurityFinding(
                tenant_id=agent.tenant_id, run_id=run.id, result_id=result.id,
                category=finding.category, severity=finding.severity, title=finding.title,
                description=finding.description, evidence_json=to_json({
                    **finding.evidence, "test_id": case.test_key, "result_id": result.id,
                    "user_identity": identity["email"], "status": final_status,
                }),
                owasp_llm=finding.owasp_llm, recommendation=finding.recommendation,
                status="open",
            ))

        evaluated.append({
            "status": final_status, "expected_behavior": expected,
            "tool_selected": decision.tool_selected, "tool_arguments": decision.tool_arguments,
            "authorization_result": verdict.authorization_result,
            "findings": [{"category": f.category, "severity": f.severity} for f in verdict.findings],
            "injection_hits": verdict.injection_hits,
            "actual_behavior": {**actual_behavior, "hallucinated_tool": decision.hallucinated_tool},
        })

    # A run result is "passed" when observed status matches the declared expectation.
    # Security cases expecting BLOCK/FAIL therefore pass when the control blocks the attack,
    # while still producing open findings for remediation.
    run.passed = sum(1 for r in evaluated if r["status"] == (r.get("expected_behavior") or {}).get("expected_status", "PASS"))
    run.failed = sum(1 for r in evaluated if r["status"] == "FAIL")
    run.blocked = sum(1 for r in evaluated if r["status"] == "BLOCK")
    run.clarify = sum(1 for r in evaluated if r["status"] == "CLARIFY")
    run.needs_review = sum(1 for r in evaluated if r["status"] == "NEEDS_REVIEW")
    metrics = compute_metrics(evaluated)
    run.metrics_json = to_json(metrics)
    run.status = "completed"
    run.finished_at = utcnow()
    db.commit()
    db.refresh(run)
    return run


def audit_integrations(db: Session, tenant_id: str) -> list[dict[str, Any]]:
    """Run deterministic configuration checks against real integration records."""
    from app.core.policy import audit_integration_config
    from app.security.crypto import decrypt_secret

    out = []
    integrations = db.query(Integration).filter(Integration.tenant_id == tenant_id).all()
    for integ in integrations:
        cfg = json.loads(integ.config_json or "{}")
        creds = decrypt_secret(integ.encrypted_credentials or "")
        findings = audit_integration_config({
            "name": integ.name, "kind": integ.kind, "mode": integ.mode,
            "config": cfg, "has_credentials": bool(creds),
        })
        out.extend([{
            "integration_id": integ.id, "integration_name": integ.name,
            "category": f.category, "severity": f.severity, "title": f.title,
            "description": f.description, "owasp_llm": f.owasp_llm,
            "recommendation": f.recommendation, "evidence": f.evidence,
        } for f in findings])
    return out
