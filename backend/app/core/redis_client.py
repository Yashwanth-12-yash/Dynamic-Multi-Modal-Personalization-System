"""Redis client wrapper with health checks and explicit degraded-mode reporting."""

import json
from typing import Any, Optional

import redis

from app.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class RedisManager:
    """Manages Redis connectivity, caching, and job status tracking."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._client: Optional[redis.Redis] = None
        self._available: bool = False
        self._last_error: Optional[str] = None

    def connect(self) -> bool:
        """Attempt connection to Redis; never crash app startup if unavailable."""
        if not self.settings.redis_enabled:
            self._available = False
            self._last_error = "Redis disabled by configuration."
            return False

        try:
            client = redis.Redis.from_url(
                self.settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            client.ping()
            self._client = client
            self._available = True
            self._last_error = None
            return True
        except Exception as exc:
            self._client = None
            self._available = False
            self._last_error = str(exc)
            logger.warning("Redis unavailable; entering degraded mode: %s", exc)
            return False

    @property
    def is_available(self) -> bool:
        if not self.settings.redis_enabled:
            return False
        if self._client is None:
            return self.connect()
        try:
            self._client.ping()
            self._available = True
            self._last_error = None
            return True
        except Exception as exc:
            self._available = False
            self._last_error = str(exc)
            return False

    @property
    def status_detail(self) -> dict[str, Any]:
        available = self.is_available
        return {
            "enabled": self.settings.redis_enabled,
            "available": available,
            "mode": "active" if available else "degraded_no_cache",
            "error": None if available else self._last_error,
        }

    def get_json(self, key: str) -> Optional[Any]:
        if not self.is_available or self._client is None:
            return None
        try:
            raw = self._client.get(key)
            return json.loads(raw) if raw else None
        except Exception as exc:
            logger.warning("Redis get failed for key %s: %s", key, exc)
            return None

    def set_json(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        if not self.is_available or self._client is None:
            return False
        try:
            ttl = ttl_seconds or self.settings.cache_ttl_seconds
            self._client.setex(key, ttl, json.dumps(value, default=str))
            return True
        except Exception as exc:
            logger.warning("Redis set failed for key %s: %s", key, exc)
            return False

    def delete(self, key: str) -> bool:
        if not self.is_available or self._client is None:
            return False
        try:
            self._client.delete(key)
            return True
        except Exception:
            return False

    def set_job_status(self, request_id: str, payload: dict[str, Any], ttl_seconds: int = 3600) -> bool:
        return self.set_json(f"dmps:job:{request_id}", payload, ttl_seconds=ttl_seconds)

    def get_job_status(self, request_id: str) -> Optional[dict[str, Any]]:
        data = self.get_json(f"dmps:job:{request_id}")
        return data if isinstance(data, dict) else None

    def queue_depth(self, queue_name: str = "celery") -> Optional[int]:
        if not self.is_available or self._client is None:
            return None
        try:
            broker = redis.Redis.from_url(
                self.settings.celery_broker_url,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            return int(broker.llen(queue_name))
        except Exception:
            return None


redis_manager = RedisManager()
