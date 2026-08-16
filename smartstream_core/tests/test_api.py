"""Unit tests for FastAPI endpoints and Async ARQ worker tasks."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from arq.jobs import JobStatus
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_client
from src.core.database import get_async_session
from src.main import app
from src.models.db_models import Client
from src.workers.tasks import process_video_task


@pytest.fixture
def mock_redis_pool():
    """Fixture mocking Arq Redis pool attached to FastAPI app.state."""
    pool = AsyncMock()
    mock_job = MagicMock()
    mock_job.job_id = "test_job_999"
    pool.enqueue_job = AsyncMock(return_value=mock_job)
    app.state.redis_pool = pool
    return pool


@pytest.fixture(autouse=True)
def mock_auth_dependency():
    """Bypass auth dependency for base API route unit tests."""
    mock_client = Client(id=1, api_key="sk_test_mock_key", is_active=True, plan="free")
    app.dependency_overrides[get_current_client] = lambda: mock_client
    yield
    app.dependency_overrides.clear()


def test_submit_analysis_task_success(mock_redis_pool):
    """Verify POST /api/v1/analyze enqueues job and returns 202 status."""
    with TestClient(app) as client:
        app.state.redis_pool = mock_redis_pool
        payload = {"video_id": "vid_123", "video_url": "https://example.com/video.mp4"}
        response = client.post("/api/v1/analyze", json=payload)

        assert response.status_code == 202
        data = response.json()
        assert data["task_id"] == "test_job_999"
        assert data["status"] == "queued"
        mock_redis_pool.enqueue_job.assert_called_once()


def test_submit_analysis_task_ssrf_blocked(mock_redis_pool):
    """Verify POST /api/v1/analyze rejects local/private URLs with 400 status."""
    with TestClient(app) as client:
        app.state.redis_pool = mock_redis_pool
        payload = {"video_id": "vid_123", "video_url": "http://127.0.0.1/internal_video.mp4"}
        response = client.post("/api/v1/analyze", json=payload)

        assert response.status_code == 400
        assert "SSRF violation" in response.json()["detail"]


@patch("src.api.routes.Job")
def test_get_task_result_completed(mock_job_class, mock_redis_pool):
    """Verify GET /api/v1/results/{task_id} returns completed result."""
    job_instance = AsyncMock()
    job_instance.status.return_value = JobStatus.complete
    job_instance.result.return_value = {"video_id": "vid_demo_123", "duration_seconds": 120.0, "timestamps": {}, "next_episode_trigger": 0.0}
    mock_job_class.return_value = job_instance

    with TestClient(app) as client:
        app.state.redis_pool = mock_redis_pool
        response = client.get("/api/v1/analyze/test_job_999")

        assert response.status_code == 200
        data = response.json()
        assert data["task_id"] == "test_job_999"
        assert data["status"] == "completed"
        assert data["result"]["video_id"] == "vid_demo_123"


@pytest.mark.asyncio
async def test_process_video_task_with_webhook():
    """Verify process_video_task executes and sends webhook POST request."""

    async def _fake_download(source_url, destination_path, *args, **kwargs):
        open(destination_path, "wb").close()
        return True

    with (
        patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post,
        patch("src.workers.tasks.download_hls_segments", side_effect=_fake_download) as mock_download,
    ):
        result = await process_video_task(
            ctx={},
            video_url="https://example.com/video.mp4",
            video_id="vid_demo_123",
            webhook_url="https://example.com/webhook",
        )

        assert result["video_id"] == "vid_demo_123"
        mock_download.assert_called_once()
        mock_post.assert_called_once()
        assert mock_post.call_args[0][0] == "https://example.com/webhook"



class IntentionalCrash(Exception):
    """Raised only to exercise the catch-all exception handler."""


def test_global_exception_handler():
    """Verify unhandled exceptions are caught and return a 500 JSON response."""
    @app.get("/api/v1/trigger-500")
    def trigger_error():
        raise IntentionalCrash("Intentional crash")


    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/trigger-500")
        assert response.status_code == 500
        data = response.json()
        assert data["error"] == "Internal Server Error"
        assert "message" in data


def test_validation_error_handler(mock_redis_pool):
    """Verify Pydantic validation errors return structured 422 JSON."""
    with TestClient(app) as client:
        app.state.redis_pool = mock_redis_pool
        # Missing video_url which is required by SubmitTaskRequest
        payload = {"video_id": "vid_123"}
        response = client.post("/api/v1/analyze", json=payload)

        assert response.status_code == 422
        data = response.json()
        assert data["error"] == "Validation Error"
        assert "details" in data


def test_register_client():
    """Verify client registration returns a new API key."""
    mock_session = AsyncMock()
    mock_session.add = MagicMock()

    async def mock_refresh(instance):
        instance.id = 42

    mock_session.refresh = AsyncMock(side_effect=mock_refresh)
    app.dependency_overrides[get_async_session] = lambda: mock_session
    
    with TestClient(app) as client:
        response = client.post("/api/v1/clients/register")
        assert response.status_code == 201
        data = response.json()
        assert "api_key" in data
        assert data["api_key"].startswith("sk_prod_")
        assert data["client_id"] == 42
        mock_session.add.assert_called_once()
        mock_session.commit.assert_called_once()
        mock_session.refresh.assert_called_once()

    app.dependency_overrides.pop(get_async_session, None)


def test_update_webhook():
    """Verify webhook update succeeds for authenticated client."""
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    app.dependency_overrides[get_async_session] = lambda: mock_session
    
    with TestClient(app) as client:
        payload = {"webhook_url": "https://example.com/webhook"}
        response = client.put("/api/v1/clients/webhook", json=payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"
        assert data["webhook_url"] == "https://example.com/webhook"
        mock_session.commit.assert_called_once()

    app.dependency_overrides.pop(get_async_session, None)


@pytest.mark.asyncio
async def test_quota_exceeded():
    """Verify get_current_client raises HTTP 402 when free plan exceeds quota."""
    from fastapi import HTTPException
    
    mock_request = MagicMock()
    mock_request.headers.get.return_value = "localhost"
    
    mock_session = AsyncMock()
    mock_result = MagicMock()
    
    mock_client = Client(id=2, api_key="sk_test_free_key", is_active=True, plan="free", hours_used=5.1)
    mock_result.scalar_one_or_none.return_value = mock_client
    mock_session.execute.return_value = mock_result
    
    with pytest.raises(HTTPException) as exc_info:
        await get_current_client(request=mock_request, api_key="sk_test_free_key", session=mock_session)
        
    assert exc_info.value.status_code == 402
    assert "Quota gratuit dépassé" in exc_info.value.detail
