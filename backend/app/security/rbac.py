"""Role-based access control and tenant isolation helpers."""
from __future__ import annotations

from fastapi import HTTPException, status

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "platform_admin": {
        "tenant:read_all", "user:manage", "integration:manage", "integration:read",
        "agent:manage", "agent:read", "test:run", "test:read",
        "security:manage", "report:export", "demo:load", "settings:manage",
    },
    "admin": {
        "user:manage", "integration:manage", "integration:read", "agent:manage",
        "agent:read", "test:run", "test:read", "security:manage", "report:export",
        "settings:manage",
    },
    "security_lead": {
        "integration:read", "agent:read", "test:run", "test:read",
        "security:manage", "report:export",
    },
    "engineer": {
        "integration:read", "agent:manage", "test:run", "test:read", "report:export",
    },
    "viewer": {"integration:read", "agent:read", "test:read"},
}


def permissions_for_role(role: str) -> set[str]:
    return set(ROLE_PERMISSIONS.get(role, set()))


def require_permission(role: str, permission: str) -> None:
    if permission not in permissions_for_role(role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission '{permission}' is required for this operation",
        )


def scope_tenant(user_tenant_id: str, role: str, requested_tenant_id: str | None) -> str:
    """Enforce tenant isolation; platform_admin may explicitly address another tenant."""
    if not requested_tenant_id or requested_tenant_id == user_tenant_id:
        return user_tenant_id
    if role == "platform_admin":
        return requested_tenant_id
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-tenant access is denied")
