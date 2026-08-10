"""API Dependencies & Client Authentication.

Provides API key validation, client retrieval, and audit logging dependencies.
"""

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_async_session
from src.models.db_models import AuditLog, Client

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def get_current_client(
    request: Request,
    api_key: str | None = Security(api_key_header),
    session: AsyncSession = Depends(get_async_session),
) -> Client:
    """Validate customer API key and record invocation audit log entry."""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header.",
        )

    stmt = select(Client).where(Client.api_key == api_key)
    result = await session.execute(stmt)
    client = result.scalar_one_or_none()

    if not client or not client.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key.",
        )

    if client.plan == "free" and client.hours_used >= 5.0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Quota gratuit dépassé. Veuillez upgrader votre forfait.",
        )

    origin = request.headers.get("origin") or request.headers.get("host") or "unknown"
    audit_entry = AuditLog(
        client_id=client.id,
        video_url=str(request.url),
        origin_domain=origin,
    )
    session.add(audit_entry)
    await session.commit()

    return client
