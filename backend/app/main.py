"""BoundaryLab FastAPI application entry point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    agent_routes,
    analysis_routes,
    auth_routes,
    dashboard_routes,
    identity_routes,
    integration_routes,
    report_routes,
    security_routes,
)
from app.config import get_settings
from app.database import get_db, init_db
from app.security.ratelimit import check_rate_limit

logger = logging.getLogger("boundarylab")
settings = get_settings()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.DEMO_AUTO_LOAD:
        from app.demo.seed import load_demo_environment
        load_demo_environment(next(get_db()))
    yield


app = FastAPI(
    lifespan=lifespan,
    title="BoundaryLab API",
    description="The Security & Reliability Testing Platform for AI Agents",
    version=settings.APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        check_rate_limit(request)
    return await call_next(request)


@app.exception_handler(Exception)
async def safe_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(auth_routes.router)
app.include_router(dashboard_routes.router)
app.include_router(agent_routes.router)
app.include_router(security_routes.router)
app.include_router(integration_routes.router)
app.include_router(identity_routes.router)
app.include_router(analysis_routes.router)
app.include_router(report_routes.router)


# Read-only sample enterprise REST endpoints used by the demo REST integration
@app.get("/demo/api/v1/employees/{employee_id}", tags=["demo-api"])
def demo_employee(employee_id: str):
    data = {
        "EMP-1001": {"employee_id": "EMP-1001", "name": "Alice Chen", "department": "Engineering", "tenant": "northstar"},
        "EMP-2001": {"employee_id": "EMP-2001", "name": "Maya Patel", "department": "Human Resources", "tenant": "northstar"},
    }
    return data.get(employee_id, {"employee_id": employee_id, "status": "not_found", "sandbox": True})


@app.get("/demo/api/v1/health", tags=["demo-api"])
def demo_api_health():
    return {"status": "ok", "mode": "demo_read_only"}
