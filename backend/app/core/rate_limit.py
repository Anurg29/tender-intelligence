import hashlib
import math
import time
from collections.abc import Callable
from threading import Lock

from fastapi import HTTPException, Request, status


class TokenBucketRateLimiter:
    """Thread-safe in-memory token bucket limiter keyed per caller and endpoint scope."""

    def __init__(
        self,
        *,
        time_fn: Callable[[], float] = time.monotonic,
        max_buckets: int = 10_000,
    ) -> None:
        self._time_fn = time_fn
        self._max_buckets = max_buckets
        self._lock = Lock()
        self._buckets: dict[str, tuple[float, float]] = {}

    def consume(
        self,
        key: str,
        *,
        capacity: int,
        refill_per_minute: float,
        cost: float = 1.0,
    ) -> tuple[bool, int]:
        """Attempt to take `cost` tokens; returns `(allowed, retry_after_seconds)`."""
        if capacity <= 0 or refill_per_minute <= 0:
            raise ValueError("capacity and refill_per_minute must be positive.")
        refill_per_sec = refill_per_minute / 60.0
        now = self._time_fn()

        with self._lock:
            if len(self._buckets) >= self._max_buckets and key not in self._buckets:
                self._prune_oldest_locked(now, refill_per_sec, capacity)

            tokens, last_ts = self._buckets.get(key, (float(capacity), now))
            elapsed = max(0.0, now - last_ts)
            tokens = min(float(capacity), tokens + elapsed * refill_per_sec)

            if tokens >= cost:
                self._buckets[key] = (tokens - cost, now)
                return True, 0

            deficit = cost - tokens
            retry_after = max(1, math.ceil(deficit / refill_per_sec))
            self._buckets[key] = (tokens, now)
            return False, retry_after

    def _prune_oldest_locked(
        self, now: float, refill_per_sec: float, default_cap: int
    ) -> None:
        to_drop = [
            k
            for k, (tok, ts) in self._buckets.items()
            if tok + max(0.0, now - ts) * refill_per_sec >= float(default_cap)
        ]
        for k in to_drop[: len(self._buckets) // 2 + 1]:
            self._buckets.pop(k, None)
        if len(self._buckets) >= self._max_buckets:
            self._buckets.clear()


def _caller_identity(request: Request) -> str:
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header:
        digest = hashlib.sha256(auth_header.encode("utf-8")).hexdigest()[:16]
        return f"auth:{digest}"
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if forwarded:
        return f"ip:{forwarded}"
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


def rate_limit(
    scope: str,
    *,
    capacity: int,
    refill_per_minute: float,
) -> Callable[[Request], None]:
    """Build a FastAPI dependency enforcing a token bucket per caller & scope."""

    def _dependency(request: Request) -> None:
        settings = getattr(request.app.state, "settings", None)
        if settings is not None and not getattr(settings, "rate_limit_enabled", True):
            return

        limiter: TokenBucketRateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        if limiter is None:
            limiter = TokenBucketRateLimiter()
            request.app.state.rate_limiter = limiter

        bucket_key = f"{scope}:{_caller_identity(request)}"
        allowed, retry_after = limiter.consume(
            bucket_key,
            capacity=capacity,
            refill_per_minute=refill_per_minute,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry shortly.",
                headers={"Retry-After": str(retry_after)},
            )

    return _dependency
