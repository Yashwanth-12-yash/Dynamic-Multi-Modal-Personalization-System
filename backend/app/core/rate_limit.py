"""Rate limiting configuration backed by SlowAPI (Redis when available, memory fallback)."""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings
from app.core.redis_client import redis_manager


def create_limiter() -> Limiter:
    settings = get_settings()
    storage_uri = settings.redis_url if redis_manager.is_available else "memory://"
    return Limiter(
        key_func=get_remote_address,
        default_limits=[f"{settings.rate_limit_per_minute}/minute"],
        storage_uri=storage_uri,
        headers_enabled=False,
    )


limiter = create_limiter()
