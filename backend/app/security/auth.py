"""Secure authentication: bcrypt hashing, JWT cookies, CSRF double-submit protection."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, User
from app.security.jwt_tokens import JWT_AUDIENCE, JWT_ISSUER, JWTError
from app.security.jwt_tokens import decode as decode_jwt
from app.security.jwt_tokens import encode as encode_jwt
from app.security.rbac import require_permission

COOKIE_NAME = "bl_session"
CSRF_COOKIE = "bl_csrf"
_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user: User) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "tenant": user.tenant_id,
        "email": user.email,
        "role": user.role,
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "exp": int(expire.timestamp()),
        "iat": int(datetime.now(timezone.utc).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return encode_jwt(payload, settings.SECRET_KEY)


def decode_token(token: str) -> dict:
    try:
        return decode_jwt(token, get_settings().SECRET_KEY)
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session") from exc


def set_session(response: Response, user: User) -> str:
    token = create_access_token(user)
    csrf = secrets.token_urlsafe(24)
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="lax",
        secure=settings.ENVIRONMENT == "production", max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE, csrf, httponly=False, samesite="lax",
        secure=settings.ENVIRONMENT == "production", max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    return csrf


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    token = credentials.credentials if credentials else request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    payload = decode_token(token)
    user = db.get(User, payload.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is inactive or missing")
    # CSRF double-submit check for cookie-authenticated state-changing requests
    if not credentials and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        verify_csrf(request)
    return user


def verify_csrf(request: Request) -> None:
    """Enforce double-submit CSRF check for cookie-authenticated requests."""
    cookie_csrf = request.cookies.get(CSRF_COOKIE)
    header_csrf = request.headers.get("X-CSRF-Token")
    if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid")


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    token = credentials.credentials if credentials else request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        payload = decode_token(token)
    except HTTPException:
        return None
    return db.get(User, payload.get("sub"))


def require_role(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles and user.role != "platform_admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return user
    return dependency


def require_perm(permission: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        require_permission(user.role, permission)
        return user
    return dependency


def audit(db: Session, user: User | None, action: str, resource_type: str = "", resource_id: str = "",
          detail: dict | None = None, request: Request | None = None, tenant_id: str | None = None) -> None:
    import json
    entry = AuditLog(
        tenant_id=tenant_id or (user.tenant_id if user else ""),
        actor_id=user.id if user else "",
        actor_email=user.email if user else "",
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        detail_json=json.dumps(detail or {}, default=str),
        ip_address=request.client.host if request and request.client else "",
    )
    db.add(entry)
    db.commit()


def safe_error(message: str) -> HTTPException:
    """Never leak internal exception details to clients."""
    digest = hashlib.sha256(message.encode("utf-8")).hexdigest()[:8]
    return HTTPException(status_code=500, detail=f"Internal error (ref {digest})")
