"""Minimal HMAC-SHA256 JWT implementation using only the Python standard library.

Intentionally supports HS256 exclusively: no asymmetric key parsing, no algorithm
negotiation, no `jku`/`x5u` claims. This eliminates algorithm-confusion and DER
public-key forgery classes of vulnerabilities found in third-party JWT libraries.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


class JWTError(Exception):
    pass


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def encode(payload: dict[str, Any], secret: str) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64encode(json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64encode(signature)}"


def decode(token: str, secret: str) -> dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise JWTError("Malformed token")
        header_b64, payload_b64, signature_b64 = parts
        header = json.loads(_b64decode(header_b64))
        if not isinstance(header, dict) or header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise JWTError("Unsupported token algorithm")
        expected = hmac.new(secret.encode("utf-8"), f"{header_b64}.{payload_b64}".encode("ascii"),
                            hashlib.sha256).digest()
        actual = _b64decode(signature_b64)
        if not hmac.compare_digest(expected, actual):
            raise JWTError("Invalid signature")
        payload = json.loads(_b64decode(payload_b64))
        if not isinstance(payload, dict):
            raise JWTError("Invalid payload")
        exp = payload.get("exp")
        if exp is None or float(exp) < time.time():
            raise JWTError("Token expired")
        return payload
    except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JWTError("Invalid token") from exc
