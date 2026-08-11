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
async def test_worker_process_video_task_fallback(async_db_session):
    """Verify process_video_task uses hybrid fallback when audio intro detection fails."""
    with patch("src.workers.tasks.async_session_maker") as mock_maker, \
         patch("src.workers.tasks.detect_intro") as mock_audio_intro, \
         patch("src.workers.tasks.find_candidate_blocks") as mock_find_blocks, \
         patch("src.workers.tasks.calculate_cut_density") as mock_calc_density, \
         patch("src.workers.tasks.detect_outro_and_post_credits") as mock_outro:
         
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.return_value = async_db_session
        mock_maker.return_value = mock_ctx

        # Audio engine fails
        mock_audio_intro.return_value = {"start": 0.0, "end": 0.0, "confidence_score": 0.0}
        
        # Hybrid engine succeeds
        mock_find_blocks.return_value = [(12.0, 32.0)]
        mock_calc_density.return_value = 0.5  # 50% density
        
        mock_outro.return_value = {"start": 0.0, "end": 0.0, "confidence_score": 0.0}

        res = await process_video_task(
            ctx={},
            video_url="https://example.com/video.mp4",
            video_id="vid_fallback_123",
        )

        skip_markers = res["playback_features"]["skip_markers"]
        assert skip_markers["intro"]["start"] == 12.0
        assert skip_markers["intro"]["end"] == 32.0
        assert skip_markers["intro"]["confidence_score"] == 50.0
