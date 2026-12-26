# Troubleshooting

## Ports already in use
- API default: `8000`; frontend default: `3000`.
- Change the host port mappings in `docker-compose.yml`, or run local dev with `uvicorn --port 8001` and `next dev -p 3001` (update `FRONTEND_ORIGIN`).

## `CSRF token missing or invalid`
State-changing requests using cookie authentication require the `X-CSRF-Token` header to match the `bl_csrf` cookie. The frontend handles this automatically. For curl/API clients, either use `Authorization: Bearer <token>` or send both cookie and header.

## `Invalid or expired session`
Sessions expire after `ACCESS_TOKEN_EXPIRE_MINUTES`. Log in again. Demo reload preserves demo account IDs so active sessions remain valid.

## `External integration host is not allowlisted`
Live external integrations are fail-closed. Set `ALLOW_EXTERNAL_INTEGRATIONS=true` and add the exact hostname to `ALLOWED_INTEGRATION_HOSTS`, with HTTPS and encrypted credentials.

## Live Informatica validation fails: "OpenAPI specification is required"
This is intentional. BoundaryLab does not invent Informatica endpoints. Supply your tenant's official OpenAPI specification in `config.openapi_spec` and an OAuth bearer token in `credentials.bearer_token`.

## `unable to open database file` (SQLite on Windows)
Use a relative URL such as `sqlite:///./boundarylab.db` rather than a Unix-style absolute path. PostgreSQL is recommended for Docker deployments.

## Empty dashboard after fresh install
Click **Load Demo Environment** (login screen or sidebar) or set `DEMO_AUTO_LOAD=true` and restart with an empty database.

## Playwright cannot find Chrome
Install Chrome or replace `launchOptions: { channel: "chrome" }` in `frontend/playwright.config.ts` with `npx playwright install chromium` and remove the `channel` option.
