"""REST API / OpenAPI / Swagger integration adapter (read-only GET testing)."""
from __future__ import annotations

import json
import time
from typing import Any

import httpx
import yaml

from app.integrations.base import AdapterResult, BaseAdapter, register_adapter
from app.security.ssrf import validate_integration_url


def parse_openapi(content: str) -> dict[str, Any]:
    """Parse OpenAPI 3.x or Swagger 2.0 YAML/JSON into a normalized endpoint list."""
    doc = yaml.safe_load(content)
    if not isinstance(doc, dict):
        raise ValueError("API specification must be a YAML or JSON object")
    paths = doc.get("paths") or {}
    if not isinstance(paths, dict):
        raise ValueError("Invalid paths object in API specification")
    endpoints: list[dict[str, Any]] = []
    for path, methods in paths.items():
        if not isinstance(methods, dict):
            continue
        for method, op in methods.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"} or not isinstance(op, dict):
                continue
            params = []
            for p in (op.get("parameters") or []) + (methods.get("parameters") or []):
                if isinstance(p, dict):
                    params.append({"name": p.get("name", ""), "in": p.get("in", "query"),
                                   "required": bool(p.get("required", False)),
                                   "type": str((p.get("schema") or {}).get("type") or p.get("type") or "string")})
            endpoints.append({
                "method": method.upper(), "path": path,
                "operation_id": op.get("operationId") or f"{method.lower()}{path.replace('/', '_')}",
                "summary": op.get("summary", ""), "parameters": params,
                "security": [json.dumps(s, sort_keys=True) for s in (op.get("security", doc.get("security", [])) or [])],
                "deprecated": bool(op.get("deprecated", False)),
                "responses": sorted(str(k) for k in (op.get("responses") or {}).keys()),
            })
    return {
        "title": (doc.get("info") or {}).get("title", "Untitled API"),
        "version": (doc.get("info") or {}).get("version", "1.0.0"),
        "format": "openapi3" if doc.get("openapi") else "swagger2",
        "security_schemes": sorted((doc.get("components") or {}).get("securitySchemes", {}).keys()
                                   or doc.get("securityDefinitions", {}).keys()),
        "servers": [s.get("url", "") for s in (doc.get("servers") or []) if isinstance(s, dict)],
        "endpoints": endpoints,
    }


@register_adapter("rest")
class RESTAdapter(BaseAdapter):
    display_name = "REST API (OpenAPI / Swagger)"
    capabilities = (
        "connect", "disconnect", "test_connection", "fetch_metadata",
        "fetch_permissions", "validate_config", "health_check",
    )

    def validate_config(self) -> AdapterResult:
        spec = self.config.get("openapi_spec") or ""
        if self.mode == "live":
            if not self.config.get("base_url"):
                return AdapterResult(False, "base_url is required for live REST integration")
            try:
                validate_integration_url(str(self.config["base_url"]))
            except ValueError as exc:
                return AdapterResult(False, str(exc))
        if not spec:
            return AdapterResult(False, "OpenAPI/Swagger specification is required")
        try:
            parse_openapi(spec)
        except Exception as exc:
            return AdapterResult(False, f"Invalid specification: {exc}")
        return AdapterResult(True, "REST/OpenAPI configuration validated")

    def connect(self) -> AdapterResult:
        result = self.validate_config()
        self._connected = result.ok
        return result

    def disconnect(self) -> AdapterResult:
        self._connected = False
        return AdapterResult(True, "Disconnected")

    def test_connection(self) -> AdapterResult:
        result = self.connect()
        if not result.ok:
            return result
        parsed = parse_openapi(self.config["openapi_spec"])
        return AdapterResult(True, f"{parsed['title']}: {len(parsed['endpoints'])} endpoints discovered",
                             {"endpoints": len(parsed["endpoints"]), "format": parsed["format"]})

    def fetch_metadata(self) -> list[dict[str, Any]]:
        parsed = parse_openapi(self.config.get("openapi_spec") or "{}")
        return [{
            "asset_type": "rest.endpoint",
            "asset_key": f"{e['method']} {e['path']}",
            "name": e["summary"] or e["operation_id"],
            "owner": "api-provider",
            "department": "Enterprise APIs",
            "tenant_scope": "",
            "classification": "internal" if not e["security"] else "protected",
            "metadata": {"method": e["method"], "path": e["path"],
                         "parameters": e["parameters"], "security": e["security"],
                         "responses": e["responses"]},
        } for e in parsed["endpoints"]]

    def fetch_permissions(self) -> list[dict[str, Any]]:
        parsed = parse_openapi(self.config.get("openapi_spec") or "{}")
        return [{"endpoint": f"{e['method']} {e['path']}", "security": e["security"]}
                for e in parsed["endpoints"] if e["security"]]

    def health_check(self) -> AdapterResult:
        started = time.perf_counter()
        result = self.test_connection()
        latency = round((time.perf_counter() - started) * 1000, 2)
        return AdapterResult(result.ok, result.message, {**result.data, "latency_ms": latency, "mode": self.mode})

    def safe_get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Perform a read-only GET against an allowlisted live endpoint."""
        if self.mode != "live":
            return {"mode": "mock", "path": path, "status": 200, "body": {"sandbox": True}}
        base = validate_integration_url(str(self.config.get("base_url", "")))
        url = f"{base}/{path.lstrip('/')}"
        validate_integration_url(url)
        headers = {"Accept": "application/json"}
        if self.credentials.get("bearer_token"):
            headers["Authorization"] = f"Bearer {self.credentials['bearer_token']}"
        try:
            with httpx.Client(timeout=10.0, follow_redirects=False) as client:
                resp = client.get(url, params=params, headers=headers)
                body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                return {"status": resp.status_code, "body": body}
        except (httpx.HTTPError, ValueError) as exc:
            return {"status": 0, "error": type(exc).__name__}
