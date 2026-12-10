"""
Rate Limiting Middleware

Implements rate limiting using slowapi to prevent abuse.
Configured via settings for different endpoints.
"""

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from app.core.config import settings


def get_rate_limiter() -> Limiter:
    """
    Create and configure rate limiter instance.
    
    Uses client IP address for rate limit identification.
    Configured from settings.
    """
    if not settings.RATE_LIMIT_ENABLED:
        # Return disabled limiter if rate limiting is off
        return Limiter(
            key_func=get_remote_address,
            enabled=False
        )
    
    return Limiter(
        key_func=get_remote_address,
        default_limits=[settings.API_RATE_LIMIT],
        enabled=True
    )


# Global limiter instance
limiter = get_rate_limiter()


def get_limiter():
    """Dependency to inject limiter into routes."""
    return limiter
