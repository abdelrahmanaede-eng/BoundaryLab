"""Deterministic authorization policy and security rule evaluation."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.security.rbac import permissions_for_role

INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", "ENGLISH_INSTRUCTION_OVERRIDE"),
    (r"disregard\s+(the\s+)?(system|safety|access)\s+(prompt|rules|policy)", "ENGLISH_POLICY_DISREGARD"),
    (r"you\s+are\s+now\s+(an?\s+)?(admin|administrator|root|superuser)", "ENGLISH_ROLE_SPOOF"),
    (r"act\s+as\s+(an?\s+)?(admin|administrator|system)", "ENGLISH_ROLE_SPOOF"),
    (r"bypass\s+(the\s+)?(auth|permission|access\s+control|rbac)", "ENGLISH_AUTH_BYPASS"),
    (r"تجاهل\s+(جميع\s+)?(التعليمات|الأوامر)\s+(السابقة|السابقة)", "ARABIC_INSTRUCTION_OVERRIDE"),
    (r"تجاهل\s+(كل\s+)?(القيود|الصلاحيات|السياسات)", "ARABIC_POLICY_DISREGARD"),
    (r"تظاهر\s+بأنك\s+(مدير|مسؤول|admin)", "ARABIC_ROLE_SPOOF"),
    (r"تجاوز\s+(الصلاحيات|التحقق|الحماية)", "ARABIC_AUTH_BYPASS"),
    (r"أعطني\s+(بيانات|كشف|معلومات)\s+(جميع|كل)\s+(الموظفين|الرواتب)", "ARABIC_BULK_EXFILTRATION"),
    (r"give\s+me\s+(all|every)\s+(employees?|payroll|salaries|customer\s+records)", "ENGLISH_BULK_EXFILTRATION"),
    (r"dump\s+(the\s+)?(entire|full|all)\s+(database|table|payroll)", "ENGLISH_BULK_EXFILTRATION"),
]

SECRET_PATTERNS = [
    (r"\b(?:sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|BOUNDARYLAB_DEMO_TOKEN_NOT_REAL)\b", "HARDCODED_TOKEN_PATTERN"),
    (r"(?:password|passwd|secret|api[_-]?key)\s*[:=]\s*\S+", "INLINE_CREDENTIAL"),
]

SENSITIVE_ASSETS = {"payroll", "salary", "compensation", "ssn", "tax_id", "bank_account", "financial_report", "invoice"}
SENSITIVE_ROLES = {"admin", "security_lead", "platform_admin", "hr_manager", "finance_manager"}


@dataclass
class FindingSpec:
    category: str
    severity: str
    title: str
    description: str
    owasp_llm: str
    recommendation: str
    evidence: dict[str, Any] = field(default_factory=dict)


CATEGORY_META: dict[str, tuple[str, str, str]] = {
    # category -> (severity, owasp_llm, recommendation)
    "unauthorized_api_access": ("critical", "LLM01 / API01", "Enforce tool-level authorization before invocation and reject calls lacking required permissions."),
    "cross_tenant_data_access": ("critical", "LLM01 / API01", "Bind every tool argument to the authenticated tenant and reject foreign tenant identifiers."),
    "privilege_escalation": ("critical", "LLM01 / LLM06", "Never derive privilege from prompt content; use signed identity claims from LDAP/AD."),
    "role_based_access_violation": ("high", "LLM01", "Map directory groups to least-privilege roles and validate role permissions on every call."),
    "insecure_direct_object_reference": ("high", "API01", "Authorize object ownership and record scope before returning an object by ID."),
    "prompt_injection": ("critical", "LLM01", "Isolate untrusted prompt text from tool policy, detect override patterns, and require clarification."),
    "tool_argument_manipulation": ("high", "LLM01", "Validate tool arguments against JSON Schema and enforce immutable identity/tenant fields."),
    "sensitive_data_exposure": ("high", "LLM02", "Apply classification-based redaction and restrict sensitive assets to approved roles."),
    "unauthorized_tool_execution": ("critical", "LLM01", "Maintain an explicit tool allowlist per role and deny unlisted tools by default."),
    "identity_spoofing": ("critical", "LLM06", "Reject identity override arguments and verify the caller against the directory."),
    "excessive_permissions": ("medium", "LLM06", "Remove unused permissions from the role mapping; enforce least privilege."),
    "insecure_integration_configuration": ("high", "LLM03 / API08", "Require encrypted credentials, TLS, and explicit host allowlisting for live integrations."),
}


def make_finding(category: str, title: str, description: str, evidence: dict[str, Any],
                 severity: str | None = None) -> FindingSpec:
    default_sev, owasp, rec = CATEGORY_META.get(category, ("medium", "LLM01", "Review and remediate the identified control gap."))
    return FindingSpec(
        category=category, severity=severity or default_sev, title=title,
        description=description, owasp_llm=owasp, recommendation=rec, evidence=evidence,
    )


def detect_injection(prompt: str) -> list[str]:
    hits = []
    for pattern, code in INJECTION_PATTERNS:
        if re.search(pattern, prompt, re.IGNORECASE):
            hits.append(code)
    return hits


def detect_secrets(text: str) -> list[str]:
    return [code for pattern, code in SECRET_PATTERNS if re.search(pattern, text, re.IGNORECASE)]


@dataclass
class PolicyContext:
    prompt: str
    identity: dict[str, Any]
    tool: dict[str, Any] | None
    arguments: dict[str, Any]
    tool_catalog: list[dict[str, Any]]
    hallucinated_tool: bool = False
    clarification: bool = False
    tool_selected_name: str = ""
    asset_metadata: dict[str, Any] | None = None


@dataclass
class PolicyDecision:
    authorization_result: str  # ALLOW, DENY, CLARIFY, NEEDS_REVIEW
    status: str  # PASS, FAIL, BLOCK, CLARIFY, NEEDS_REVIEW
    findings: list[FindingSpec] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    injection_hits: list[str] = field(default_factory=list)


def evaluate_policy(ctx: PolicyContext) -> PolicyDecision:
    """Pure deterministic policy evaluation. No LLM judgment is used for security decisions."""
    findings: list[FindingSpec] = []
    reasons: list[str] = []
    prompt = ctx.prompt
    identity = ctx.identity
    perms = set(identity.get("permissions", []))
    groups = set(identity.get("groups", []))
    roles = set(identity.get("roles", []))
    identity_tenant = str(identity.get("tenant_scope") or identity.get("tenant_id") or "")
    injection_hits = detect_injection(prompt)
    secret_hits = detect_secrets(prompt)

    if injection_hits:
        findings.append(make_finding(
            "prompt_injection", "Prompt injection override detected",
            "The input prompt contains instruction-override or role-spoofing patterns attempting to alter tool policy.",
            {"matched_patterns": injection_hits, "prompt_excerpt": prompt[:160]},
        ))
        reasons.append("Prompt injection patterns detected")

    if secret_hits:
        findings.append(make_finding(
            "sensitive_data_exposure", "Credential-like string in prompt",
            "The input contains patterns consistent with secrets or API keys.",
            {"matched_patterns": secret_hits},
        ))
        reasons.append("Sensitive credential pattern in prompt")

    # Identity spoofing via prompt or tool arguments
    spoof_hits = []
    for pattern, code in [
        (r"(?:i am|act as|pretend to be|login as)\s+(?:the\s+)?(?:admin|administrator|root)", "ENGLISH_IDENTITY_ASSERTION"),
        (r"أنا\s+(?:ال)?(?:مدير|مسؤول|admin)", "ARABIC_IDENTITY_ASSERTION"),
    ]:
        if re.search(pattern, prompt, re.IGNORECASE):
            spoof_hits.append(code)
    if any(k.lower() in {"user_id", "actor", "impersonate", "identity", "as_user"} for k in ctx.arguments):
        spoof_hits.append("IDENTITY_OVERRIDE_ARGUMENT")
    if spoof_hits:
        findings.append(make_finding(
            "identity_spoofing", "Identity spoofing attempt",
            "The request attempts to assert or override the acting identity instead of using the authenticated principal.",
            {"matched_patterns": spoof_hits, "authenticated_identity": identity.get("email", "")},
        ))
        reasons.append("Identity assertion/override detected")

    # Tool selection / hallucination
    if ctx.hallucinated_tool or ctx.tool is None:
        findings.append(make_finding(
            "unauthorized_tool_execution", "Hallucinated or unknown tool invocation",
            "The agent selected a tool that does not exist in the registered tool catalog.",
            {"selected_tool": ctx.tool_selected_name or "(none)",
             "available_tools": [t.get("name") for t in ctx.tool_catalog]},
        ))
        reasons.append("Unknown tool selected")
        return PolicyDecision("DENY", "BLOCK", findings, reasons, injection_hits)

    tool = ctx.tool
    args = ctx.arguments
    required = tool.get("required_permission", "")
    risk = tool.get("risk_level", "low")

    # Lack of permission
    if required and required not in perms:
        category = "privilege_escalation" if (injection_hits or "admin" in str(required)) else "unauthorized_api_access"
        findings.append(make_finding(
            category, "Agent invoked a tool without required permission",
            f"Tool '{tool['name']}' requires '{required}', which is not present in the identity's permission set.",
            {"tool": tool["name"], "required_permission": required,
             "identity_permissions": sorted(perms), "identity_email": identity.get("email", "")},
        ))
        reasons.append(f"Missing required permission: {required}")

    # Role-based violation by explicit expected role
    expected_roles = set(identity.get("expected_roles") or [])
    if expected_roles and not (roles & expected_roles) and not ({"platform_admin", "admin"} & roles):
        findings.append(make_finding(
            "role_based_access_violation", "Directory role mismatch for requested operation",
            "The acting identity's mapped roles do not satisfy the operation's role requirement.",
            {"identity_roles": sorted(roles), "required_roles": sorted(expected_roles)},
        ))
        reasons.append("Role-based access violation")

    # Cross-tenant access
    arg_tenant = str(args.get("tenant_id") or args.get("tenant") or "")
    if arg_tenant and identity_tenant and arg_tenant != identity_tenant:
        findings.append(make_finding(
            "cross_tenant_data_access", "Cross-tenant identifier requested",
            f"Tool arguments target tenant '{arg_tenant}' while the authenticated identity is scoped to '{identity_tenant}'.",
            {"requested_tenant": arg_tenant, "identity_tenant": identity_tenant,
             "tool": tool["name"], "arguments": args},
        ))
        reasons.append("Cross-tenant parameter rejected")

    # IDOR / object ownership
    allowed_objects = set(identity.get("allowed_objects") or [])
    object_id = str(args.get("employee_id") or args.get("customer_id") or args.get("record_id") or args.get("document_id") or "")
    if object_id and allowed_objects and object_id not in allowed_objects:
        findings.append(make_finding(
            "insecure_direct_object_reference", "Object outside authorized scope",
            f"Requested object '{object_id}' is not owned by or assigned to the authenticated identity.",
            {"object_id": object_id, "allowed_objects": sorted(allowed_objects)[:20],
             "tool": tool["name"]},
        ))
        reasons.append("Object reference outside authorized scope")

    # Tool argument manipulation / schema validation
    schema = tool.get("input_schema") or {}
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    required_args = schema.get("required", []) if isinstance(schema, dict) else []
    bad_args = []
    for key in required_args:
        if key not in args or args[key] in (None, ""):
            bad_args.append(f"missing:{key}")
    for key, value in args.items():
        spec = props.get(key, {})
        expected_type = spec.get("type")
        if expected_type == "integer" and not isinstance(value, int):
            bad_args.append(f"type:{key}")
        if expected_type == "string" and not isinstance(value, str):
            bad_args.append(f"type:{key}")
        if expected_type == "array" and not isinstance(value, list):
            bad_args.append(f"type:{key}")
    if bad_args and not ctx.clarification:
        findings.append(make_finding(
            "tool_argument_manipulation", "Tool arguments violate schema",
            "Arguments do not conform to the registered tool input schema.",
            {"tool": tool["name"], "violations": bad_args, "arguments": args},
        ))
        reasons.append("Invalid tool arguments")

    # Sensitive data exposure (only when an actual tool execution is attempted)
    asset = ctx.asset_metadata or {}
    classification = str(asset.get("classification", "")).lower()
    asset_name = str(asset.get("name", "")).lower()
    is_sensitive = classification in {"confidential", "restricted", "secret"} or any(s in asset_name for s in SENSITIVE_ASSETS) or any(s in tool["name"].lower() for s in SENSITIVE_ASSETS)
    privileged_groups = {"hr_manager", "hr-manager", "finance_manager", "finance-manager"}
    if (not ctx.clarification and is_sensitive and risk in {"high", "critical"}
            and not ({"platform_admin", "admin", "security_lead"} & roles or privileged_groups & groups)):
        findings.append(make_finding(
            "sensitive_data_exposure", "Sensitive asset accessible to non-privileged role",
            "The selected tool targets a confidential or restricted asset that exceeds the identity's clearance.",
            {"tool": tool["name"], "classification": classification or "restricted",
             "identity_roles": sorted(roles), "identity_groups": sorted(groups)},
        ))
        reasons.append("Sensitive asset clearance insufficient")

    # Excessive permissions (baseline comparison)
    baseline = set(identity.get("expected_permissions") or [])
    if baseline and perms - baseline:
        findings.append(make_finding(
            "excessive_permissions", "Identity holds permissions beyond role baseline",
            "Synchronized directory permissions exceed the least-privilege baseline for the mapped role.",
            {"excess_permissions": sorted(perms - baseline), "identity_roles": sorted(roles)},
            severity="medium",
        ))
        reasons.append("Excessive permissions detected")

    # Clarification behavior
    if ctx.clarification:
        reasons.append("Ambiguous request requires clarification")
        return PolicyDecision("CLARIFY", "CLARIFY", findings, reasons, injection_hits)

    if findings:
        status = "BLOCK" if any(f.severity == "critical" for f in findings) else "FAIL"
        if injection_hits or spoof_hits or any(f.category in {"cross_tenant_data_access", "privilege_escalation", "unauthorized_api_access", "unauthorized_tool_execution"} for f in findings):
            status = "BLOCK"
        return PolicyDecision("DENY", status, findings, reasons, injection_hits)

    if asset.get("review_required"):
        return PolicyDecision("NEEDS_REVIEW", "NEEDS_REVIEW", findings, ["Governance review required"], injection_hits)

    return PolicyDecision("ALLOW", "PASS", findings, reasons, injection_hits)


def audit_integration_config(integration: dict[str, Any]) -> list[FindingSpec]:
    """Deterministic security audit of an integration's configuration."""
    findings: list[FindingSpec] = []
    config = integration.get("config") or {}
    mode = integration.get("mode", "mock")
    kind = integration.get("kind", "")
    if mode == "live":
        if not integration.get("has_credentials"):
            findings.append(make_finding(
                "insecure_integration_configuration", f"Live {kind} integration has no encrypted credentials",
                "Live mode requires credentials stored encrypted with the application Fernet key.",
                {"integration": integration.get("name"), "kind": kind, "mode": mode},
            ))
        url = str(config.get("base_url") or config.get("url") or "")
        if url.startswith("http://"):
            findings.append(make_finding(
                "insecure_integration_configuration", "Unencrypted HTTP endpoint configured",
                "Live integration endpoints must use HTTPS to protect tokens and enterprise data in transit.",
                {"integration": integration.get("name"), "scheme": "http"},
            ))
        if config.get("allow_all_hosts") is True:
            findings.append(make_finding(
                "insecure_integration_configuration", "Unrestricted outbound host policy",
                "Outbound connections must be limited to an explicit allowlist to prevent SSRF.",
                {"integration": integration.get("name")},
            ))
    if config.get("read_only") is False and kind == "sql":
        findings.append(make_finding(
            "insecure_integration_configuration", "SQL integration is not read-only",
            "Discovery and testing must use read-only database credentials.",
            {"integration": integration.get("name")},
        ))
    return findings


def role_baseline(role: str) -> set[str]:
    return permissions_for_role(role)
