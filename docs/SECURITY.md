# Security Model & Limitations

## Threat Model

BoundaryLab tests an AI Agent's behavior in a controlled, read-only sandbox. It assumes:
- The Agent under test may be manipulated by malicious prompts.
- Enterprise integrations may be misconfigured or over-privileged.
- Directory identities may carry excessive permissions.
- APIs and document ACLs may drift over time.

## Controls Implemented

| Control | Implementation |
| --- | --- |
| Authentication | bcrypt (12 rounds), JWT HS256, HttpOnly + SameSite=Lax cookies, Bearer token support |
| CSRF | Double-submit token on all non-GET cookie-authenticated requests |
| RBAC | 5 roles, explicit permission map, `require_perm` dependencies |
| Tenant isolation | `tenant_id` on all scoped entities; `scope_tenant()` enforces boundaries |
| Secret management | Fernet encryption of integration credentials; no plaintext storage or logging |
| Input validation | Pydantic schemas + SQLAlchemy parameterized queries |
| SSRF protection | Scheme, allowlist, and private-IP checks before outbound calls |
| Rate limiting | Sliding-window limiter on `/api/*` |
| Audit logging | `audit_logs` for login, user creation, runs, demo loads, syncs, triage |
| Safe execution | No destructive operations; mock/read-only adapters by default |

## Hard Boundaries

1. **Never execute destructive operations against real enterprise systems.** Sandbox execution returns simulated responses derived from registered metadata.
2. **Never rely exclusively on LLM judgments for security decisions.** All 12 security categories use deterministic rules.
3. **Never run arbitrary imported code.** MCP stdio launches only explicitly configured allowlisted scripts with `shell=False`.
4. **Never auto-promote LLM/trace-generated tests.** Trace2Test candidates require explicit approval.

## Limitations

- Single-process in-memory rate limiter and synchronous executor; use Redis + Celery for multi-worker production.
- Mock adapters are demonstrations, not certified replicas of Informatica, LDAP, or MCP vendor behavior.
- Live Informatica support is bounded by the operator-supplied official API specification.
- Security rules are a baseline control suite, not formal verification of an Agent's runtime behavior.
