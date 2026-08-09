"""Unit tests for SQLAlchemy database models and async SQLite in-memory persistence."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.database import Base
from src.models.db_models import AuditLog, Client, TimemarkOverride


@pytest.mark.asyncio
async def test_database_models_persistence():
    """Verify asynchronous database table creation, insertion, and querying."""
    test_engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        # Create and persist a Client instance
        new_client = Client(api_key="sk_test_secret_key_12345", is_active=True, plan="growth")
        session.add(new_client)
        await session.commit()

        # Query back the Client record
        result = await session.execute(select(Client).where(Client.api_key == "sk_test_secret_key_12345"))
        db_client = result.scalar_one_or_none()

        assert db_client is not None
        assert db_client.api_key == "sk_test_secret_key_12345"
        assert db_client.is_active is True
        assert db_client.plan == "growth"

        # Create AuditLog linked to Client
        audit = AuditLog(
            client_id=db_client.id,
            video_url="https://example.com/movie.mp4",
            origin_domain="https://my-streaming-app.io",
        )
        session.add(audit)

        # Create TimemarkOverride
        override = TimemarkOverride(
            video_id="vid_override_101",
            intro_start=15.0,
            intro_end=90.0,
            outro_start=1400.0,
            outro_end=1460.0,
        )
        session.add(override)
        await session.commit()

        # Assert AuditLog relation
        res_audit = await session.execute(select(AuditLog).where(AuditLog.client_id == db_client.id))
        db_audit = res_audit.scalar_one()
        assert db_audit.video_url == "https://example.com/movie.mp4"

        # Assert TimemarkOverride record
        res_override = await session.execute(select(TimemarkOverride).where(TimemarkOverride.video_id == "vid_override_101"))
        db_override = res_override.scalar_one()
        assert db_override.intro_start == 15.0

    await test_engine.dispose()
