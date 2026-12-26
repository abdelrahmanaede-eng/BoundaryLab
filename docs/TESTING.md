# Testing Guide

## Backend (pytest)

```bash
cd backend
../.venv/Scripts/python.exe -m pytest -q
```

Coverage:
- `test_auth_rbac.py`: bcrypt hashing, Fernet encryption, login failure, CSRF enforcement, RBAC, logout.
- `test_tenant_isolation.py`: tenant-scoped queries, cross-tenant 403 enforcement, platform_admin scoping.
- `test_security_engine.py`: all 12 deterministic categories, multilingual provider intent, config audit, role matrix.
- `test_integrations.py`: adapter registry, Informatica mock + fail-closed live validation, LDAP mock, MCP mock + real stdio subprocess, OpenAPI parsing, SQL read-only guard, custom SDK.
- `test_execution.py`: demo initialization, real test run execution, finding generation, evidence/trace API, report exports, integration health and MCP tool call.
- `test_analysis.py`: drift comparison, Trace2Test import and approval promotion, RAG ACL/blocking/deleted-document checks.

Static quality: `ruff check app tests` and `mypy app --ignore-missing-imports`.

## Frontend (Vitest + Testing Library)

```bash
cd frontend
npm test
```

Covers UI primitives (badges, cards, tables, modal), login form validation and demo initialization, 12-item navigation rendering, theme toggle, and demo load status.

## End-to-End (Playwright)

```bash
# Start backend (:8000) and frontend (:3000) first
cd frontend
npm run test:e2e
```

The E2E journey verifies: open app → login → load demo → Agent Testing → run suite → execution completes → results appear → open security finding → view evidence → export report → check integration health → navigate all sections → logout.

## External Credential Limitations

Live Informatica, LDAP/AD, external MCP, REST, and SQL endpoints were **not** tested against real enterprise credentials (none available in this environment). Adapter interfaces, validation, fail-closed behavior, and realistic mock implementations are tested instead. To validate a live integration, supply your own credentials and an official API specification in a staging environment with `ALLOW_EXTERNAL_INTEGRATIONS=true` and an explicit host allowlist.

## Docker Compose Verification

Dockerfiles and `docker-compose.yml` are provided with health checks and automatic migrations. If the Docker daemon is unavailable in a development environment, the local SQLite + Next.js workflow above provides the same functional coverage.
