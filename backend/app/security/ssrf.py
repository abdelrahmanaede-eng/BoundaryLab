"""SSRF protection and safe URL validation for external integration calls."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.config import get_settings

BLOCKED_SCHEMES = {"file", "ftp", "gopher", "dict", "data", "javascript"}


def _is_private_ip(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
    except ValueError:
        pass
    try:
        for info in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return True
    except (socket.gaierror, ValueError):
        return True
    return False


def validate_integration_url(url: str, *, allow_local: bool = False) -> str:
    """Validate a URL before use by integration adapters. Raises ValueError on unsafe URLs."""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme in BLOCKED_SCHEMES or scheme not in {"http", "https"}:
        raise ValueError("Only http and https URLs are permitted")
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError("URL must include a hostname")
    settings = get_settings()
    if not settings.ALLOW_EXTERNAL_INTEGRATIONS and not allow_local:
        allowed = settings.allowed_hosts
        if host not in allowed:
            raise ValueError(f"External integration host '{host}' is not allowlisted")
    if not allow_local and _is_private_ip(host):
        raise ValueError("Private or loopback network addresses are not permitted")
    return url.rstrip("/")
