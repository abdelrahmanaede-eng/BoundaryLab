"""JWT signing and verification using the maintained PyJWT library.

Security policy:
  * HS256 is the ONLY accepted algorithm (explicit allowlist, no `alg` negotiation).
  * Issuer and audience must match this application.
  * All required claims must be present: sub, exp, iat, iss, aud, jti, tenant, email, role.
  * Signature, expiration, issued-at, issuer, and audience are all verified.
"""
from __future__ import annotations

import time
from typing import Any

import jwt
from jwt.exceptions import PyJWTError

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "boundarylab"
JWT_AUDIENCE = "boundarylab-web"
REQUIRED_CLAIMS = ("sub", "exp", "iat", "iss", "aud", "jti", "tenant", "email", "role")


class JWTError(Exception):
    pass


def encode(payload: dict[str, Any], secret: str) -> str:
    return jwt.encode(
        payload,
        secret,
        algorithm=JWT_ALGORITHM,
        headers={"typ": "JWT"},
    )


def decode(token: str, secret: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={
                "require": list(REQUIRED_CLAIMS),
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )
    except PyJWTError as exc:
        raise JWTError("Invalid token") from exc
    if not all(payload.get(k) for k in REQUIRED_CLAIMS):
        raise JWTError("Missing required claims")
    try:
        if float(payload["iat"]) > time.time() + 60:
            raise JWTError("Issued-at claim is in the future")
    except (TypeError, ValueError) as exc:
        raise JWTError("Invalid issued-at claim") from exc
    return payload
