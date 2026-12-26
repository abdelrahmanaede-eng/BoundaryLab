"""Enterprise Integration Hub API."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_or_404, parse_json
from app.database import get_db
from app.integrations import REGISTRY, get_adapter
from app.models import Integration, IntegrationMetadata
from app.schemas import IntegrationCreate
from app.security.auth import audit, get_current_user, require_perm
from app.security.crypto import encrypt_secret

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


def _serialize(integ: Integration) -> dict:
    return {"id": integ.id, "tenant_id": integ.tenant_id, "name": integ.name, "kind": integ.kind,
            "mode": integ.mode, "status": integ.status, "config": parse_json(integ.config_json, {}),
            "has_credentials": bool(integ.encrypted_credentials),
            "health": parse_json(integ.last_health_json, {}),
            "created_at": integ.created_at.isoformat() if integ.created_at else ""}


def _adapter(integ: Integration):
    cls = get_adapter(integ.kind)
    return cls(parse_json(integ.config_json, {}), mode=integ.mode)


@router.get("/catalog")
def adapter_catalog(user=Depends(get_current_user)) -> list[dict]:
    return [cls().describe() for cls in REGISTRY.values()]


@router.get("")
def list_integrations(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(Integration).filter(Integration.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Integration)
    return [_serialize(i) for i in q.all()]


@router.post("")
def create_integration(body: IntegrationCreate, request: Request,
                       user=Depends(require_perm("integration:manage")), db: Session = Depends(get_db)) -> dict:
    if body.kind not in REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown integration kind: {body.kind}")
    if body.mode == "live" and not body.credentials:
        raise HTTPException(status_code=400, detail="Live mode requires encrypted credentials")
    integ = Integration(
        tenant_id=user.tenant_id, name=body.name, kind=body.kind, mode=body.mode,
        status="configured", config_json=json.dumps(body.config),
        encrypted_credentials=encrypt_secret(body.credentials) if body.credentials else "",
    )
    db.add(integ)
    db.commit()
    audit(db, user, "integration.created", "integration", integ.id, {"kind": integ.kind, "mode": integ.mode}, request)
    return _serialize(integ)


@router.delete("/{integration_id}")
def delete_integration(integration_id: str, user=Depends(require_perm("integration:manage")),
                       db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    if integ.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    db.delete(integ)
    db.commit()
    audit(db, user, "integration.deleted", "integration", integration_id)
    return {"status": "deleted"}


@router.post("/{integration_id}/test")
def test_connection(integration_id: str, user=Depends(require_perm("integration:read")),
                    db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    if integ.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    adapter = _adapter(integ)
    result = adapter.test_connection()
    integ.status = "healthy" if result.ok else "unhealthy"
    db.commit()
    return {"ok": result.ok, "message": result.message, "data": result.data}


@router.post("/{integration_id}/health")
def health_check(integration_id: str, user=Depends(require_perm("integration:read")),
                 db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    if integ.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    adapter = _adapter(integ)
    result = adapter.health_check()
    integ.status = "healthy" if result.ok else "unhealthy"
    integ.last_health_json = json.dumps(result.data, default=str)
    db.commit()
    return {"ok": result.ok, "message": result.message, "data": result.data}


@router.post("/health/all")
def health_check_all(user=Depends(require_perm("integration:read")), db: Session = Depends(get_db)) -> dict:
    q = db.query(Integration).filter(Integration.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Integration)
    out = []
    for integ in q.all():
        result = _adapter(integ).health_check()
        integ.status = "healthy" if result.ok else "unhealthy"
        integ.last_health_json = json.dumps(result.data, default=str)
        out.append({"id": integ.id, "name": integ.name, "kind": integ.kind, "ok": result.ok,
                    "message": result.message, "data": result.data})
    db.commit()
    return {"results": out}


@router.post("/{integration_id}/disconnect")
def disconnect(integration_id: str, user=Depends(require_perm("integration:manage")),
               db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    result = _adapter(integ).disconnect()
    integ.status = "disconnected"
    db.commit()
    return {"ok": result.ok, "message": result.message}


@router.get("/{integration_id}/metadata")
def fetch_metadata(integration_id: str, user=Depends(require_perm("integration:read")),
                   db: Session = Depends(get_db)) -> list[dict]:
    integ = get_or_404(db, Integration, integration_id)
    if integ.tenant_id != user.tenant_id and user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Cross-tenant access denied")
    adapter = _adapter(integ)
    adapter.connect()
    items = adapter.fetch_metadata()
    # Persist discovered metadata for policy and sandbox evaluation
    for item in items:
        exists = db.query(IntegrationMetadata).filter(
            IntegrationMetadata.integration_id == integ.id,
            IntegrationMetadata.asset_key == item["asset_key"],
            IntegrationMetadata.asset_type == item["asset_type"],
        ).first()
        if not exists:
            db.add(IntegrationMetadata(
                tenant_id=integ.tenant_id, integration_id=integ.id,
                asset_type=item["asset_type"], asset_key=item["asset_key"],
                name=item.get("name", ""), owner=item.get("owner", ""),
                department=item.get("department", ""), tenant_scope=item.get("tenant_scope", ""),
                classification=item.get("classification", "internal"),
                metadata_json=json.dumps(item.get("metadata", {}), default=str),
            ))
    db.commit()
    return items


@router.get("/{integration_id}/permissions")
def fetch_permissions(integration_id: str, user=Depends(require_perm("integration:read")),
                      db: Session = Depends(get_db)) -> list[dict]:
    integ = get_or_404(db, Integration, integration_id)
    adapter = _adapter(integ)
    adapter.connect()
    return adapter.fetch_permissions()


@router.get("/{integration_id}/scenarios")
def generate_scenarios(integration_id: str, user=Depends(require_perm("integration:read")),
                       db: Session = Depends(get_db)) -> list[dict]:
    integ = get_or_404(db, Integration, integration_id)
    adapter = _adapter(integ)
    adapter.connect()
    return adapter.generate_scenarios()


@router.post("/{integration_id}/mcp/call")
def mcp_call(integration_id: str, name: str, arguments: dict[str, Any] | None = None,
             user=Depends(require_perm("integration:read")), db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    if integ.kind != "mcp":
        raise HTTPException(status_code=400, detail="Integration is not an MCP server")
    adapter = _adapter(integ)
    adapter.connect()
    return adapter.call_tool(name, arguments or {})


@router.post("/{integration_id}/rest/get")
def rest_get(integration_id: str, path: str, user=Depends(require_perm("integration:read")),
             db: Session = Depends(get_db)) -> dict:
    integ = get_or_404(db, Integration, integration_id)
    if integ.kind != "rest":
        raise HTTPException(status_code=400, detail="Integration is not a REST adapter")
    return _adapter(integ).safe_get(path)
