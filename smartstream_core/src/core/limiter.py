"""Shared slowapi Rate Limiter instance.

Instantiated once here so both the FastAPI application (main.py) and
individual route modules can reference the same limiter without triggering
a circular import.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
