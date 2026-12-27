"""Security headers middleware, request ID tracing, and simple in-memory sliding-window rate limiter."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint


class RequestContextAndSecurityMiddleware(BaseHTTPMiddleware):
    """Attach X-Request-ID, defensive security headers, and rate limiting on mutating API routes."""

    def __init__(self, app, rate_limit_per_min: int = 120) -> None:
        super().__init__(app)
        self._rate_limit = rate_limit_per_min
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        req_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:12]}"
        request.state.request_id = req_id

        # Apply sliding-window rate limiting on mutating API endpoints
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/"):
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            bucket = self._hits[client_ip]
            cutoff = now - 60.0
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(self._hits) > 500:
                stale = [k for k, dq in self._hits.items() if not dq or dq[-1] < cutoff]
                for k in stale:
                    del self._hits[k]
            if len(bucket) >= self._rate_limit:
                resp_429 = JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "RATE_LIMIT_EXCEEDED",
                            "message": "Too many mutating requests. Retry shortly.",
                            "request_id": req_id,
                        }
                    },
                )
                resp_429.headers["X-Request-ID"] = req_id
                resp_429.headers["X-Content-Type-Options"] = "nosniff"
                resp_429.headers["X-Frame-Options"] = "DENY"
                resp_429.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                resp_429.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
                return resp_429
            bucket.append(now)

        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        return response
