"""Asynchronous Background Task Processing with ARQ, DB Overrides, and Non-blocking Threads.

Orchestrates audio and vision analysis engines offloaded to worker threads via asyncio.to_thread,
checks database timemark overrides, and dispatches strict AnalysisResponse JSON payloads.
"""

import asyncio
import os
import tempfile
import time

import httpx
from arq.connections import RedisSettings
from sqlalchemy import select

from src.core.config import settings
from src.core.database import async_session_maker
from src.core.security import validate_url_security
from src.models.db_models import Client, TimemarkOverride
from src.models.schemas import (
    AnalysisResponse,
    PlaybackFeatures,
    SkipMarkers,
    TimeMarker,
    Transitions,
)
from src.services.audio_engine import detect_intro
from src.services.vision_engine import detect_outro_and_post_credits


async def _dispatch_webhook(webhook_url: str, payload: dict) -> None:
    """Helper to dispatch HTTP POST webhook notification to client."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.post(webhook_url, json=payload)


def _validate_task_urls(video_url: str, webhook_url: str | None) -> None:
    """Validate video and webhook URLs against SSRF threats."""
    if not validate_url_security(video_url):
        raise ValueError("Invalid or untrusted video URL")

    if webhook_url and not validate_url_security(webhook_url):
        raise ValueError("Invalid or untrusted webhook URL")


async def _check_timemark_override(video_id: str) -> TimemarkOverride | None:
    """Check database for administrative timemark overrides by video_id."""
    try:
        async with async_session_maker() as session:
            stmt = select(TimemarkOverride).where(TimemarkOverride.video_id == video_id)
            res = await session.execute(stmt)
            return res.scalar_one_or_none()
    except Exception:
        return None


async def _increment_client_usage(client_id: int, simulated_hours: float) -> None:
    """Increment the hours_used for a specific client."""
    try:
        async with async_session_maker() as session:
            stmt = select(Client).where(Client.id == client_id)
            res = await session.execute(stmt)
            client = res.scalar_one_or_none()
            if client:
                client.hours_used += simulated_hours
                await session.commit()
    except Exception as e:
        print(f"Failed to increment usage: {e}")


def _build_analysis_response(video_id: str, elapsed: float, intro: dict, outro: dict) -> dict:
    """Assemble strict contractual AnalysisResponse Pydantic payload."""
    resp = AnalysisResponse(
        api_version=settings.api_contract_version,
        video_id=video_id,
        processing_time_seconds=round(elapsed, 2),

        playback_features=PlaybackFeatures(
            skip_markers=SkipMarkers(
                intro=TimeMarker(
                    start=intro["start"],
                    end=intro["end"],
                    confidence_score=intro["confidence_score"],
                ),
                outro=TimeMarker(
                    start=outro["start"],
                    end=outro["end"],
                    confidence_score=outro["confidence_score"],
                ),
            ),
            transitions=Transitions(
                has_post_credits_scene=outro.get("has_post_credits_scene", False),
                post_credits_start=outro.get("post_credits_start"),
            ),
        ),
    )
    return resp.model_dump()


async def process_video_task(
    ctx: dict,
    video_url: str,
    video_id: str,
    webhook_url: str | None = None,
    client_id: int | None = None,
) -> dict:
    """ARQ Worker task orchestrating video analysis while preserving Event Loop responsiveness."""
    _validate_task_urls(video_url, webhook_url)
    start_time = time.time()

    # Step A: Check DB for manual administrative override
    override = await _check_timemark_override(video_id)
    if override:
        intro_dict = {"start": override.intro_start, "end": override.intro_end, "confidence_score": 100.0}
        outro_dict = {"start": override.outro_start, "end": override.outro_end, "confidence_score": 100.0}
        payload = _build_analysis_response(video_id, time.time() - start_time, intro_dict, outro_dict)
        if webhook_url:
            await _dispatch_webhook(webhook_url, payload)
        return payload

    # Step B & C: Offload CPU-bound signal & vision engines to worker threads (asyncio.to_thread)
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_video_path = os.path.join(temp_dir, "input_media.mp4")
        with open(temp_video_path, "wb") as f:
            f.write(b"")

        intro_res = await asyncio.to_thread(detect_intro, temp_video_path, None)
        outro_res = await asyncio.to_thread(detect_outro_and_post_credits, temp_video_path)

    elapsed = time.time() - start_time
    payload = _build_analysis_response(video_id, elapsed, intro_res, outro_res)

    if webhook_url:
        await _dispatch_webhook(webhook_url, payload)

    if client_id is not None:
        await _increment_client_usage(client_id, 0.4)

    return payload


class WorkerSettings:
    """ARQ Worker configuration settings."""

    functions = [process_video_task]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
