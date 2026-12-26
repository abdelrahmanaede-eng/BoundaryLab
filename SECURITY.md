# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 1.0.x | Yes |

## Reporting a Vulnerability

Please report security vulnerabilities privately to the project maintainers rather than opening a public issue. Include:
- Affected version and component
- Reproduction steps (using mock/demo data only)
- Potential impact
- Suggested remediation, if any

Do not include real credentials, tokens, or customer data in reports.

## Security Design

- **Authentication**: bcrypt password hashing (12 rounds), JWT signed with `SECRET_KEY`, HttpOnly + SameSite=Lax session cookies, optional Bearer tokens.
- **CSRF**: double-submit token (`X-CSRF-Token`) enforced on all cookie-authenticated state-changing requests.
- **Authorization**: five platform roles (`platform_admin`, `admin`, `security_lead`, `engineer`, `viewer`) with explicit permissions; tenant-scoped queries on every resource.
- **Credential storage**: integration credentials encrypted with Fernet (`ENCRYPTION_KEY`); never logged or returned to clients.
- **Network safety**: live external integrations disabled by default; HTTPS, explicit host allowlist, and SSRF checks on outbound requests.
- **Input safety**: Pydantic validation, SQLAlchemy parameterized queries, read-only SQL discovery guard, no arbitrary imported code execution.
- **Auditability**: authentication, suite execution, demo loads, identity syncs, drift comparisons, and finding triage are recorded in `audit_logs`.
- **Safe by default**: sandbox execution never performs destructive operations against real systems.

## Known Limitations

- The in-memory rate limiter and deterministic test executor are designed for a single API worker; multi-worker production deployments should use Redis-backed rate limiting and the Celery worker.
- Security rules are deterministic and cover the 12 documented categories; they are a baseline, not a complete formal verification of an Agent.
- Informatica live connectivity depends on the operator supplying their tenant's official API specification; BoundaryLab intentionally does not guess endpoints.
