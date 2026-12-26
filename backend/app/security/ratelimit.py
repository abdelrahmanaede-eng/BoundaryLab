"""In-memory sliding-window rate limiter (Redis-backed deployments can swap this module)."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import get_settings

_buckets: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(request: Request) -> None:
    settings = get_settings()
    limit = settings.RATE_LIMIT_PER_MINUTE
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _buckets[key]
    while bucket and bucket[0] < now - 60:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Rate limit exceeded")
    bucket.append(now)


def reset_rate_limits() -> None:
    _buckets.clear()
