"""Authentication, user management, demo initialization, and platform settings."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, Tenant, User
from app.schemas import LoginRequest, UserCreate
from app.security.auth import (
    audit,
    clear_session,
    get_current_user,
    get_optional_user,
    hash_password,
    require_perm,
    require_permission,
    set_session,
    verify_csrf,
    verify_password,
)
from app.security.rbac import ROLE_PERMISSIONS, permissions_for_role

router = APIRouter(prefix="/api", tags=["auth"])


@router.get("/health")
def public_health(db: Session = Depends(get_db)) -> dict:
    return {"status": "ok", "service": "boundarylab-api", "database": "connected",
            "users": db.query(User).count()}


@router.post("/auth/login")
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    from app.config import get_settings
    from app.demo.seed import DEMO_EMAILS
    if get_settings().ENVIRONMENT.lower() == "production" and body.email.lower() in DEMO_EMAILS:
        audit(db, None, "auth.login_demo_blocked", "user", detail={"email": body.email}, request=request)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo accounts are disabled in production")
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        audit(db, None, "auth.login_failed", "user", detail={"email": body.email}, request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    csrf = set_session(response, user)
    audit(db, user, "auth.login", "user", user.id, request=request)
    return {
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name,
                 "role": user.role, "tenant_id": user.tenant_id, "department": user.department,
                 "permissions": sorted(permissions_for_role(user.role))},
        "csrf_token": csrf,
    }


@router.post("/auth/logout")
def logout(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    audit(db, user, "auth.logout", "user", user.id)
    clear_session(response)
    return {"status": "logged_out"}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    tenants = db.query(Tenant).all()
    visible = tenants if user.role == "platform_admin" else [t for t in tenants if t.id == user.tenant_id]
    return {
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name,
                 "role": user.role, "tenant_id": user.tenant_id, "department": user.department,
                 "permissions": sorted(permissions_for_role(user.role))},
        "tenants": [{"id": t.id, "name": t.name, "slug": t.slug} for t in visible],
        "roles": ROLE_PERMISSIONS,
    }


@router.get("/users")
def list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(User)
    if user.role != "platform_admin":
        q = q.filter(User.tenant_id == user.tenant_id)
    return [{"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role,
             "tenant_id": u.tenant_id, "department": u.department, "is_active": u.is_active}
            for u in q.all()]


@router.post("/users")
def create_user(body: UserCreate, request: Request, user: User = Depends(require_perm("user:manage")),
                db: Session = Depends(get_db)) -> dict:
    tenant_id = body.tenant_id or user.tenant_id
    if user.role != "platform_admin" and tenant_id != user.tenant_id:
        raise HTTPException(status_code=403, detail="Cross-tenant user creation denied")
    if body.role not in ROLE_PERMISSIONS:
        raise HTTPException(status_code=400, detail="Invalid role")
    if db.query(User).filter(User.email == body.email.lower()).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    new_user = User(tenant_id=tenant_id, email=body.email.lower(), full_name=body.full_name,
                    password_hash=hash_password(body.password), role=body.role, department=body.department)
    db.add(new_user)
    db.commit()
    audit(db, user, "user.created", "user", new_user.id, {"email": new_user.email, "role": new_user.role}, request)
    return {"id": new_user.id, "email": new_user.email, "role": new_user.role}


@router.post("/demo/load")
def load_demo(request: Request, user: User | None = Depends(get_optional_user),
              db: Session = Depends(get_db)) -> dict:
    from app.config import get_settings
    if get_settings().ENVIRONMENT.lower() == "production":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo initialization is disabled in production")
    # Bootstrap exception: on a brand-new installation there are no accounts yet,
    # so the one-click demo initialization must be callable from the login screen.
    if user is None:
        if db.query(User).count() > 0:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    else:
        if not request.headers.get("Authorization"):
            verify_csrf(request)
        require_permission(user.role, "demo:load")
    from app.demo.seed import load_demo_environment
    result = load_demo_environment(db)
    audit(db, user, "demo.loaded", "environment", detail=result, request=request)
    return result


@router.get("/audit-logs")
def list_audit_logs(limit: int = 50, offset: int = 0, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> list[dict]:
    q = db.query(AuditLog)
    if user.role != "platform_admin":
        q = q.filter(AuditLog.tenant_id == user.tenant_id)
    rows = q.order_by(AuditLog.created_at.desc()).offset(max(0, offset)).limit(min(max(1, limit), 500)).all()
    return [{**{c.name: getattr(row, c.name) for c in row.__table__.columns},
             "detail": json.loads(row.detail_json or "{}")} for row in rows]
