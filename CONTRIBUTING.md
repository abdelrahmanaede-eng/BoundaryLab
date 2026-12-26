# Contributing to BoundaryLab

Thank you for contributing to BoundaryLab. This project is built by engineers for engineers; clear, reproducible contributions are valued.

## Development Setup

1. Fork the repository and create a branch from `main`.
2. Install backend and frontend dependencies (`make install` or the commands in [README.md](README.md)).
3. Run `make test` and `make lint` before opening a pull request.

## Commit Convention

Use conventional prefixes: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`, `security:`.

## Adding an Integration Adapter

1. Subclass `BaseAdapter` in `backend/app/integrations/`.
2. Implement `connect`, `disconnect`, `test_connection`, `fetch_metadata`, `validate_config`, and `health_check`; override `fetch_users`, `fetch_permissions`, and `generate_scenarios` when applicable.
3. Decorate with `@register_adapter("kind")` and import the module in `backend/app/integrations/__init__.py`.
4. Default to `mode="mock"`; require explicit opt-in and encrypted credentials for live mode.
5. Add unit tests in `backend/tests/test_integrations.py` and document product-specific limitations.

## Security Rules

- Never execute destructive operations against real enterprise systems.
- Never hardcode secrets, tokens, or customer data.
- Never rely solely on LLM judgment for security decisions.
- Enforce tenant isolation on every new API endpoint.

## Pull Requests

- Keep changes focused and include tests.
- Update documentation when behavior changes.
- Do not submit screenshots containing real credentials or proprietary data.

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
