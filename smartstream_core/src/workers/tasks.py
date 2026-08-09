"""Asynchronous Background Task Processing with ARQ and Redis.

Handles video analysis jobs in isolated ephemeral temp directories and delivers
results via HTTP Webhooks upon completion.
"""

import asyncio
import tempfile
from arq.connections import RedisSettings
import httpx
from src.core.config import settings
from src.core.security import validate_url_security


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


async def process_video_task(ctx: dict, video_url: str, webhook_url: str | None = None) -> dict:
    """ARQ Worker task processing video media and dispatching optional webhook."""
    _validate_task_urls(video_url, webhook_url)

    with tempfile.TemporaryDirectory() as temp_dir:
        # Simulate video chunk extraction and signal analysis inside temp workspace
        await asyncio.sleep(1.0)
        
        result_payload = {
            "api_version": "2026-08",
            "video_id": "vid_demo_123",
            "processing_time_seconds": 1.0,
            "playback_features": {
                "skip_markers": {
                    "intro": {"start": 10.0, "end": 80.0, "confidence_score": 92.5},
                    "outro": {"start": 1200.0, "end": 1260.0, "confidence_score": 89.0},
                },
                "transitions": {"has_post_credits_scene": False, "post_credits_start": None},
            },
            "temp_workspace": temp_dir,
        }

    if webhook_url:
        await _dispatch_webhook(webhook_url, result_payload)

    return result_payload


class WorkerSettings:
    """ARQ Worker configuration settings."""

    functions = [process_video_task]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
