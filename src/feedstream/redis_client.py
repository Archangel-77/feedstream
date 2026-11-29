import json
import time
from typing import Any

import redis.asyncio as redis
from redis.asyncio import Redis

from feedstream.observability.metrics import (
    METRIC_CACHE_HITS_TOTAL,
    METRIC_CACHE_MISSES_TOTAL,
    observe_cache_invalidation,
)
from feedstream.settings import Settings


class RedisClient:
    """Async Redis client with caching utilities."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._client: Redis | None = None
        self._hits = 0
        self._misses = 0
        # Cache must never become a hard dependency: after a failure, skip
        # Redis entirely for a cooldown instead of paying the timeout per call.
        self._unavailable_until = 0.0

    def _is_unavailable(self) -> bool:
        return time.monotonic() < self._unavailable_until

    def _mark_unavailable(self) -> None:
        self._unavailable_until = time.monotonic() + self.settings.redis_failure_cooldown_seconds

    async def connect(self) -> Redis:
        """Initialize Redis connection."""
        if self._client is None:
            self._client = redis.from_url(
                self.settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=self.settings.redis_socket_timeout_seconds,
                socket_timeout=self.settings.redis_socket_timeout_seconds,
            )
        return self._client

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None

    async def get(self, key: str) -> Any | None:
        """Get value from Redis cache."""
        if self._is_unavailable():
            self._misses += 1
            METRIC_CACHE_MISSES_TOTAL.inc()
            return None
        client = await self.connect()
        try:
            value = await client.get(key)
            if value is None:
                self._misses += 1
                METRIC_CACHE_MISSES_TOTAL.inc()
                return None
            self._hits += 1
            METRIC_CACHE_HITS_TOTAL.inc()
            return json.loads(value)
        except redis.RedisError:
            self._mark_unavailable()
            return None
        except json.JSONDecodeError:
            return None

    async def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """Set value in Redis cache with TTL."""
        if self._is_unavailable():
            return False
        client = await self.connect()
        try:
            serialized = json.dumps(value, default=str)
            return await client.setex(key, ttl, serialized)
        except (TypeError, ValueError):
            return False
        except redis.RedisError:
            self._mark_unavailable()
            return False

    async def delete(self, key: str) -> bool:
        """Delete key from Redis cache."""
        if self._is_unavailable():
            return False
        client = await self.connect()
        try:
            return bool(await client.delete(key))
        except redis.RedisError:
            self._mark_unavailable()
            return False

    async def delete_pattern(self, pattern: str) -> int:
        """Delete keys matching pattern using SCAN (never blocks Redis)."""
        if self._is_unavailable():
            return 0
        client = await self.connect()
        try:
            deleted = 0
            async for key in client.scan_iter(match=pattern, count=500):
                deleted += int(await client.delete(key) or 0)
            if deleted:
                observe_cache_invalidation(deleted)
            return deleted
        except redis.RedisError:
            self._mark_unavailable()
            return 0

    def generate_cache_key(self, prefix: str, **kwargs) -> str:
        """Generate cache key from parameters."""
        # Sort kwargs for consistent keys
        sorted_params = sorted(kwargs.items())
        param_str = ":".join(f"{k}={v}" for k, v in sorted_params if v is not None)
        return f"{prefix}:{param_str}" if param_str else prefix

    def get_cache_stats(self) -> dict[str, int]:
        return {
            "hits": self._hits,
            "misses": self._misses,
        }


# Global Redis client instance
redis_client: RedisClient | None = None


async def get_redis_client() -> RedisClient:
    """Get or create Redis client instance."""
    global redis_client
    if redis_client is None:
        from feedstream.settings import get_settings

        settings = get_settings()
        redis_client = RedisClient(settings)
    return redis_client
