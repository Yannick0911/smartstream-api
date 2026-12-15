"""Worker orchestration: persistence, billing, failure reporting, tenant-scoped overrides."""

from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from src.models.db_models import AnalysisResult, Client, TimemarkOverride
from src.services.hls_parser import MediaFetchError
from src.workers.tasks import process_video_task
from tests.conftest import make_client

INTRO = {"start": 5.0, "end": 35.0, "confidence_score": 95.0}
OUTRO = {"start": 1300.0, "end": 1440.0, "has_post_credits_scene": False}


async def test_success_persists_bills_duration_and_signs_webhook(session_maker):
    client, _ = await make_client(session_maker)
    with (
        patch("src.workers.tasks._analyze", AsyncMock(return_value=(INTRO, OUTRO))),
        patch("src.workers.tasks._dispatch_webhook", AsyncMock()) as webhook,
    ):
        body = await process_video_task(
            {"job_id": "j1"},
            video_url="https://cdn.example.com/a.m3u8",
            video_id="ep_1",
            client_id=client.id,
            webhook_url="https://example.com/hook",
        )

    assert body["status"] == "completed"
    assert body["result"]["timestamps"]["skip_credits"]["start"] == 1300.0
    assert body["result"]["next_episode_trigger"] == 1305.0
    webhook.assert_awaited_once_with("https://example.com/hook", "whsec_test", body)
    async with session_maker() as s:
        assert (await s.scalars(select(AnalysisResult))).one().status == "completed"
        assert (await s.get(Client, client.id)).hours_used == 1440.0 / 3600.0


async def test_fetch_failure_is_reported_not_raised_and_not_billed(session_maker):
    client, _ = await make_client(session_maker)
    with patch("src.workers.tasks._analyze", AsyncMock(side_effect=MediaFetchError("Only HLS"))):
        body = await process_video_task(
            {"job_id": "j2"}, video_url="https://cdn.example.com/a.mp4", video_id="ep_1", client_id=client.id
        )
    assert body == {"task_id": "j2", "video_id": "ep_1", "status": "failed", "result": None, "error": "Only HLS"}
    async with session_maker() as s:
        assert (await s.get(Client, client.id)).hours_used == 0.0


async def test_override_applies_only_to_its_own_client(session_maker):
    owner, _ = await make_client(session_maker)
    other, _ = await make_client(session_maker)
    async with session_maker() as s:
        s.add(
            TimemarkOverride(
                client_id=owner.id,
                video_id="ep_1",
                intro_start=10,
                intro_end=70,
                outro_start=1200,
                outro_end=1260,
            )
        )
        await s.commit()

    body = await process_video_task({"job_id": "j3"}, video_url="https://x", video_id="ep_1", client_id=owner.id)
    assert body["result"]["timestamps"]["skip_intro"]["end"] == 70

    with patch("src.workers.tasks._analyze", AsyncMock(return_value=(INTRO, OUTRO))) as engines:
        body = await process_video_task({"job_id": "j4"}, video_url="https://x", video_id="ep_1", client_id=other.id)
    engines.assert_awaited_once()
    assert body["result"]["timestamps"]["skip_intro"]["end"] == 35.0
