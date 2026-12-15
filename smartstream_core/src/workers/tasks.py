"""ARQ worker: fetch media, run the CPU engines off the event loop, persist and notify."""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import shutil
import tempfile
import time
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select

from src.core.database import async_session_maker
from src.core.queue import deserialize, redis_settings, serialize
from src.core.security import UnsafeURLError, is_local_fixture, safe_stream
from src.models.db_models import AnalysisResult, Client, TimemarkOverride
from src.models.schemas import AnalysisResponse, TimestampMarker, TimestampsContainer
from src.services.audio_engine import detect_intro
from src.services.hls_parser import MediaFetchError, download_hls_segments
from src.services.media import MediaError
from src.services.vision_engine import detect_outro_and_post_credits

logger = logging.getLogger(__name__)
WEBHOOK_ATTEMPTS = 3


def sign_webhook(secret: str, timestamp: int, body: bytes) -> str:
    """Stripe-style signature: HMAC-SHA256 over "<timestamp>.<body>" (the timestamp defeats replays)."""
    return hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


async def _dispatch_webhook(url: str, secret: str, payload: dict) -> None:
    """POST the signed payload, retrying transient failures with exponential backoff."""
    body = json.dumps(payload, separators=(",", ":")).encode()
    async with httpx.AsyncClient(timeout=10.0) as client:
        for attempt in range(WEBHOOK_ATTEMPTS):
            ts = int(time.time())
            headers = {
                "Content-Type": "application/json",
                "X-SmartStream-Signature": f"t={ts},v1={sign_webhook(secret, ts, body)}",
            }
            try:
                async with safe_stream(client, "POST", url, content=body, headers=headers) as resp:
                    if resp.status_code < 500:
                        return
            except (httpx.HTTPError, UnsafeURLError) as exc:
                logger.warning("webhook attempt %s failed: %s", attempt + 1, exc)
            await asyncio.sleep(2**attempt)


async def _fetch_video_source(source_url: str, destination_path: str) -> None:
    if is_local_fixture(source_url):
        await asyncio.to_thread(shutil.copyfile, urlsplit(source_url).path, destination_path)
        return
    await download_hls_segments(source_url, destination_path)


def _build_analysis_response(video_id: str, intro: dict, outro: dict) -> dict:
    """Assemble the player contract. Skipping the credits lands on the post-credits scene when
    there is one; the next-episode prompt is due the frame the credits start."""
    credits_start = outro["start"]
    credits_available = credits_start > 0.0
    post_start = outro.get("post_credits_start") if outro.get("has_post_credits_scene") else None
    duration = outro["end"]
    return AnalysisResponse(
        video_id=video_id,
        duration_seconds=duration,
        timestamps=TimestampsContainer(
            skip_intro=TimestampMarker(
                available=intro["end"] > 0.0, start=intro["start"], end=intro["end"], label="Passer l'intro"
            ),
            skip_credits=TimestampMarker(
                available=credits_available,
                start=credits_start,
                end=post_start or duration,
                label="Passer le générique",
            ),
            post_credits_scene=TimestampMarker(
                available=post_start is not None,
                start=post_start or 0.0,
                end=duration if post_start is not None else 0.0,
                label="Scène additionnelle",
            ),
        ),
        next_episode_trigger=credits_start if credits_available else 0.0,
    ).model_dump()


async def _analyze(video_url: str, previous_video_url: str | None) -> tuple[dict, dict]:
    with tempfile.TemporaryDirectory() as temp_dir:
        current = os.path.join(temp_dir, "current.media")
        previous = os.path.join(temp_dir, "previous.media") if previous_video_url else None
        await _fetch_video_source(video_url, current)
        if previous_video_url and previous:
            await _fetch_video_source(previous_video_url, previous)
        intro = await asyncio.to_thread(detect_intro, current, previous)
        outro = await asyncio.to_thread(detect_outro_and_post_credits, current)
    return intro, outro


async def _resolve_markers(client_id: int, video_id: str, video_url: str, previous_url: str | None) -> dict:
    """Overrides win (support fixes); otherwise run the engines and bill the real media duration."""
    async with async_session_maker() as session:
        override = await session.scalar(
            select(TimemarkOverride).where(
                TimemarkOverride.client_id == client_id, TimemarkOverride.video_id == video_id
            )
        )
    if override is not None:
        intro = {"start": override.intro_start, "end": override.intro_end}
        return _build_analysis_response(video_id, intro, {"start": override.outro_start, "end": override.outro_end})

    intro, outro = await _analyze(video_url, previous_url)
    return _build_analysis_response(video_id, intro, outro)


async def process_video_task(
    ctx: dict,
    video_url: str,
    video_id: str,
    client_id: int,
    webhook_url: str | None = None,
    previous_video_url: str | None = None,
) -> dict:
    """Run one job. Expected failures become a `failed` result instead of a crashed job."""
    task_id = ctx.get("job_id", "")
    try:
        payload, error = await _resolve_markers(client_id, video_id, video_url, previous_video_url), None
    except (MediaFetchError, MediaError, UnsafeURLError, OSError) as exc:
        payload, error = None, str(exc)[:500]

    status = "completed" if payload else "failed"
    async with async_session_maker() as session:
        client = await session.get(Client, client_id)
        session.add(
            AnalysisResult(
                task_id=task_id, client_id=client_id, video_id=video_id, status=status, payload=payload, error=error
            )
        )
        if client is not None and payload:
            client.hours_used += payload["duration_seconds"] / 3600.0
        await session.commit()
        secret = client.webhook_secret if client else ""

    body = {"task_id": task_id, "video_id": video_id, "status": status, "result": payload, "error": error}
    if webhook_url and secret:
        await _dispatch_webhook(webhook_url, secret, body)
    return body


class WorkerSettings:
    """ARQ worker configuration (`arq src.workers.tasks.WorkerSettings`)."""

    functions = [process_video_task]
    redis_settings = redis_settings
    job_serializer = staticmethod(serialize)
    job_deserializer = staticmethod(deserialize)
    job_timeout = 900
    max_tries = 1
