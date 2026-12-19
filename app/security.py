"""Optional API protection for the unified FastAPI service (same rules as server/security.js).

QITAA_API_KEY empty -> no key (local use). Set -> x-api-key must match.
RATE_LIMIT_PER_MINUTE -> per-IP limit, default 60. Read on each request.
"""
from __future__ import annotations

import hmac
import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

MAX_BODY_BYTES = 100 * 1024
_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def _limit() -> int:
    try:
        value = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "60"))
    except ValueError:
        return 60
    return value if 1 <= value <= 10000 else 60


def rate_limit(request: Request) -> None:
    now = time.monotonic()
    key = request.client.host if request.client else "unknown"
    with _lock:
        hits = _hits[key]
        while hits and hits[0] <= now - 60:
            hits.popleft()
        if len(hits) >= _limit():
            raise HTTPException(429, "Rate limit exceeded. Try again in a minute.")
        hits.append(now)
        if len(_hits) > 10000:
            _hits.clear()


def require_api_key(request: Request) -> None:
    rate_limit(request)
    expected = os.environ.get("QITAA_API_KEY", "")
    if not expected:
        return
    supplied = request.headers.get("x-api-key", "")
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(401, "Valid x-api-key header required")


class BodyLimit(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        return await call_next(request)


def reset() -> None:
    with _lock:
        _hits.clear()
