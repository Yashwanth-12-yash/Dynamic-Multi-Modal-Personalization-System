"""Resilience utilities: circuit breakers and exponential-backoff retries."""

import asyncio
import threading
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, Optional, Tuple, TypeVar

from app.core.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T")


@dataclass
class CircuitBreaker:
    """Thread-safe circuit breaker protecting external AI inference endpoints."""

    name: str
    failure_threshold: int = 3
    recovery_timeout_seconds: float = 30.0
    _failure_count: int = 0
    _state: str = "closed"  # closed | open | half_open
    _opened_at: Optional[float] = None
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def allow_request(self) -> bool:
        with self._lock:
            if self._state == "closed":
                return True
            if self._state == "open":
                assert self._opened_at is not None
                if (time.monotonic() - self._opened_at) >= self.recovery_timeout_seconds:
                    self._state = "half_open"
                    logger.info("Circuit breaker '%s' moved to half_open", self.name)
                    return True
                return False
            return True

    def record_success(self) -> None:
        with self._lock:
            self._failure_count = 0
            self._state = "closed"
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            if self._failure_count >= self.failure_threshold:
                self._state = "open"
                self._opened_at = time.monotonic()
                logger.warning(
                    "Circuit breaker '%s' OPEN after %d consecutive failures",
                    self.name,
                    self._failure_count,
                )

    def reset(self) -> None:
        with self._lock:
            self._failure_count = 0
            self._state = "closed"
            self._opened_at = None

    @property
    def status(self) -> Dict[str, object]:
        with self._lock:
            return {
                "name": self.name,
                "state": self._state,
                "failure_count": self._failure_count,
                "failure_threshold": self.failure_threshold,
            }


llm_primary_breaker = CircuitBreaker("llm_primary", failure_threshold=3, recovery_timeout_seconds=30.0)
llm_fallback_breaker = CircuitBreaker("llm_fallback", failure_threshold=3, recovery_timeout_seconds=30.0)
image_service_breaker = CircuitBreaker("image_service", failure_threshold=3, recovery_timeout_seconds=30.0)


class NonRetryableProviderError(RuntimeError):
    """Raised when retrying will not succeed (e.g., 401 invalid API key)."""


async def retry_with_backoff(
    fn: Callable[[], Awaitable[T]],
    *,
    max_retries: int,
    base_delay_seconds: float = 0.6,
    operation_name: str = "operation",
) -> Tuple[T, int]:
    """Execute async callable with exponential backoff retries.

    Returns (result, attempts_used).
    """
    last_exc: Optional[Exception] = None
    attempts = max(1, max_retries + 1)
    for attempt in range(1, attempts + 1):
        try:
            result = await fn()
            return result, attempt
        except NonRetryableProviderError:
            raise
        except Exception as exc:
            last_exc = exc
            if attempt < attempts:
                delay = base_delay_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "%s attempt %d/%d failed (%s); retrying in %.2fs",
                    operation_name,
                    attempt,
                    attempts,
                    exc,
                    delay,
                )
                await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc
