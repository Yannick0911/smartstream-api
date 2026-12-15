"""Shared slowapi limiter (own module to avoid a circular import with main.py)."""

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from src.core.security import hash_api_key


def api_key_or_ip(request: Request) -> str:
    """Throttle per account when authenticated, so tenants behind one NAT don't starve each other."""
    key = request.headers.get("x-api-key")
    return hash_api_key(key) if key else get_remote_address(request)


limiter = Limiter(key_func=get_remote_address)
