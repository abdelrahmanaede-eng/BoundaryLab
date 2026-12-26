"""Shared API dependency helpers."""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import User
from app.security.rbac import scope_tenant


def as_dict(model: Any, fields: list[str] | None = None) -> dict[str, Any]:
    data = {c.name: getattr(model, c.name) for c in model.__table__.columns}
    if fields:
        return {k: v for k, v in data.items() if k in fields}
    return data


def parse_json(text: str | None, default: Any = None) -> Any:
    if not text:
        return default
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return default


def tenant_scope(user: User, requested: str | None = None) -> str:
    return scope_tenant(user.tenant_id, user.role, requested)


def get_tenant_or_404(db: Session, tenant_id: str):
    from app.models import Tenant
    tenant = db.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant


def get_or_404(db: Session, model: Any, item_id: str, tenant_id: str | None = None):
    row = db.get(model, item_id)
    if not row or (tenant_id and getattr(row, "tenant_id", None) != tenant_id):
        raise HTTPException(status_code=404, detail="Resource not found")
    return row
