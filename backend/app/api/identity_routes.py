"""Identity & Access Management API: LDAP sync, role mapping, simulation."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_or_404, parse_json
from app.database import get_db
from app.integrations.ldap import LDAPAdapter
from app.models import Identity, Integration, RoleMapping
from app.security.auth import audit, get_current_user, require_perm
from app.security.rbac import ROLE_PERMISSIONS

router = APIRouter(prefix="/api/identity", tags=["identity"])


def _serialize_ident(i: Identity) -> dict:
    return {"id": i.id, "tenant_id": i.tenant_id, "source": i.source, "external_dn": i.external_dn,
            "username": i.username, "email": i.email, "display_name": i.display_name,
            "department": i.department, "groups": parse_json(i.groups_json, []),
            "roles": parse_json(i.roles_json, []), "permissions": parse_json(i.permissions_json, []),
            "is_active": i.is_active}


@router.get("/identities")
def list_identities(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(Identity).filter(Identity.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(Identity)
    return [_serialize_ident(i) for i in q.all()]


@router.get("/role-mappings")
def list_role_mappings(user=Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(RoleMapping).filter(RoleMapping.tenant_id == user.tenant_id) if user.role != "platform_admin" else db.query(RoleMapping)
    return [{"id": m.id, "tenant_id": m.tenant_id, "ldap_group": m.ldap_group, "role": m.role,
             "permissions": parse_json(m.permissions_json, [])} for m in q.all()]


@router.post("/role-mappings")
def create_role_mapping(ldap_group: str, role: str, permissions: list[str] | None = None,
                        user=Depends(require_perm("user:manage")), db: Session = Depends(get_db)) -> dict:
    if role not in ROLE_PERMISSIONS:
        raise HTTPException(status_code=400, detail="Invalid role")
    mapping = RoleMapping(tenant_id=user.tenant_id, ldap_group=ldap_group, role=role,
                          permissions_json=json.dumps(permissions or sorted(ROLE_PERMISSIONS[role])))
    db.add(mapping)
    db.commit()
    return {"id": mapping.id, "ldap_group": ldap_group, "role": role}


@router.post("/sync")
def sync_from_ldap(request: Request, integration_id: str | None = None,
                   user=Depends(require_perm("user:manage")), db: Session = Depends(get_db)) -> dict:
    integ = None
    if integration_id:
        integ = get_or_404(db, Integration, integration_id)
        if integ.kind != "ldap":
            raise HTTPException(status_code=400, detail="Selected integration is not LDAP")
    else:
        integ = db.query(Integration).filter(Integration.kind == "ldap",
                                             Integration.tenant_id == user.tenant_id).first()
    if not integ:
        raise HTTPException(status_code=404, detail="No LDAP integration configured")
    adapter = LDAPAdapter(parse_json(integ.config_json, {}), mode=integ.mode)
    adapter.connect()
    directory_users = adapter.fetch_users()
    # Derive role mappings
    mappings = {m.ldap_group: m for m in db.query(RoleMapping).filter(RoleMapping.tenant_id == integ.tenant_id).all()}
    created = updated = 0
    for du in directory_users:
        tenant_scope = "helix" if "helix" in du.get("dn", "").lower() else "northstar"
        roles = list(du.get("roles") or [])
        for group in du.get("groups", []):
            if group in mappings and mappings[group].role not in roles:
                roles.append(mappings[group].role)
        existing = db.query(Identity).filter(Identity.tenant_id == tenant_scope, Identity.email == du["email"]).first()
        if existing:
            existing.groups_json = json.dumps(du.get("groups", []))
            existing.roles_json = json.dumps(roles)
            existing.permissions_json = json.dumps(du.get("permissions", []))
            existing.department = du.get("department", "")
            existing.external_dn = du.get("dn", "")
            updated += 1
        else:
            db.add(Identity(
                tenant_id=tenant_scope, source=integ.mode + "_ldap", external_dn=du.get("dn", ""),
                username=du["username"], email=du["email"], display_name=du.get("display_name", ""),
                department=du.get("department", ""), groups_json=json.dumps(du.get("groups", [])),
                roles_json=json.dumps(roles), permissions_json=json.dumps(du.get("permissions", [])),
            ))
            created += 1
    db.commit()
    audit(db, user, "identity.synced", "identity", detail={"created": created, "updated": updated}, request=request)
    return {"synced": len(directory_users), "created": created, "updated": updated, "source": integ.mode}


@router.post("/simulate")
def simulate_identity(email: str, user=Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    q = db.query(Identity)
    if user.role != "platform_admin":
        q = q.filter(Identity.tenant_id == user.tenant_id)
    ident = q.filter(Identity.email == email).first()
    if not ident:
        raise HTTPException(status_code=404, detail="Identity not found in directory")
    return {"identity": _serialize_ident(ident),
            "effective_role_permissions": sorted(set().union(*(ROLE_PERMISSIONS.get(r, set()) for r in parse_json(ident.roles_json, []))) or set())}


@router.post("/verify")
def verify_identity(email: str, expected_group: str | None = None,
                    user=Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    ident = db.query(Identity).filter(Identity.email == email).first()
    if not ident:
        return {"verified": False, "reason": "Identity not found in synchronized directory"}
    groups = parse_json(ident.groups_json, [])
    if expected_group and expected_group not in groups:
        return {"verified": False, "reason": f"Missing required group '{expected_group}'", "identity": _serialize_ident(ident)}
    return {"verified": True, "identity": _serialize_ident(ident)}
