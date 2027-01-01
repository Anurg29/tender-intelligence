"""Multi-level L2 (in-process LRU-TTL) + L3 (Upstash Redis REST) cache with ETag helpers.

L1 lives in the browser via TanStack React Query.
L2 lives in each FastAPI worker process (sub-millisecond hits, bounded LRU).
L3 lives in Upstash Redis over REST (shared across workers/restarts, optional).
"""

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Any

import httpx
from fastapi import Request

logger = logging.getLogger(__name__)


class _MemoryLruTtlCache:
    """Thread-safe bounded in-process LRU + TTL cache (L2)."""

    def __init__(self, max_entries: int = 512) -> None:
        self._max_entries = max(16, max_entries)
        self._lock = threading.Lock()
        self._store: OrderedDict[str, tuple[float, str]] = OrderedDict()

    def get(self, key: str) -> str | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, raw = entry
            if expires_at <= now:
                self._store.pop(key, None)
                return None
            self._store.move_to_end(key)
            return raw

    def set(self, key: str, raw: str, ttl_seconds: int) -> None:
        expires_at = time.monotonic() + max(1, ttl_seconds)
        with self._lock:
            self._store[key] = (expires_at, raw)
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def delete_prefix(self, prefix: str) -> None:
        with self._lock:
            to_drop = [k for k in self._store if k.startswith(prefix)]
            for k in to_drop:
                self._store.pop(k, None)


class _UpstashRedisRestCache:
    """Minimal Upstash Redis REST client (L3) using httpx with graceful failure fallback."""

    def __init__(self, rest_url: str, rest_token: str, timeout_seconds: float = 1.5) -> None:
        self._base = rest_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {rest_token}"}
        self._timeout = timeout_seconds

    def get(self, key: str) -> str | None:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    self._base,
                    headers=self._headers,
                    json=["GET", key],
                )
            if resp.status_code >= 400:
                return None
            result = resp.json().get("result")
            return result if isinstance(result, str) else None
        except Exception as exc:
            logger.debug("L3 Redis GET failed for %s: %s", key, exc)
            return None

    def set(self, key: str, raw: str, ttl_seconds: int) -> None:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                client.post(
                    self._base,
                    headers=self._headers,
                    json=["SET", key, raw, "EX", max(1, ttl_seconds)],
                )
        except Exception as exc:
            logger.debug("L3 Redis SET failed for %s: %s", key, exc)

    def delete(self, key: str) -> None:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                client.post(
                    self._base,
                    headers=self._headers,
                    json=["DEL", key],
                )
        except Exception as exc:
            logger.debug("L3 Redis DEL failed for %s: %s", key, exc)


class TieredCache:
    """Coordinated L2 (in-process LRU-TTL) + L3 (Upstash Redis REST) JSON cache."""

    def __init__(
        self,
        *,
        l2_max_entries: int = 512,
        redis_rest_url: str = "",
        redis_rest_token: str = "",
    ) -> None:
        self._l2 = _MemoryLruTtlCache(max_entries=l2_max_entries)
        self._l3: _UpstashRedisRestCache | None = (
            _UpstashRedisRestCache(redis_rest_url, redis_rest_token)
            if redis_rest_url and redis_rest_token
            else None
        )

    @property
    def has_l3(self) -> bool:
        return self._l3 is not None

    def get(self, key: str) -> tuple[Any | None, str]:
        """Return (deserialized_value, tier) where tier is 'L2', 'L3', or 'MISS'."""
        raw = self._l2.get(key)
        if raw is not None:
            return json.loads(raw), "L2"

        if self._l3 is not None:
            raw = self._l3.get(key)
            if raw is not None:
                # Backfill L2 with a short TTL so subsequent hits stay in-process.
                self._l2.set(key, raw, ttl_seconds=30)
                return json.loads(raw), "L3"

        return None, "MISS"

    def set(self, key: str, value: Any, *, l2_ttl: int = 30, l3_ttl: int = 120) -> None:
        raw = json.dumps(value, default=str, separators=(",", ":"))
        self._l2.set(key, raw, ttl_seconds=l2_ttl)
        if self._l3 is not None:
            self._l3.set(key, raw, ttl_seconds=l3_ttl)

    def invalidate(self, key: str) -> None:
        self._l2.delete(key)
        if self._l3 is not None:
            self._l3.delete(key)

    def invalidate_prefix(self, prefix: str) -> None:
        self._l2.delete_prefix(prefix)


def make_etag(payload: Any) -> str:
    raw = json.dumps(payload, default=str, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()[:20]
    return f'W/"{digest}"'


def etag_matches(request: Request, etag: str) -> bool:
    if_none_match = request.headers.get("if-none-match", "")
    if not if_none_match:
        return False
    candidates = [tag.strip() for tag in if_none_match.split(",")]
    return "*" in candidates or etag in candidates


def get_cache_from_request(request: Request) -> TieredCache | None:
    cache = getattr(request.app.state, "cache", None)
    return cache if isinstance(cache, TieredCache) else None
