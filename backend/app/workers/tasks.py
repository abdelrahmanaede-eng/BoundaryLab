"""Background job definitions.

The modular monolith executes test runs synchronously in the API process by default
for deterministic reproducibility. Celery is available for deployments that need
asynchronous execution queues.
"""
from __future__ import annotations

import os

try:
    from celery import Celery  # type: ignore

    redis_base = os.getenv("REDIS_URL", "redis://localhost:6379").rstrip("/")
    celery_app = Celery(
        "boundarylab",
        broker=os.getenv("CELERY_BROKER_URL", f"{redis_base}/0"),
        backend=os.getenv("CELERY_RESULT_BACKEND", f"{redis_base}/1"),
    )
    celery_app.conf.task_routes = {"app.workers.tasks.*": {"queue": "boundarylab"}}

    @celery_app.task(name="boundarylab.run_suite")
    def run_suite_task(tenant_id: str, agent_id: str, suite_id: str, triggered_by: str) -> dict:
        from app.core.engine import execute_suite
        from app.database import SessionLocal
        from app.models import Agent, TestCase, TestSuite

        db = SessionLocal()
        try:
            agent = db.get(Agent, agent_id)
            suite = db.get(TestSuite, suite_id)
            if not agent or not suite or agent.tenant_id != tenant_id or suite.tenant_id != tenant_id:
                return {"status": "error", "detail": "Resource not found"}
            cases = db.query(TestCase).filter(TestCase.suite_id == suite_id, TestCase.is_approved.is_(True)).all()
            run = execute_suite(db, agent, suite, cases, triggered_by=triggered_by)
            return {"status": "completed", "run_id": run.id}
        finally:
            db.close()

except ImportError:
    celery_app = None  # type: ignore[assignment]
