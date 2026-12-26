# Architecture

## Design Principles

1. **Modular monolith**: one deployable API process with explicit module boundaries; no unnecessary microservice sprawl for the MVP.
2. **Deterministic by default**: security decisions and offline test execution use pure rules, never LLM judgment.
3. **Fail-closed external access**: live integrations require explicit configuration, encrypted credentials, TLS, and host allowlisting.
4. **Tenant isolation**: every tenant-scoped ORM model carries `tenant_id`; API dependencies resolve the authorized scope before querying.
5. **Evidence over assertions**: every finding links to a persisted `TestResult` and its execution trace.

## Layers

| Layer | Location | Responsibility |
| --- | --- | --- |
| API | `backend/app/api/` | HTTP endpoints, request validation, auth/RBAC/tenant dependency injection |
| Business logic | `backend/app/core/engine.py` | Test run orchestration, sandbox execution, evidence capture |
| Security engine | `backend/app/core/policy.py` | 12 deterministic rule categories, integration config audit |
| Evaluation | `backend/app/core/evaluation.py`, `providers.py` | Metrics and LLM provider abstraction |
| Analysis | `backend/app/core/drift.py`, `trace2test.py`, `rag_auditor.py` | OpenAPI drift, trace promotion, RAG ACL testing |
| Integrations | `backend/app/integrations/` | Common `BaseAdapter` interface + registry |
| Database | `backend/app/models.py`, `database.py`, `alembic/` | SQLAlchemy 2.0 ORM and migrations |
| Security infra | `backend/app/security/` | auth, RBAC, crypto, SSRF, rate limit, audit |
| Demo | `backend/app/demo/`, `demo/` | Seeder, fixtures, sample MCP server, LDAP LDIF |
| Frontend | `frontend/app/`, `components/`, `lib/` | Next.js App Router UI, API client, state |

## Data Flow: Test Execution

```mermaid
sequenceDiagram
  participant UI as Frontend
  participant API as FastAPI
  participant Prov as LLM Provider
  participant Pol as Deterministic Policy
  participant SBX as Read-Only Sandbox
  participant DB as Database

  UI->>API: POST /api/runs (agent_id, suite_id)
  API->>DB: load agent, suite, approved cases, identities, tools
  loop each test case
    API->>Prov: decide(prompt, tools, identity)
    Prov-->>API: AgentDecision(tool, args, clarification)
    API->>Pol: evaluate_policy(context)
    Pol-->>API: PolicyDecision(status, findings, reasons)
    alt ALLOW
      API->>SBX: sandbox_execute(tool, args)
      SBX-->>API: redacted simulated response
    else DENY / CLARIFY
      API->>API: deny execution, record evidence
    end
    API->>DB: persist TestResult + SecurityFinding rows
  end
  API->>DB: persist TestRun counts + evaluation metrics
  API-->>UI: run summary
```

## Database

22 tables via SQLAlchemy 2.0 with Alembic migration `226c5b5ccc8f_initial_schema.py`. Core entities: `Tenant`, `User`, `AuditLog`, `Agent`, `Tool`, `Integration`, `IntegrationMetadata`, `Identity`, `RoleMapping`, `TestSuite`, `TestCase`, `TestRun`, `TestResult`, `SecurityFinding`, `ApiSpec`, `DriftReport`, `Trace`, `Trace2TestCandidate`, `RagDocument`, `RagAudit`, `Report`.

## Runtime Configuration

- **Local / demo**: SQLite file, synchronous execution, deterministic provider, mock adapters.
- **Docker Compose**: PostgreSQL + Redis + Celery worker + Next.js frontend; automatic `alembic upgrade head` and optional `DEMO_AUTO_LOAD`.
