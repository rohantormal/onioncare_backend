"""Security headers, request tracing, and sliding-window rate-limiting middleware."""

from __future__ import annotations

from collections import defaultdict, deque
import re
from threading import Lock
import time
import uuid

from fastapi import Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import get_settings
from app.utils.exceptions import build_error_response

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_AUTH_RATE_LIMITED_PATHS = {
    "/auth/login",
    "/auth/register",
    "/auth/forgot-password",
    "/auth/reset-password",
    "/auth/refresh-token",
}


def parse_rate_limit(spec: str, default: tuple[int, int] = (100, 60)) -> tuple[int, int]:
    """Parse `'10/minute'`, `'100/hour'`, or `'5/second'` into `(max_requests, window_seconds)`."""
    try:
        raw_count, raw_unit = spec.strip().lower().split("/", maxsplit=1)
        count = max(1, int(raw_count.strip()))
        unit_seconds = {
            "s": 1,
            "sec": 1,
            "second": 1,
            "seconds": 1,
            "m": 60,
            "min": 60,
            "minute": 60,
            "minutes": 60,
            "h": 3600,
            "hr": 3600,
            "hour": 3600,
            "hours": 3600,
        }[raw_unit.strip()]
        return count, unit_seconds
    except Exception:
        return default


class InMemoryRateLimiter:
    """Thread-safe sliding-window HTTP rate limiter keyed by client IP and route bucket."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def reset(self) -> None:
        """Clear all recorded request timestamps (primarily for isolated tests)."""
        with self._lock:
            self._buckets.clear()

    def check(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Return `(allowed, retry_after_seconds)` for `key` within `window_seconds`."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0


rate_limiter = InMemoryRateLimiter()


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class SecurityAndObservabilityMiddleware(BaseHTTPMiddleware):
    """Attach OWASP security headers, request IDs, timing metrics, and optional rate limiting."""

    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        started = time.perf_counter()

        incoming_req_id = (request.headers.get("x-request-id") or "").strip()
        request_id = (
            incoming_req_id if _SAFE_REQUEST_ID_RE.match(incoming_req_id) else str(uuid.uuid4())
        )
        path = request.url.path

        if settings.RATE_LIMIT_ENABLED and path.startswith(settings.API_V1_PREFIX):
            subpath = path[len(settings.API_V1_PREFIX) :]
            if subpath in _AUTH_RATE_LIMITED_PATHS:
                limit, window = parse_rate_limit(settings.RATE_LIMIT_AUTH, default=(10, 60))
                bucket_group = "auth"
            else:
                limit, window = parse_rate_limit(settings.RATE_LIMIT_DEFAULT, default=(100, 60))
                bucket_group = "default"

            client_ip = _extract_client_ip(request)
            allowed, retry_after = rate_limiter.check(
                key=f"{bucket_group}:{client_ip}",
                limit=limit,
                window_seconds=window,
            )
            if not allowed:
                response = build_error_response(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    message="Too many requests. Please slow down and try again shortly.",
                    error_code="TOO_MANY_REQUESTS",
                    headers={"Retry-After": str(retry_after)},
                )
                self._apply_security_headers(response, path, settings, request_id, started)
                return response

        response = await call_next(request)
        self._apply_security_headers(response, path, settings, request_id, started)
        return response

    @staticmethod
    def _apply_security_headers(
        response: Response,
        path: str,
        settings,
        request_id: str,
        started: float,
    ) -> None:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("X-XSS-Protection", "0")
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)

        if path.startswith(f"{settings.API_V1_PREFIX}/auth"):
            response.headers["Cache-Control"] = "no-store"

        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
