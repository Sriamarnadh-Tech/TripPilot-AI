"""Cache abstraction: Redis when configured, in-process TTL cache otherwise.

Used for destination-level discovery caching, weather, and routing results.
Temporary state and cache data never live in PostgreSQL.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Optional, Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class Cache(Protocol):
    """Minimal synchronous cache interface."""

    def get(self, key: str) -> Optional[Any]:
        """Return the cached value or None."""
        ...

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Store a value with a TTL."""
        ...

    def delete(self, key: str) -> None:
        """Invalidate a key."""
        ...


class InMemoryTTLCache:
    """Thread-safe in-process TTL cache used when Redis is not configured."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        """Return the cached value if present and not expired."""
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at < time.monotonic():
                del self._data[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Store a value with a TTL."""
        with self._lock:
            self._data[key] = (time.monotonic() + max(1, ttl_seconds), value)

    def delete(self, key: str) -> None:
        """Invalidate a key."""
        with self._lock:
            self._data.pop(key, None)


class RedisCache:
    """Redis-backed cache implementing the same interface."""

    def __init__(self, url: str) -> None:
        try:
            import redis as redis_module
        except ImportError as exc:
            raise RuntimeError(
                "REDIS_URL is configured but the 'redis' package is not installed."
            ) from exc
        self._client = redis_module.Redis.from_url(url, decode_responses=True)

    def get(self, key: str) -> Optional[Any]:
        """Return the cached value if present."""
        try:
            raw = self._client.get(key)
        except Exception as exc:  # Redis unavailability must not break requests.
            logger.warning("Redis get failed for %s: %s", key, exc)
            return None
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            return raw

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Store a JSON-serializable value with a TTL."""
        try:
            self._client.setex(key, max(1, ttl_seconds), json.dumps(value, default=str))
        except Exception as exc:
            logger.warning("Redis set failed for %s: %s", key, exc)

    def delete(self, key: str) -> None:
        """Invalidate a key."""
        try:
            self._client.delete(key)
        except Exception as exc:
            logger.warning("Redis delete failed for %s: %s", key, exc)


_cache: Optional[Cache] = None


def get_cache() -> Cache:
    """Return the process-wide cache (Redis when configured, else in-memory)."""
    global _cache
    if _cache is None:
        settings = get_settings()
        if settings.redis_url:
            try:
                _cache = RedisCache(settings.redis_url)
                logger.info("Using Redis cache at configured URL.")
            except RuntimeError:
                _cache = InMemoryTTLCache()
                logger.warning("Redis package unavailable; using in-memory cache.")
        else:
            _cache = InMemoryTTLCache()
            logger.info("REDIS_URL not configured; using in-memory cache.")
    return _cache


def reset_cache() -> None:
    """Drop the cached cache instance (tests)."""
    global _cache
    _cache = None


def cache_key(*parts: object) -> str:
    """Build a namespaced cache key."""
    return ":".join(str(part).strip().casefold().replace(" ", "_") for part in parts if part)
