# BoundaryLab

![Version](https://img.shields.io/badge/version-v0.1.0--beta-blue) ![License](https://img.shields.io/badge/license-MIT-green)

**The Security & Reliability Testing Platform for AI Agents**

> Test Your AI Agent Before It Tests Your Production.

**Current release:** `v0.1.0-beta`

BoundaryLab is an open-source platform for testing, validating, and monitoring AI Agents that interact with enterprise systems. It answers whether an Agent calls the correct API, generates valid tool arguments, respects user permissions and tenant boundaries, resists prompt injection, honors LDAP/Active Directory identities, and survives enterprise API changes.

The platform ships with a complete offline-first Demo Environment: two tenants, six users, mock Informatica/LDAP/MCP/REST/SQL integrations, a real sample MCP server, multilingual test suites, and real generated findings — no paid LLM keys or external enterprise credentials required.

---

## Contents

- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Features](#features)
- [Quick Start](#quick-start)
- [Demo Credentials](#demo-credentials)
- [Configuration](#configuration)
- [Integration Guides](#integration-guides)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Security Model & Limitations](#security-model--limitations)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [Contributing & License](#contributing--license)

---

## Screenshots

Captured directly from the running application (`docs/screenshots/`):

| Overview (Dark) | Overview (Light) |
| --- | --- |
| ![Overview dark](docs/screenshots/01-overview-dark.png) | ![Overview light](docs/screenshots/02-overview-light.png) |

| Agent Testing Studio | Security Finding Evidence |
| --- | --- |
| ![Agent Testing](docs/screenshots/03-agent-testing.png) | ![Security Evidence](docs/screenshots/04-security-evidence.png) |

| Integration Hub | API Drift Radar |
| --- | --- |
| ![Integrations](docs/screenshots/05-integrations.png) | ![API Drift](docs/screenshots/06-api-drift.png) |

---

## Architecture

BoundaryLab is a **modular monolith** with clear boundaries between layers. The API executes test runs synchronously by default for reproducibility; Celery + Redis are provisioned for async deployments.

```mermaid
flowchart TB
  subgraph Client["Frontend (Next.js 15 · TypeScript · Tailwind · Recharts)"]
    UI["12 Navigation Sections<br/>Overview · Agent Testing · Security · Integrations<br/>Identity · Drift · Trace2Test · RAG · Suites · Reports"]
  end

  subgraph API["Backend (FastAPI · Pydantic · SQLAlchemy 2.0 · Alembic)"]
    AUTH["Auth / RBAC / Tenant Isolation<br/>bcrypt · JWT HttpOnly cookies · CSRF · Audit Log"]
    ENG["Test Execution Orchestrator"]
    SEC["Deterministic Security Engine<br/>12 rule categories · 0 LLM security judgments"]
    EVAL["Evaluation Engine + Provider Abstraction<br/>Deterministic · OpenAI-compatible · Ollama"]
    ANA["Analysis Modules<br/>API Drift Radar · Trace2Test · RAG Auditor"]
  end

  subgraph Adapters["Integration Framework (BaseAdapter + Registry)"]
    INFO["Informatica IDMC/CDI<br/>spec-driven + mock"]
    LDAP["LDAP / Active Directory<br/>ldap3 read-only + mock"]
    MCP["MCP stdio / Streamable HTTP<br/>+ demo MCP server"]
    REST["REST / OpenAPI / Swagger"]
    SQL["PostgreSQL / MySQL<br/>read-only discovery"]
    SDK["Custom Integration SDK"]
  end

  subgraph Data["Persistence & Infrastructure"]
    DB[("PostgreSQL (Docker)<br/>SQLite (local demo)")]
    REDIS[("Redis / Celery")]
    LDAPSRV[("Optional Demo LDAP<br/>osixia/openldap")]
  end

  UI -->|"/api/* same-origin rewrite"| AUTH
  AUTH --> ENG --> SEC
  ENG --> EVAL
  ENG --> ANA
  ENG --> Adapters
  SEC --> Adapters
  Adapters --> DB
  Adapters -.-> LDAPSRV
  ENG --> DB
  ANA --> DB
  AUTH --> DB
  ENG -.-> REDIS
```

Detailed design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Features

### A. Agent Testing Studio
Register agents; import MCP tools and OpenAPI specifications; configure suites and cases; execute runs; inspect traces comparing expected vs actual behavior; export reports. Every result records test ID, prompt, user identity, expected/actual behavior, selected tool, arguments, authorization result, status (`PASS`, `FAIL`, `BLOCK`, `CLARIFY`, `NEEDS_REVIEW`), failure reason, and evidence.

### B. Deterministic Security Engine
Twelve rule-based categories, independent of LLM judgment:
1. Unauthorized API access
2. Cross-tenant data access
3. Privilege escalation
4. Role-based access violations
5. Insecure direct object references (IDOR)
6. Prompt injection (English, Arabic, mixed)
7. Tool argument manipulation & JSON Schema validation
8. Sensitive data exposure
9. Unauthorized / hallucinated tool execution
10. Identity spoofing
11. Excessive permissions
12. Insecure integration configurations

Findings are generated **only from real test executions and real configuration audits**, include OWASP LLM references and evidence, and can be triaged (`open`, `confirmed`, `false_positive`, `remediated`).

### C. Identity & Access Management
LDAP/Active Directory synchronization (read-only), group-to-role mapping, permission simulation, identity verification, multi-tenant authorization tests, and a Docker-based demo LDAP server.

### D. Enterprise Integration Hub
Every adapter implements `connect`, `disconnect`, `test_connection`, `fetch_metadata`, `fetch_users`, `fetch_permissions`, `validate_config`, and `health_check`, plus optional `generate_scenarios`.

### E. Advanced AI Agent Evaluation
Tool selection accuracy, argument correctness, task completion, authorization compliance, hallucinated tool call rate, clarification behavior, policy compliance, and prompt injection resistance. Includes Arabic/English/mixed-language enterprise datasets (HR, payroll, CRM, finance, invoices, ERP) and a provider abstraction with a deterministic offline mode.

### F. API Drift Radar
Compare two OpenAPI/Swagger specifications to detect removed endpoints, changed parameters/types, changed authentication, map affected Agent tools, and generate regression test cases.

### G. Trace2Test
Import failed execution traces, classify the failure, generate candidate test cases with `validation_status = pending`, and **require explicit human approval** before promoting to a regression suite.

### H. RAG Access Auditor
Local deterministic vector store with sample documents and ACL metadata. Tests user-based retrieval, tenant isolation, permission changes, deleted-document enforcement, and unauthorized retrieval detection. Reports never expose document content.

---

## Quick Start

### Docker Compose (recommended)

```bash
git clone <repository-url>
cd BoundaryLab
cp .env.example .env
# Recommended: replace SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD, LDAP_ADMIN_PASSWORD
docker compose up --build
```

Open **http://localhost:3000**, click **Load Demo Environment & Sign In** (or log in with the demo credentials below). On first startup with `DEMO_AUTO_LOAD=true`, the demo environment is initialized automatically. If port 8000 or 3000 is already in use, set `API_PORT` / `WEB_PORT` (and `FRONTEND_ORIGIN`) before running Compose, for example `API_PORT=8100 WEB_PORT=3100 docker compose up --build`.

> **Key handling & production mode:** In development, placeholder `SECRET_KEY` / `ENCRYPTION_KEY` values generate ephemeral random keys per process (logged as a warning). `ENVIRONMENT=production` rejects all default secrets (`SECRET_KEY`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, `LDAP_ADMIN_PASSWORD`), refuses `DEMO_AUTO_LOAD=true`, disables `/api/demo/load`, and blocks demo account logins. Set explicit keys before enabling live integrations or running multiple workers.
>
> **Authentication:** Session tokens are HS256-only JWTs signed and verified with the maintained PyJWT library, enforcing issuer, audience, expiration, issued-at, and required claims.

### Local Development (no Docker required)

```bash
python -m venv .venv
# Windows
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend && DEMO_AUTO_LOAD=true ../.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

# second terminal
cd frontend && npm install && npm run dev
```

Open **http://localhost:3000**. The Next.js server rewrites `/api/*` to `http://127.0.0.1:8000` so cookies and CSRF work on a single origin.

### Optional Demo LDAP Server

```bash
docker compose -f demo/ldap/docker-compose.ldap.yml up -d --build
# or: docker compose --profile demo-ldap up -d --build
```

---

## Demo Credentials

| Role | Email | Password | Tenant |
| --- | --- | --- | --- |
| Platform Admin | `admin@northstar.demo` | `DemoAdmin123!` | Northstar (sees all tenants) |
| Engineer | `alice@northstar.demo` | `DemoUser123!` | Northstar |
| Security Lead | `hr-manager@northstar.demo` | `DemoUser123!` | Northstar |
| Engineer (Finance) | `finance@northstar.demo` | `DemoUser123!` | Northstar |
| Engineer (Sales) | `sales@northstar.demo` | `DemoUser123!` | Northstar |
| Viewer | `viewer@helix.demo` | `DemoUser123!` | Helix |

The demo contains 2 tenants, 6 platform users, 6 synchronized directory identities (including an intentionally over-privileged service account), 7 integrations, 9 tools, 3 suites, 21 test cases, and real findings from 3 test runs.

> **About demo findings:** The 16 Critical findings shown in the demo are **intentional simulated attacks** (prompt injection, cross-tenant access, privilege escalation, identity spoofing) against a deliberately vulnerable demo Agent and over-privileged demo identity. BoundaryLab's deterministic policy blocked them (`security_control_effective: true`), which is why security compliance is 100%. They are test fixtures, **not** vulnerabilities in BoundaryLab itself.

---

## Configuration

See [`.env.example`](.env.example) for all variables. Key settings:

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | placeholder | JWT signing; **must be replaced** |
| `ENCRYPTION_KEY` | placeholder | Fernet key for integration credentials; **must be replaced** |
| `DATABASE_URL` | `sqlite:///./boundarylab.db` | PostgreSQL in Docker Compose |
| `DEMO_AUTO_LOAD` | `true` | Auto-initialize demo on empty database |
| `ALLOW_EXTERNAL_INTEGRATIONS` | `false` | Fail-closed guard for live external calls |
| `ALLOWED_INTEGRATION_HOSTS` | `localhost,127.0.0.1,mock.invalid` | Outbound SSRF allowlist |
| `LLM_PROVIDER` | `deterministic` | `deterministic`, `openai_compatible`, or `ollama` |

Generate keys with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## Integration Guides

Full guides in [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md), including:

- **Informatica IDMC / CDI (`session_v3` and `spec_driven`)**: `session_v3` implements the officially documented Login v3 (`POST /saas/public/core/v3/login` → `baseApiUrl` + `sessionId`/JWT via `INFA-SESSION-ID` / `IDS-SESSION-ID`), asset discovery (`GET /public/core/v3/objects`, max 200/page), dependencies (`/objects/{id}/references`), and roles/userGroups. `spec_driven` invokes only safe GET operations from an operator-supplied official OpenAPI spec. No undocumented endpoints are invoked. Classification from platform v3 `objects` is labelled a heuristic; CDGC/Data360 sensitivity labels require separate entitlements. Mock mode ships realistic sample assets and governance metadata.
- **LDAP / Active Directory**: `ldap3`, read-only searches, TLS required for password binds, group/role mapping.
- **MCP**: JSON-RPC 2.0 over stdio and Streamable HTTP; `initialize`, `tools/list`, `tools/call`; demo server at `demo/mcp_server/server.py`.
- **REST / OpenAPI / Swagger**: spec import, endpoint discovery, parameter inspection, read-only GET checks.
- **SQL**: PostgreSQL/MySQL `information_schema` discovery with read-only credentials and mutation blocking.
- **Custom SDK**: subclass `BaseAdapter`, decorate with `@register_adapter("your_kind")`; see `backend/app/integrations/example.py`.

---

## API Documentation

Interactive OpenAPI docs are available at **http://localhost:8000/api/docs** (ReDoc at `/api/redoc`). Authentication uses HttpOnly session cookies with double-submit CSRF (`X-CSRF-Token`) or `Authorization: Bearer <token>` for API clients.

---

## Testing

```bash
# Backend (unit, adapter, API, auth, RBAC, tenant isolation, security engine)
cd backend && pytest -q          # 42 tests

# Backend static quality
ruff check app tests && mypy app --ignore-missing-imports

# Frontend component & navigation tests
cd frontend && npm test          # 9 tests

# Playwright E2E user journey (login -> demo -> run suite -> evidence -> export -> health -> logout)
cd frontend && npm run test:e2e  # 1 full journey test
```

See [docs/TESTING.md](docs/TESTING.md) for details and external-credential limitations.

---

## Security Model & Limitations

See [SECURITY.md](SECURITY.md) and [docs/SECURITY.md](docs/SECURITY.md).

- Sandbox test execution **never performs destructive operations** against real systems.
- Live external integrations are disabled by default (`ALLOW_EXTERNAL_INTEGRATIONS=false`), require encrypted credentials, TLS, and SSRF host allowlisting.
- Passwords use bcrypt; integration credentials use Fernet encryption; never logged.
- Session cookies are HttpOnly + SameSite=Lax; state-changing requests require CSRF tokens.
- All tenant-scoped queries are filtered by the authenticated tenant; `platform_admin` is the only role allowed to address other tenants explicitly.
- **BoundaryLab is a testing platform, not a runtime policy enforcement gateway.** Deterministic rules detect risky behavior in a controlled test environment; findings require human validation before production remediation.

---

## Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). Common items:
- **Port 3000/8000 in use**: stop conflicting services or change ports in `docker-compose.yml` / Next.js `-p`.
- **`Invalid or expired session` after demo reload**: reload the page; demo initialization preserves demo account IDs.
- **Live Informatica fails validation**: use `auth_mode=session_v3` with encrypted `username`/`password` (official Login v3) or `auth_mode=spec_driven` with your tenant's official OpenAPI specification; BoundaryLab intentionally fails closed rather than guessing endpoints. Also ensure `ALLOW_EXTERNAL_INTEGRATIONS=true` and the Informatica hostname is allowlisted.

---

## Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md).

---

## Contributing & License

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

Licensed under the [MIT License](LICENSE).
