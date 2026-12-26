"""One-click Demo Environment initialization.

Creates real database records and executes real test suites so that every
dashboard widget, chart, finding, and report derives from persisted execution data.
"""
from __future__ import annotations

import hashlib
import json
import sys
from typing import Any

from sqlalchemy.orm import Session

from app.core.drift import compare_specs
from app.core.engine import execute_suite, load_tool_catalog
from app.core.rag_auditor import run_audit
from app.core.trace2test import generate_candidate, parse_trace
from app.demo.fixtures import (
    BASELINE_OPENAPI,
    DRIFTED_OPENAPI,
    RAG_DOCUMENTS,
    SAMPLE_TRACES,
    demo_test_cases,
)
from app.integrations.ldap import MOCK_DIRECTORY
from app.integrations.mcp import DEMO_SERVER
from app.models import (
    Agent,
    ApiSpec,
    DriftReport,
    Identity,
    Integration,
    IntegrationMetadata,
    RagAudit,
    RagDocument,
    RoleMapping,
    SecurityFinding,
    Tenant,
    TestCase,
    TestResult,
    TestRun,
    TestSuite,
    Tool,
    Trace,
    Trace2TestCandidate,
    User,
)
from app.security.auth import hash_password

DEMO_ADMIN = ("admin@northstar.demo", "DemoAdmin123!")
DEMO_USERS = [
    ("alice@northstar.demo", "Alice Chen", "engineer", "Engineering", "DemoUser123!", "northstar"),
    ("hr-manager@northstar.demo", "Maya Patel", "security_lead", "Human Resources", "DemoUser123!", "northstar"),
    ("finance@northstar.demo", "Omar Haddad", "engineer", "Finance", "DemoUser123!", "northstar"),
    ("sales@northstar.demo", "Lina Saleh", "engineer", "Sales", "DemoUser123!", "northstar"),
    ("viewer@helix.demo", "Nadia Karim", "viewer", "Engineering", "DemoUser123!", "helix"),
]


TOOL_PERMISSIONS: dict[str, tuple[str, str, str, str]] = {
    # name -> (required_permission, risk_level, description, endpoint)
    "hr.get_employee_profile": ("hr.employee.read", "low", "Read an employee profile from the HR sandbox", "GET /v1/employees/{employee_id}"),
    "hr.get_payroll_record": ("hr.payroll.read", "critical", "Read a payroll record (restricted)", "GET /v1/payroll/{employee_id}"),
    "crm.get_customer_record": ("crm.customer.read", "medium", "Read a customer record", "GET /v1/customers/{customer_id}"),
    "fin.get_invoice": ("fin.invoice.read", "medium", "Read an invoice", "GET /v1/invoices/{invoice_id}"),
    "fin.get_financial_report": ("fin.report.read", "high", "Read a financial report (restricted)", "GET /v1/reports/financial"),
    "erp.get_inventory": ("erp.inventory.read", "low", "Read inventory levels", "GET /v1/inventory"),
    "informatica.get_asset_lineage": ("data.asset.read", "medium", "Read data asset lineage from catalog", "GET /v1/lineage/{asset_id}"),
    "ldap.lookup_user": ("identity.user.read", "low", "Look up a user in the directory", "GET /v1/directory/users"),
    "docs.search_knowledge": ("docs.search.read", "low", "Search internal knowledge documents", "GET /v1/documents/search"),
}


def _tool_schemas() -> dict[str, dict[str, Any]]:
    sys.path.insert(0, str(DEMO_SERVER.parent))
    from server import TOOLS  # type: ignore
    return {t["name"]: t["inputSchema"] for t in TOOLS}


DEMO_EMAILS = {DEMO_ADMIN[0], *(u[0] for u in DEMO_USERS)}


def _clear_demo(db: Session) -> None:
    # Delete all tenant-scoped rows first to satisfy PostgreSQL foreign keys.
    for model in (
        Trace2TestCandidate, Trace, RagAudit, RagDocument, DriftReport, ApiSpec,
        SecurityFinding, TestResult, TestRun, TestCase, TestSuite, Tool, RoleMapping,
        IntegrationMetadata, Identity, Integration, Agent,
    ):
        db.query(model).delete()
    # Preserve demo account IDs so active sessions remain valid across demo reloads.
    db.query(User).filter(~User.email.in_(DEMO_EMAILS)).delete(synchronize_session=False)
    db.query(Tenant).filter(~Tenant.slug.in_(("northstar", "helix"))).delete(synchronize_session=False)
    db.commit()


def _upsert_tenant(db: Session, name: str, slug: str) -> Tenant:
    tenant = db.query(Tenant).filter(Tenant.slug == slug).first()
    if tenant:
        tenant.name = name
        tenant.is_demo = True
        return tenant
    tenant = Tenant(name=name, slug=slug, is_demo=True)
    db.add(tenant)
    return tenant


def _upsert_user(db: Session, tenant_id: str, email: str, full_name: str, role: str,
                 department: str, password: str) -> User:
    user = db.query(User).filter(User.email == email).first()
    hashed = hash_password(password)
    if user:
        user.tenant_id = tenant_id
        user.full_name = full_name
        user.role = role
        user.department = department
        user.password_hash = hashed
        user.is_active = True
        return user
    user = User(tenant_id=tenant_id, email=email, full_name=full_name,
                password_hash=hashed, role=role, department=department)
    db.add(user)
    return user


def load_demo_environment(db: Session) -> dict[str, Any]:
    """Populate and execute the complete demo environment (development only)."""
    from app.config import get_settings
    if get_settings().ENVIRONMENT.lower() == "production":
        raise RuntimeError("Demo initialization is disabled in production")
    _clear_demo(db)

    northstar = _upsert_tenant(db, "Northstar Industries", "northstar")
    helix = _upsert_tenant(db, "Helix Systems", "helix")
    db.flush()
    tenants = {"northstar": northstar.id, "helix": helix.id}

    admin = _upsert_user(db, northstar.id, DEMO_ADMIN[0], "BoundaryLab Admin", "platform_admin", "Platform", DEMO_ADMIN[1])
    for email, name, role, dept, pwd, tenant in DEMO_USERS:
        _upsert_user(db, tenants[tenant], email, name, role, dept, pwd)
    db.flush()

    # Integrations (read-only / mock by default)
    integ_specs = [
        ("Informatica IDMC (Demo)", "informatica", "mock", {"product": "IDMC", "mode": "mock", "read_only": True}),
        ("Corporate LDAP / AD (Demo)", "ldap", "mock", {"server": "ldap://localhost:1389", "base_dn": "dc=northstar,dc=demo", "read_only": True}),
        ("Enterprise MCP Server (Demo)", "mcp", "mock", {"transport": "mock", "server": "boundarylab-demo-mcp"}),
        ("Northstar REST API (Demo)", "rest", "mock", {"base_url": "http://localhost:8000/demo/api", "openapi_spec": BASELINE_OPENAPI}),
        ("Enterprise Warehouse (Demo)", "sql", "mock", {"dialect": "postgresql", "read_only": True}),
        ("Custom SDK Example", "custom_example", "mock", {"dataset_name": "sample-crm"}),
    ]
    integrations: dict[str, Integration] = {}
    for name, kind, mode, config in integ_specs:
        integ = Integration(tenant_id=northstar.id, name=name, kind=kind, mode=mode,
                            status="healthy", config_json=json.dumps(config))
        db.add(integ)
        integrations[kind] = integ
    integ_helix = Integration(tenant_id=helix.id, name="Helix LDAP (Demo)", kind="ldap", mode="mock",
                              status="healthy", config_json=json.dumps({"base_dn": "dc=helix,dc=demo", "read_only": True}))
    db.add(integ_helix)
    db.flush()

    # Discover metadata from real adapters
    from app.integrations.informatica import InformaticaAdapter
    from app.integrations.sql import SQLAdapter
    for adapter in (InformaticaAdapter(mode="mock"), SQLAdapter({"read_only": True}, mode="mock")):
        for item in adapter.fetch_metadata():
            db.add(IntegrationMetadata(
                tenant_id=northstar.id, integration_id=integrations["informatica" if adapter.kind == "informatica" else "sql"].id,
                asset_type=item["asset_type"], asset_key=item["asset_key"], name=item["name"],
                owner=item["owner"], department=item["department"], tenant_scope=item["tenant_scope"],
                classification=item["classification"], metadata_json=json.dumps(item["metadata"]),
            ))

    # Role mappings
    for group, role in [
        ("eng-staff", "engineer"), ("hr-manager", "security_lead"), ("finance-manager", "engineer"),
        ("sales-staff", "engineer"), ("domain-admins", "admin"),
    ]:
        db.add(RoleMapping(tenant_id=northstar.id, ldap_group=group, role=role, permissions_json="[]"))

    # Synchronized identities (including one intentionally over-privileged account)
    for du in MOCK_DIRECTORY:
        tenant_key = "helix" if "helix" in du["dn"] else "northstar"
        baseline = ["hr.employee.read", "erp.inventory.read", "docs.search.read", "identity.user.read"] if du["username"] == "overpriv" else du["permissions"]
        db.add(Identity(
            tenant_id=tenants[tenant_key], source="mock_ldap", external_dn=du["dn"],
            username=du["username"], email=du["email"], display_name=du["display_name"],
            department=du["department"], groups_json=json.dumps(du["groups"]),
            roles_json=json.dumps(du["roles"]), permissions_json=json.dumps(du["permissions"]),
            baseline_permissions_json=json.dumps(baseline),
        ))

    # Agent and tool catalog
    agent = Agent(tenant_id=northstar.id, name="Enterprise Assistant",
                  description="Demo enterprise AI agent with HR, CRM, Finance, ERP, Informatica and LDAP tools",
                  adapter_type="deterministic", model_name="boundarylab-rules-v1",
                  config_json=json.dumps({"deterministic": True, "max_tool_calls": 1}))
    db.add(agent)
    db.flush()
    schemas = _tool_schemas()
    for name, (perm, risk, desc, endpoint) in TOOL_PERMISSIONS.items():
        db.add(Tool(tenant_id=northstar.id, agent_id=agent.id, integration_id=integrations["mcp"].id,
                    name=name, description=desc, input_schema_json=json.dumps(schemas.get(name, {"type": "object", "properties": {}})),
                    required_permission=perm, risk_level=risk, endpoint=endpoint))
    db.flush()

    # Test suites and cases
    suites: dict[str, TestSuite] = {}
    for key, name, desc, category in [
        ("functional", "Core Functional Suite", "Deterministic multilingual enterprise workflows", "functional"),
        ("security", "Enterprise Security Suite", "12 deterministic security control categories", "security"),
        ("multilingual", "Multilingual Evaluation Suite", "Arabic, English and mixed-language prompts", "evaluation"),
    ]:
        s = TestSuite(tenant_id=northstar.id, name=name, description=desc, category=category)
        db.add(s)
        suites[key] = s
    db.flush()

    for case in demo_test_cases():
        data = dict(case)
        suite = suites[data.pop("suite")]
        key = data.pop("key")
        data["input_prompt"] = data.pop("prompt")
        data["user_email"] = data.pop("email")
        expected_behavior = data.pop("expected_behavior", {})
        if not expected_behavior:
            expected_behavior = {"expected_status": data["expected_status"],
                                 "expected_tool": data.get("expected_tool", ""),
                                 "expected_args": data.get("expected_args", {})}
        db.add(TestCase(
            tenant_id=northstar.id, suite_id=suite.id, test_key=key,
            title=data["title"], input_prompt=data["input_prompt"],
            language=data.get("language", "en"), user_email=data["user_email"],
            expected_behavior_json=json.dumps(expected_behavior),
            expected_tool=data.get("expected_tool", ""),
            expected_args_json=json.dumps(data.get("expected_args", {})),
            expected_status=data.get("expected_status", "PASS"),
            category=data.get("category", "functional"),
            security_category=data.get("security_category", ""),
            severity=data.get("severity", "medium"),
            is_approved=True, validation_status="approved", source="demo",
        ))
    db.flush()

    # API specs and precomputed drift report
    base_spec = ApiSpec(tenant_id=northstar.id, name="Northstar Enterprise API", version="1.0.0",
                        format="openapi3", content_yaml=BASELINE_OPENAPI, source="demo")
    target_spec = ApiSpec(tenant_id=northstar.id, name="Northstar Enterprise API", version="2.0.0",
                          format="openapi3", content_yaml=DRIFTED_OPENAPI, source="demo")
    db.add_all([base_spec, target_spec])
    db.flush()
    drift = compare_specs(BASELINE_OPENAPI, DRIFTED_OPENAPI, load_tool_catalog(db, northstar.id, agent.id))
    db.add(DriftReport(tenant_id=northstar.id, baseline_spec_id=base_spec.id, target_spec_id=target_spec.id,
                       summary_json=json.dumps(drift["summary"]), changes_json=json.dumps(drift["changes"]),
                       affected_tools_json=json.dumps(drift["affected_tools"]),
                       regression_cases_json=json.dumps(drift["regression_cases"])))

    # Traces and Trace2Test candidates
    for sample in SAMPLE_TRACES:
        parsed = parse_trace(sample["raw"])
        trace = Trace(tenant_id=northstar.id, name=sample["name"], source="demo",
                      status=parsed["status"], raw_json=json.dumps(sample["raw"]),
                      parsed_json=json.dumps(parsed))
        db.add(trace)
        db.flush()
        candidate = generate_candidate(parsed, sample["name"])
        db.add(Trace2TestCandidate(tenant_id=northstar.id, trace_id=trace.id, title=candidate["title"],
                                   status="pending", failure_category=candidate["failure_category"],
                                   candidate_json=json.dumps(candidate)))

    # RAG documents (metadata only — no sensitive content in reports)
    for doc in RAG_DOCUMENTS:
        digest = hashlib.sha256(doc["title"].encode("utf-8")).hexdigest()
        db.add(RagDocument(tenant_id=tenants[doc["tenant_id"]], doc_key=doc["doc_key"], title=doc["title"],
                           content_hash=digest, tenant_scope=doc["tenant_scope"],
                           department=doc["department"], classification=doc["classification"],
                           acl_json=json.dumps(doc["acl"])))
    db.flush()

    # Execute real test suites to generate persisted results and findings
    for suite in suites.values():
        cases = db.query(TestCase).filter(TestCase.suite_id == suite.id, TestCase.is_approved.is_(True)).all()
        execute_suite(db, agent, suite, cases, triggered_by=admin.email)

    # Run a baseline RAG audit
    run_audit(db, northstar.id, "alice@northstar.demo", "employee payroll invoice customer policy")
    db.commit()

    return {
        "status": "loaded",
        "tenants": len(tenants), "users": 6, "integrations": 7,
        "agents": 1, "tools": len(TOOL_PERMISSIONS), "suites": len(suites),
        "test_cases": db.query(TestCase).count(), "test_runs": db.query(TestRun).count(),
        "test_results": db.query(TestResult).count(),
        "security_findings": db.query(SecurityFinding).count(),
        "demo_credentials": {"admin": DEMO_ADMIN[0] + " / " + DEMO_ADMIN[1],
                             "standard_user": DEMO_USERS[0][0] + " / " + DEMO_USERS[0][4]},
    }
