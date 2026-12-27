# Changelog

All notable changes to BoundaryLab are documented here. Versioning follows [Semantic Versioning](https://semver.org/).

## [0.1.0-beta] - 2026-12-27

First public beta release.

### Features
- Agent Testing Studio with agent registration, MCP/OpenAPI tool import, suites, cases, execution traces, evaluation metrics, and report export.
- Deterministic Security Engine covering 12 categories with OWASP LLM references and evidence-backed findings.
- Identity & Access Management: LDAP/AD sync, group-to-role mapping, permission simulation, multi-tenant verification.
- Enterprise Integration Hub with `BaseAdapter` interface: Informatica IDMC/CDI (official Login v3 + objects discovery, spec-driven, and mock), LDAP/AD, MCP (stdio + Streamable HTTP), REST/OpenAPI, SQL (PostgreSQL/MySQL), Custom SDK.
- API Drift Radar, Trace2Test with human validation gate, RAG Access Auditor with local deterministic vector store.
- 12-section Next.js dashboard with dark/light themes and a one-click offline Demo Environment.
- Authentication, RBAC, tenant isolation, CSRF, encrypted credentials, rate limiting, audit logging, and SSRF protection.
- Docker Compose, Alembic migrations, GitHub Actions CI, Playwright E2E journey, and documentation with real screenshots.

### Security
- HS256-only JWT authentication using maintained PyJWT (`iss`, `aud`, `exp`, `iat`, required claims, signature verification).
- Production mode rejects all default secrets (`SECRET_KEY`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD`, `LDAP_ADMIN_PASSWORD`), forbids `DEMO_AUTO_LOAD`, disables `/api/demo/load`, and blocks demo account logins.
- CSRF enforced on demo reload, tenant ownership enforced on all integration endpoints, MCP tool catalog + identity authorization enforced before execution, live integrations fail closed.
- Removed vulnerable `python-jose`; upgraded Next.js 16.5.3, Vitest 5.1.2, Vite 8.4.6, jsdom 31.3.0. `pip-audit` and `npm audit` report 0 vulnerabilities.

### Accuracy & Reliability
- Separated dashboard metrics into execution success, expectation match, and security compliance; added Critical findings banner and severity breakdown.
- Implemented official documented IDMC Login v3 + `/public/core/v3/objects`, `/references`, `/roles`, `/userGroups`; no undocumented endpoints.
- Fixed live OpenLDAP attribute discovery, PostgreSQL tenant FK handling on sync and demo reload, Celery Redis result backend, worker healthcheck, and demo LDAP image bootstrap.

### Verification
- 61 backend tests, 9 frontend tests, Playwright E2E journey, 59 live API checks, Docker Compose clean build/restart, 10 concurrent runs. See `FINAL_RELEASE_AUDIT.md`.

### Demo Data Note
- Demo Critical findings are intentional simulated attacks blocked by BoundaryLab's policy engine (test fixtures, not product vulnerabilities); explicitly labelled in the UI and reports.
- Demo fixture token uses the obvious placeholder `BOUNDARYLAB_DEMO_TOKEN_NOT_REAL`; Git history scrubbed before publication.
