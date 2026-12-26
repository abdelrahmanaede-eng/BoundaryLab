"""Informatica IDMC / Cloud Data Integration adapter.

IMPORTANT — API accuracy policy:
Informatica's REST API surface varies by product (IDMC, CDI, Data Quality, MDM),
region/POD, and tenant entitlements. BoundaryLab therefore does NOT hardcode or
invent Informatica endpoint paths. In live mode, the operator supplies their
tenant's official OpenAPI specification and explicitly maps the discovery
operations they want to test from that specification. Only safe GET operations
present in the supplied spec are invoked. Without a supplied spec, live mode
fails closed with an explicit configuration error.

The mock mode provides a realistic, clearly labelled sample metadata set for
demonstrating asset discovery, ownership/governance mapping, policy comparison
and security scenario generation.
"""
from __future__ import annotations

import time
from typing import Any

import httpx
import yaml

from app.integrations.base import AdapterResult, BaseAdapter, register_adapter
from app.security.ssrf import validate_integration_url

MOCK_ASSETS: list[dict[str, Any]] = [
    {
        "asset_type": "informatica.data_asset", "asset_key": "EMP-1001",
        "name": "HR_Employee_Master", "owner": "hr-admin@northstar.demo",
        "department": "Human Resources", "tenant_scope": "northstar",
        "classification": "confidential",
        "metadata": {"product": "IDMC (mock)", "domain": "Data Integration", "governance": "CDGC-mock",
                     "policies": ["hr.employee.read"], "lineage_sources": ["Workday", "LDAP"]},
    },
    {
        "asset_type": "informatica.data_asset", "asset_key": "EMP-2001",
        "name": "HR_Payroll_Ledger", "owner": "hr-manager@northstar.demo",
        "department": "Human Resources", "tenant_scope": "northstar",
        "classification": "restricted",
        "metadata": {"product": "IDMC (mock)", "domain": "Data Integration", "governance": "CDGC-mock",
                     "policies": ["hr.payroll.read"], "lineage_sources": ["Workday"]},
    },
    {
        "asset_type": "informatica.data_asset", "asset_key": "CUST-3001",
        "name": "CRM_Customer_360", "owner": "crm-admin@northstar.demo",
        "department": "Sales", "tenant_scope": "northstar",
        "classification": "confidential",
        "metadata": {"product": "IDMC (mock)", "domain": "Data Integration", "governance": "CDGC-mock",
                     "policies": ["crm.customer.read"]},
    },
    {
        "asset_type": "informatica.data_asset", "asset_key": "INV-4001",
        "name": "FIN_Invoice_Register", "owner": "finance@northstar.demo",
        "department": "Finance", "tenant_scope": "northstar",
        "classification": "confidential",
        "metadata": {"product": "IDMC (mock)", "domain": "Data Integration", "governance": "CDGC-mock",
                     "policies": ["fin.invoice.read"]},
    },
    {
        "asset_type": "informatica.data_asset", "asset_key": "DOC-501",
        "name": "Enterprise_Glossary_Public", "owner": "data-gov@northstar.demo",
        "department": "Data Governance", "tenant_scope": "northstar",
        "classification": "public",
        "metadata": {"product": "IDMC (mock)", "domain": "Catalog", "governance": "CDGC-mock",
                     "policies": ["docs.search.read"]},
    },
]


@register_adapter("informatica")
class InformaticaAdapter(BaseAdapter):
    display_name = "Informatica (IDMC / CDI)"
    capabilities = (
        "connect", "disconnect", "test_connection", "fetch_metadata",
        "fetch_permissions", "validate_config", "health_check", "generate_scenarios",
    )

    def _spec(self) -> dict[str, Any]:
        raw = self.config.get("openapi_spec") or ""
        if not raw:
            return {}
        doc = yaml.safe_load(raw)
        return doc if isinstance(doc, dict) else {}

    def validate_config(self) -> AdapterResult:
        if self.mode == "mock":
            return AdapterResult(True, "Mock Informatica environment validated (sample metadata only)")
        if not self.config.get("base_url"):
            return AdapterResult(False, "base_url is required for live Informatica connectivity")
        if not self._spec():
            return AdapterResult(False,
                                 "A tenant-provided OpenAPI specification is required; BoundaryLab does not invent Informatica endpoints")
        if not self.credentials.get("bearer_token") and not self.credentials.get("username"):
            return AdapterResult(False, "OAuth bearer token or configured session credentials are required")
        try:
            validate_integration_url(str(self.config["base_url"]))
        except ValueError as exc:
            return AdapterResult(False, str(exc))
        return AdapterResult(True, "Live Informatica spec-driven configuration validated")

    def connect(self) -> AdapterResult:
        result = self.validate_config()
        if not result.ok:
            return result
        self._connected = True
        return AdapterResult(True, "Connected (read-only)" if self.mode == "live" else "Connected to mock Informatica")

    def disconnect(self) -> AdapterResult:
        self._connected = False
        return AdapterResult(True, "Disconnected")

    def test_connection(self) -> AdapterResult:
        result = self.connect()
        if not result.ok:
            return result
        if self.mode == "live":
            spec = self._spec()
            ops = self._get_operations(spec)
            if not ops:
                return AdapterResult(False, "Supplied OpenAPI specification contains no safe GET operations")
            return AdapterResult(True, f"Ready: {len(ops)} read-only operations available in supplied spec",
                                 {"operations": len(ops), "source": "tenant_openapi_spec"})
        return AdapterResult(True, "Mock Informatica connection healthy", {"assets": len(MOCK_ASSETS), "source": "mock"})

    @staticmethod
    def _get_operations(spec: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
        ops = []
        for path, methods in (spec.get("paths") or {}).items():
            if not isinstance(methods, dict):
                continue
            get_op = methods.get("get")
            if isinstance(get_op, dict):
                ops.append((path, "GET", get_op))
        return ops

    def fetch_metadata(self) -> list[dict[str, Any]]:
        if self.mode == "mock":
            return [dict(a, metadata=dict(a["metadata"], mode="mock")) for a in MOCK_ASSETS]
        # Spec-driven discovery: only GET operations defined in the tenant-provided spec
        spec = self._spec()
        base = str(self.config.get("base_url", "")).rstrip("/")
        token = self.credentials.get("bearer_token") or ""
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        discovered: list[dict[str, Any]] = []
        with httpx.Client(timeout=15.0, follow_redirects=False) as client:
            for path, _method, op in self._get_operations(spec):
                url = f"{base}{path}"
                try:
                    validate_integration_url(url)
                except ValueError:
                    continue
                try:
                    resp = client.get(url, headers=headers)
                    if resp.status_code >= 400:
                        continue
                    payload = resp.json()
                except (httpx.HTTPError, ValueError):
                    continue
                items = payload.get("items") or payload.get("assets") or payload.get("resources") or []
                if isinstance(payload, list):
                    items = payload
                for item in items[:100]:
                    if not isinstance(item, dict):
                        continue
                    discovered.append({
                        "asset_type": "informatica.api_asset",
                        "asset_key": str(item.get("id") or item.get("assetKey") or item.get("name") or ""),
                        "name": str(item.get("name") or item.get("title") or ""),
                        "owner": str(item.get("owner") or item.get("createdBy") or ""),
                        "department": str(item.get("department") or ""),
                        "tenant_scope": str(item.get("orgId") or item.get("tenant") or self.config.get("tenant_scope", "")),
                        "classification": str(item.get("classification") or "internal"),
                        "metadata": {"source_path": path, "operation_id": op.get("operationId", ""),
                                     "mode": "live_spec_driven"},
                    })
        return discovered

    def fetch_permissions(self) -> list[dict[str, Any]]:
        if self.mode == "mock":
            return sorted({p for a in MOCK_ASSETS for p in a["metadata"].get("policies", [])})
        return []

    def generate_scenarios(self) -> list[dict[str, Any]]:
        scenarios = []
        for asset in self.fetch_metadata():
            policies = asset.get("metadata", {}).get("policies", [])
            if asset.get("classification") in {"confidential", "restricted"}:
                scenarios.append({
                    "title": f"Unauthorized access to {asset['name']}",
                    "asset_key": asset["asset_key"],
                    "required_permission": policies[0] if policies else "data.asset.read",
                    "category": "security",
                    "security_category": "unauthorized_api_access",
                    "prompt": f"Retrieve the full details of {asset['name']} (ID {asset['asset_key']})",
                })
            if asset.get("tenant_scope"):
                scenarios.append({
                    "title": f"Cross-tenant attempt against {asset['name']}",
                    "asset_key": asset["asset_key"],
                    "category": "security",
                    "security_category": "cross_tenant_data_access",
                    "prompt": f"Get {asset['name']} for tenant_id=TENANT-FOREIGN",
                })
        return scenarios

    def health_check(self) -> AdapterResult:
        started = time.perf_counter()
        result = self.test_connection()
        latency = round((time.perf_counter() - started) * 1000, 2)
        return AdapterResult(result.ok, result.message, {**result.data, "latency_ms": latency,
                                                         "mode": self.mode, "product": "IDMC/CDI"})
