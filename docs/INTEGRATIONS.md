# Integration Guides

All adapters implement `BaseAdapter` (`backend/app/integrations/base.py`):

```python
connect() -> AdapterResult
disconnect() -> AdapterResult
test_connection() -> AdapterResult
fetch_metadata() -> list[dict]
fetch_users() -> list[dict]          # optional
fetch_permissions() -> list[dict]    # optional
validate_config() -> AdapterResult
health_check() -> AdapterResult
generate_scenarios() -> list[dict]   # optional
```

Every adapter defaults to `mode="mock"`. Live mode requires explicit configuration and encrypted credentials.

---

## 1. Informatica (IDMC / CDI)

### Official Documentation Verified

- REST API versions & login: `https://onlinehelp.informatica.com/iics/dev/cdi/en/tt-cloud-rest-api/REST_API_versions.html`
- Session IDs & headers: `https://onlinehelp.informatica.com/IICS/dev/admin/en/tt-cloud-rest-api/Session_IDs.html`
- Login v3: `https://developer.informatica.com/tpn/v2.0/reference/login`
- Objects (asset discovery): `https://onlinehelp.informatica.com/IICS/dev/cdi/en/tt-cloud-rest-api/Objects.html`
- Asset dependencies: `https://docs.informatica.com/cloud-common-services/administrator/current-version/rest-api-reference/platform_rest_api_version_3_resources/objects/finding_asset_dependencies.html`

### Real vs Mock Capabilities

| Capability | `session_v3` (real IDMC) | `spec_driven` (real IDMC) | `mock` (demo) |
| --- | --- | --- | --- |
| Authentication | Official Login v3 (`username`/`password` → `sessionId`/JWT; `INFA-SESSION-ID` or `IDS-SESSION-ID` header) | Bearer token / session credentials from config | None |
| Asset discovery | `GET /public/core/v3/objects?limit<=200&skip=N` | Only GET paths in supplied official OpenAPI spec | Sample IDMC-like assets |
| Dependencies | `GET /public/core/v3/objects/{id}/references?refType=Uses` | Not implemented | Mock lineage list |
| Roles / groups | `GET /public/core/v3/roles`, `/userGroups` | Not implemented | Mock policies |
| Sensitivity classification | **Heuristic** on path/description/type (platform v3 `objects` has no CDGC labels) | Taken from supplied API responses | Sample labels |
| Security scenarios | Generated from discovered assets | Generated from discovered assets | Generated from sample assets |

No undocumented endpoints are invoked. CDGC/Data360 Search API (`/data360/search/v1/assets`) requires separate entitlements and is not claimed.

### Configuration (`session_v3`)

```json
{
  "name": "Production IDMC",
  "kind": "informatica",
  "mode": "live",
  "config": {
    "auth_mode": "session_v3",
    "login_url": "https://dm-us.informaticacloud.com/saas/public/core/v3/login",
    "tenant_scope": "<orgId>"
  },
  "credentials": {
    "username": "<IDMC username>",
    "password": "<encrypted at rest>"
  }
}
```

### Configuration (`spec_driven`)

```json
{
  "name": "Production IDMC",
  "kind": "informatica",
  "mode": "live",
  "config": {
    "base_url": "https://<your-pod>.informaticacloud.com",
    "tenant_scope": "your-org",
    "openapi_spec": "<YAML or JSON of your tenant's official OpenAPI spec>"
  },
  "credentials": {
    "bearer_token": "<OAuth2 access token from your identity provider>"
  }
}
```

`base_url` is validated against the SSRF allowlist and requires HTTPS in live mode. Credentials are encrypted with Fernet before storage.

### Capabilities & Limitations

- Supported: asset discovery from spec-provided GET endpoints, ownership/governance field mapping (`owner`, `department`, `classification`, `orgId`), policy-to-role comparison, deterministic security scenario generation.
- Not supported without a supplied spec: automatic endpoint discovery, CDGC lineage graph traversal, Informatica job execution, or any write operations.
- Mock mode: realistic sample IDMC-like assets (`HR_Employee_Master`, `HR_Payroll_Ledger`, etc.) with governance metadata, clearly labelled `mode: "mock"`.

---

## 2. LDAP / Active Directory

Uses `ldap3` with **read-only search operations** by default. When binding with a password, `use_ssl: true` or `start_tls: true` is required. Never store LDAP passwords in plaintext.

```json
{
  "name": "Corporate AD",
  "kind": "ldap",
  "mode": "live",
  "config": {
    "server": "ldaps://ad.example.com",
    "use_ssl": true,
    "port": 636,
    "base_dn": "dc=example,dc=com",
    "user_filter": "(objectClass=person)",
    "read_only": true
  },
  "credentials": {
    "bind_dn": "cn=readonly-svc,ou=Service,dc=example,dc=com",
    "password": "<encrypted at rest>"
  }
}
```

Synchronize with `POST /api/identity/sync?integration_id=...`, then map groups to roles via `POST /api/identity/role-mappings`.

Demo LDAP server: `docker compose -f demo/ldap/docker-compose.ldap.yml up -d --build` (builds a local image with `bootstrap.ldif` baked in to avoid osixia bind-mount permission issues). For that isolated localhost plaintext server only, set `"require_tls": false` in the integration config; **production binds with a password always require TLS**. Live discovery was verified against this Docker OpenLDAP server (3 users, group attributes, metadata and permissions).

---

## 3. MCP (Model Context Protocol)

Implements MCP JSON-RPC 2.0 for `initialize`, `notifications/initialized`, `tools/list`, and `tools/call`.

- **stdio live mode**: provide the absolute path to an allowlisted Python MCP server script in `config.command_args`; spawned with `shell=False` and a timeout.
- **Streamable HTTP live mode**: provide `config.url` (HTTPS, allowlisted) and optional `credentials.bearer_token`; supports `Mcp-Session-Id` and SSE `data:` lines.
- **Demo mode**: invokes `demo/mcp_server/server.py` in-process with 9 read-only enterprise tools.

Import discovered tools into the Agent tool catalog with `POST /api/tools/import-mcp?integration_id=...`.

---

## 4. REST / OpenAPI / Swagger

`parse_openapi()` supports OpenAPI 3.x and Swagger 2.0 in YAML or JSON. It extracts paths, methods, operation IDs, parameters (name, location, required, type), security requirements, and responses.

Import tools with `POST /api/tools/import-openapi?integration_id=...`. In live mode, `safe_get()` performs only allowlisted `GET` requests with optional bearer token.

---

## 5. SQL (PostgreSQL / MySQL)

Read-only schema discovery via `information_schema`. `validate_config()` rejects `read_only: false`, and `assert_read_only_sql()` blocks mutating SQL keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `GRANT`, `REVOKE`, `EXECUTE`). Use a dedicated read-only database role.

---

## 6. Custom Integration SDK

```python
from app.integrations.base import AdapterResult, BaseAdapter, register_adapter

@register_adapter("my_erp")
class MyErpAdapter(BaseAdapter):
    display_name = "My ERP"

    def validate_config(self) -> AdapterResult:
        return AdapterResult(True, "valid") if self.config.get("base_url") else AdapterResult(False, "base_url required")

    def connect(self) -> AdapterResult:
        return self.validate_config()

    def disconnect(self) -> AdapterResult:
        return AdapterResult(True)

    def test_connection(self) -> AdapterResult:
        return self.connect()

    def fetch_metadata(self) -> list[dict]:
        return [{"asset_type": "erp.record", "asset_key": "ERP-1", "name": "Sample",
                 "owner": "", "department": "", "tenant_scope": "", "classification": "internal",
                 "metadata": {}}]

    def health_check(self) -> AdapterResult:
        return AdapterResult(True, "healthy")
```

Import the module in `backend/app/integrations/__init__.py` so it self-registers. See `backend/app/integrations/example.py` for a complete example.
