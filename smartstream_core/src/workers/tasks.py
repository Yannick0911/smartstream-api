"""Asynchronous Background Task Processing with ARQ, DB Overrides, Cache, and Non-blocking Threads.

Orchestrates secure audio/vision engines offloaded to worker threads via asyncio.to_thread,
checks database timemark overrides and global hash cache (Data Poisoning protection).
"""

import asyncio
import json
import os
import shutil
import tempfile
import time
from urllib.parse import urlparse

import httpx
from arq.connections import RedisSettings
from sqlalchemy import or_, select

from src.core.config import settings
from src.core.database import async_session_maker
from src.core.security import validate_url_security
from src.models.db_models import AudioFingerprint, Client, TimemarkOverride
from src.models.schemas import (
    AnalysisResponse,
    TimestampMarker,
    TimestampsContainer,
)
from src.services.audio_engine import detect_intro
from src.services.hls_parser import download_hls_segments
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


async def _check_global_cache(series_name: str) -> AudioFingerprint | None:
    """Check AudioFingerprint cache for trusted series signatures."""
    try:
        async with async_session_maker() as session:
            stmt = select(AudioFingerprint).where(
                AudioFingerprint.series_name == series_name,
                or_(AudioFingerprint.is_verified == True, AudioFingerprint.trust_score >= 50)
            )
            res = await session.execute(stmt)
            return res.scalars().first()
    except Exception:
        return None


async def _fetch_video_source(source_url: str, destination_path: str) -> None:
    """Securely materialize a remote or local video source at destination_path.

    Local file:// sources (development fixtures only, gated by
    validate_url_security) are copied directly. Remote sources are rapatriated
    via the SSRF-protected, size-capped HLS segment downloader.
    """
    parsed_url = urlparse(source_url)
    if parsed_url.scheme.lower() == "file":
        shutil.copy2(parsed_url.path, destination_path)
        return

    downloaded = await download_hls_segments(source_url, destination_path)
    if not downloaded:
        raise ValueError(f"Unable to retrieve remote video source: {source_url}")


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
    except Exception:
        pass


async def _resolve_precomputed_payload(video_id: str, start_time: float) -> dict | None:
    """Return a response built without CPU work, from an override or a trusted cache."""
    override = await _check_timemark_override(video_id)
    if override:
        intro = {"start": override.intro_start, "end": override.intro_end, "confidence_score": 100.0}
        outro = {"start": override.outro_start, "end": override.outro_end, "confidence_score": 100.0}
        return _build_analysis_response(video_id, time.time() - start_time, intro, outro)

    cache = await _check_global_cache(video_id)
    if not cache:
        return None

    try:
        cached = json.loads(cache.hash_data)
        return _build_analysis_response(video_id, 0.05, cached["intro"], cached["outro"])
    except (ValueError, KeyError, TypeError):
        # A poisoned or stale cache entry must fall through to a real analysis.
        return None


def _build_analysis_response(video_id: str, elapsed: float, intro: dict, outro: dict) -> dict:
    """Assemble strict contractual AnalysisResponse Pydantic payload Netflix-style."""
    
    # Calculate next_episode_trigger as 5 seconds after credits start
    credits_start = outro["start"]
    credits_available = credits_start > 0.0
    next_episode_trigger = round(credits_start + 5.0, 3) if credits_available else 0.0
    
    # Post-credits logic
    post_credits_available = outro.get("has_post_credits_scene", False)
    post_credits_start = outro.get("post_credits_start") or 0.0
    post_credits_end = outro["end"] if post_credits_available else 0.0

    resp = AnalysisResponse(
        video_id=video_id,
        duration_seconds=outro["end"],
        timestamps=TimestampsContainer(
            skip_intro=TimestampMarker(
                available=intro["end"] > 0.0,
                start=intro["start"],
                end=intro["end"],
                label="Passer l'intro"
            ),
            skip_credits=TimestampMarker(
                available=credits_available,
                start=credits_start,
                end=outro["end"],
                label="Passer le générique"
            ),
            post_credits_scene=TimestampMarker(
                available=post_credits_available,
                start=post_credits_start,
                end=post_credits_end,
                label="Scène additionnelle"
            )
        ),
        next_episode_trigger=next_episode_trigger
    )
    return resp.model_dump()


async def process_video_task(
    ctx: dict,
    video_url: str,
    video_id: str,
    webhook_url: str | None = None,
    client_id: int | None = None,
    previous_video_url: str | None = None,
) -> dict:
    """ARQ Worker task orchestrating video analysis with Cache and non-blocking threads."""
    _validate_task_urls(video_url, webhook_url)
    if previous_video_url:
        _validate_task_urls(previous_video_url, None)

    start_time = time.time()

    # Step A & B: short-circuit on an administrative override or a trusted cache hit.
    payload = await _resolve_precomputed_payload(video_id, start_time)
    if payload is not None:
        if webhook_url:
            await _dispatch_webhook(webhook_url, payload)
        return payload

    # Step C & D: Offload CPU-bound engines to worker threads (asyncio.to_thread)
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_video_path = os.path.join(temp_dir, "input_media.mp4")
        temp_prev_path = os.path.join(temp_dir, "prev_media.mp4") if previous_video_url else None

        await _fetch_video_source(video_url, temp_video_path)
        if previous_video_url:
            assert temp_prev_path is not None
            await _fetch_video_source(previous_video_url, temp_prev_path)

        intro_res = await asyncio.to_thread(detect_intro, temp_video_path, temp_prev_path)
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
