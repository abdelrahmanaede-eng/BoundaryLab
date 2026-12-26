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

### API Accuracy Policy

Informatica's REST API surface varies by product, POD/region, and tenant entitlements. BoundaryLab **does not hardcode or invent Informatica endpoints**. In live mode the operator supplies their tenant's official OpenAPI specification (exported from the InformaticaAdministrator/API docs available to their tenant) and maps discovery operations from that specification. Only `GET` operations present in the supplied spec are called; all other operations are ignored.

### Configuration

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

Synchronize with `POST /api/identity/sync?integration_id=...`, then map groups to roles via `POST /api/identity/role-mappings`. Demo LDAP server: `docker compose -f demo/ldap/docker-compose.ldap.yml up -d`.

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
