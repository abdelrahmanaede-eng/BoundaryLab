# Roadmap

## 1.0 (Released)
- Agent Testing Studio, deterministic 12-category security engine, evaluation metrics.
- Integrations: Informatica (spec-driven + mock), LDAP/AD, MCP (stdio + Streamable HTTP), REST/OpenAPI, SQL, Custom SDK.
- API Drift Radar, Trace2Test, RAG Access Auditor, 12-section dashboard, demo environment, CI, E2E tests.

## 1.1 (Planned)
- Redis-backed distributed rate limiting and Celery-backed async suite execution in the default API path.
- Scheduled regression runs and webhook notifications for drift/security regressions.
-Expanded multilingual enterprise datasets (Japanese, Spanish, French).
- Additional Informatica governance mappings once tenant-provided API specs validate specific operations.

## 2.0 (Exploratory)
- Runtime policy enforcement sidecar / proxy mode (separate from the testing platform).
- CI/CD GitHub App for automatic API drift detection on pull requests.
- Fine-grained approval workflows and signed evidence bundles for compliance audits.
