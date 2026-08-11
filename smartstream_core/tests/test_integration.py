"""Integration unit tests for API Key Authentication, Audit Logging, and Worker Orchestration."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.database import Base, get_async_session
from src.main import app
from src.models.db_models import Client, TimemarkOverride
from src.workers.tasks import process_video_task


@pytest.fixture
async def async_db_session():
    """Fixture providing an async in-memory SQLite database session."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    await engine.dispose()


def test_api_key_auth_missing_header():
    """Verify POST /api/v1/analyze rejects requests missing X-API-Key with 401."""
    with TestClient(app) as client:
        payload = {"video_id": "vid_auth_test", "video_url": "https://example.com/video.mp4"}
        response = client.post("/api/v1/analyze", json=payload)

        assert response.status_code == 401
        assert "Missing X-API-Key header" in response.json()["detail"]


@pytest.mark.asyncio
async def test_api_key_auth_valid_client(async_db_session):
    """Verify POST /api/v1/analyze accepts requests with valid active API Key."""
    active_client = Client(api_key="sk_valid_live_key_999", is_active=True, plan="growth")
    async_db_session.add(active_client)
    await async_db_session.commit()

    async def _override_get_db():
        yield async_db_session

    app.dependency_overrides[get_async_session] = _override_get_db

    try:
        with TestClient(app) as client:
            app.state.redis_pool = AsyncMock()
            app.state.redis_pool.enqueue_job.return_value = MagicMock(job_id="job_auth_success_100")

            payload = {"video_id": "vid_auth_test", "video_url": "https://example.com/video.mp4"}
            headers = {"X-API-Key": "sk_valid_live_key_999"}
            response = client.post("/api/v1/analyze", json=payload, headers=headers)

            assert response.status_code == 202
            assert response.json()["task_id"] == "job_auth_success_100"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_worker_process_video_task_override(async_db_session):
    """Verify process_video_task uses TimemarkOverride directly when present in DB."""
    override = TimemarkOverride(
        video_id="vid_override_999",
        intro_start=10.0,
        intro_end=75.0,
        outro_start=1200.0,
        outro_end=1260.0,
    )
    async_db_session.add(override)
    await async_db_session.commit()

    with patch("src.workers.tasks.async_session_maker") as mock_maker:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = async_db_session
        mock_maker.return_value = mock_ctx

        res = await process_video_task(
            ctx={},
            video_url="https://example.com/video.mp4",
            video_id="vid_override_999",
        )

        assert res["video_id"] == "vid_override_999"
        skip_markers = res["playback_features"]["skip_markers"]
        assert skip_markers["intro"]["start"] == 10.0
        assert skip_markers["intro"]["end"] == 75.0
        assert skip_markers["intro"]["confidence_score"] == 100.0


@pytest.mark.asyncio
async def test_worker_process_video_task_cache(async_db_session):
    """Verify process_video_task uses global cache when available."""
    from src.models.db_models import AudioFingerprint
    import json

    cache_entry = AudioFingerprint(
        series_name="vid_cache_123",
        hash_data=json.dumps({
            "intro": {"start": 5.0, "end": 20.0, "confidence_score": 100.0},
            "outro": {"start": 100.0, "end": 120.0, "confidence_score": 100.0}
        }),
        trust_score=100,
        is_verified=True
    )
    async_db_session.add(cache_entry)
    await async_db_session.commit()

    with patch("src.workers.tasks.async_session_maker") as mock_maker:
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = async_db_session
        mock_maker.return_value = mock_ctx

        res = await process_video_task(
            ctx={},
            video_url="https://example.com/video.mp4",
            video_id="vid_cache_123",
        )

        skip_markers = res["playback_features"]["skip_markers"]
        assert skip_markers["intro"]["start"] == 5.0
        assert skip_markers["intro"]["end"] == 20.0
        assert "next_episode_trigger" in res
        assert res["next_episode_trigger"] == 105.0

