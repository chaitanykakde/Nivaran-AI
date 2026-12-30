"""In-process per-IP rate limiting (protects the public LLM endpoints).

Sliding-window counter per client IP. Single-container deployment, so an in-memory
limiter is sufficient. /health is exempt. RATE_LIMIT_PER_MIN=0 disables it.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        limit: int | None = None,
        window: int = 60,
        reference_limit: int | None = None,
    ) -> None:
        super().__init__(app)
        self.limit = (
            limit
            if limit is not None
            else int(os.environ.get("RATE_LIMIT_PER_MIN", "1000"))
        )
        self.window = window
        self.reference_limit = (
            reference_limit
            if reference_limit is not None
            else int(os.environ.get("REFERENCE_RATE_LIMIT_PER_MIN", "240"))
        )
        self.telemetry_limit = int(os.environ.get("TELEMETRY_RATE_LIMIT_PER_MIN", str(self.limit)))
        if self.limit < 0 or self.reference_limit <= 0 or self.telemetry_limit < 0:
            raise ValueError(
                "Request limits must be non-negative with a positive reference limit"
            )
        self._hits: dict[tuple[str, str], deque] = defaultdict(deque)

    def _client_ip(self, request) -> str:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request, call_next):
        if (
            self.limit == 0
            or request.url.path in {"/health", "/api/health"}
            or request.method == "OPTIONS"
        ):
            return await call_next(request)
        ip = self._client_ip(request)
        # Exact read-only catalog endpoints never invoke the model. Browsing
        # them must not consume the allowance for submitting an intake turn.
        reference = request.method == "GET" and request.url.path in {
            "/api/reference/categories",
            "/api/reference/departments",
            "/api/reference/talukas",
        }
        path = request.url.path
        telemetry = request.method == "GET" and path.startswith(("/api/public/telemetry/", "/api/public/ai-logs/"))
        bucket, limit = "operations", self.limit
        if reference:
            bucket, limit = "reference", self.reference_limit
        elif telemetry:
            bucket, limit = "telemetry", self.telemetry_limit
        if limit == 0:
            return await call_next(request)
        now = time.monotonic()
        dq = self._hits[(ip, bucket)]
        cutoff = now - self.window
        while dq and dq[0] <= cutoff:
            dq.popleft()
        if len(dq) >= limit:
            retry = int(self.window - (now - dq[0])) + 1 if dq else self.window
            return JSONResponse(
                status_code=429,
                # ACAO so browsers can read the 429 (this runs outside CORS middleware).
                headers={"Retry-After": str(retry), "Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "Retry-After"},
                content={
                    "error": "rate_limited",
                    "bucket": bucket,
                    "detail": "Too many requests — slow down and retry shortly.",
                },
            )
        dq.append(now)
        return await call_next(request)


__all__ = ["RateLimitMiddleware"]
