"""API-key authentication."""

from fastapi import Depends, HTTPException, Security, status
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_async_session
from src.core.security import hash_api_key
from src.models.db_models import Client

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def get_current_client(
    api_key: str | None = Security(api_key_header),
    session: AsyncSession = Depends(get_async_session),
) -> Client:
    """Resolve the caller from the hash of its key (keys are never stored in clear)."""
    if not api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header.")

    client = await session.scalar(select(Client).where(Client.api_key_hash == hash_api_key(api_key)))
    if client is None or not client.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or inactive API key.")
    return client
