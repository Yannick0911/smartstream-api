"""Public API: client onboarding, job submission and result retrieval."""

import asyncio
import secrets

from arq.jobs import Job, JobStatus
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_current_client
from src.core.config import settings
from src.core.database import get_async_session
from src.core.limiter import api_key_or_ip, limiter
from src.core.queue import deserialize
from src.core.security import hash_api_key, validate_url_security
from src.models.db_models import AnalysisResult, AuditLog, Client
from src.models.schemas import ClientCreateResponse, ClientProfile, SubmitTaskRequest, WebhookUpdateRequest

router = APIRouter(prefix="/api/v1", tags=["Analysis"])

PLAN_QUOTA_HOURS: dict[str, float | None] = {"free": settings.free_quota_hours, "individual": 100.0, "growth": 500.0}


def _quota(client: Client) -> float | None:
    return PLAN_QUOTA_HOURS.get(client.plan)


async def _require_safe(url: str | None, field: str) -> None:
    # DNS resolution blocks, so it runs off the event loop.
    if url and not await asyncio.to_thread(validate_url_security, url):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid or untrusted {field} (SSRF protection).")


def _result_body(row: AnalysisResult) -> dict:
    body = {"task_id": row.task_id, "video_id": row.video_id, "status": row.status}
    if row.status == "completed":
        body["result"] = row.payload
    else:
        body["error"] = row.error
    return body


@router.post("/analyze", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(settings.analyze_rate_limit, key_func=api_key_or_ip)
async def submit_analysis_task(
    request: Request,
    payload: SubmitTaskRequest,
    client: Client = Depends(get_current_client),
    session: AsyncSession = Depends(get_async_session),
) -> dict:
    """Queue a video analysis job; the result is delivered by webhook and kept for polling."""
    quota = _quota(client)
    if quota is not None and client.hours_used >= quota:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Analysis quota exhausted for the current plan.")

    webhook_url = payload.webhook_url or client.webhook_url
    await _require_safe(payload.video_url, "video_url")
    await _require_safe(payload.previous_video_url, "previous_video_url")
    await _require_safe(webhook_url, "webhook_url")

    redis_pool = getattr(request.app.state, "redis_pool", None)
    if redis_pool is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Task queue service is currently unavailable.")

    job = await redis_pool.enqueue_job(
        "process_video_task",
        video_url=payload.video_url,
        video_id=payload.video_id,
        client_id=client.id,
        webhook_url=webhook_url,
        previous_video_url=payload.previous_video_url,
    )
    origin = request.headers.get("origin") or request.headers.get("host") or "unknown"
    session.add(AuditLog(client_id=client.id, video_url=payload.video_url, origin_domain=origin[:255]))
    await session.commit()
    return {"task_id": job.job_id, "status": "queued"}


@router.get("/analyze/{task_id}")
async def check_task_status(
    task_id: str,
    request: Request,
    client: Client = Depends(get_current_client),
    session: AsyncSession = Depends(get_async_session),
) -> dict:
    """Return the durable result when done, otherwise the live queue state (owner only)."""
    row = await session.scalar(
        select(AnalysisResult).where(AnalysisResult.task_id == task_id, AnalysisResult.client_id == client.id)
    )
    if row is not None:
        return _result_body(row)

    redis_pool = getattr(request.app.state, "redis_pool", None)
    if redis_pool is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Task queue service is currently unavailable.")
    job = Job(task_id, redis_pool, _deserializer=deserialize)
    info = await job.info()
    # Unknown and foreign jobs are indistinguishable on purpose (no task-id enumeration).
    if info is None or info.kwargs.get("client_id") != client.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found.")
    job_status = await job.status()
    return {"task_id": task_id, "status": "queued" if job_status == JobStatus.queued else "in_progress"}


@router.get("/videos/{video_id}/markers")
async def get_video_markers(
    video_id: str,
    client: Client = Depends(get_current_client),
    session: AsyncSession = Depends(get_async_session),
) -> dict:
    """Latest markers for a video: what a player backend fetches at playback time."""
    row = await session.scalar(
        select(AnalysisResult)
        .where(
            AnalysisResult.client_id == client.id,
            AnalysisResult.video_id == video_id,
            AnalysisResult.status == "completed",
        )
        .order_by(AnalysisResult.id.desc())
        .limit(1)
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No markers for this video yet.")
    return row.payload


@router.post("/clients/register", status_code=status.HTTP_201_CREATED)
@limiter.limit(settings.register_rate_limit)
async def register_client(request: Request, session: AsyncSession = Depends(get_async_session)) -> ClientCreateResponse:
    """Create an account. The API key and webhook secret are shown once and never again."""
    api_key = f"ss_live_{secrets.token_urlsafe(32)}"
    client = Client(
        api_key_hash=hash_api_key(api_key),
        key_prefix=api_key[:12],
        webhook_secret=secrets.token_urlsafe(32),
    )
    session.add(client)
    await session.commit()
    await session.refresh(client)
    return ClientCreateResponse(api_key=api_key, webhook_secret=client.webhook_secret, client_id=client.id)


@router.get("/clients/me")
async def get_profile(client: Client = Depends(get_current_client)) -> ClientProfile:
    return ClientProfile(
        plan=client.plan,
        hours_used=round(client.hours_used, 3),
        quota_hours=_quota(client),
        webhook_url=client.webhook_url,
        key_prefix=client.key_prefix,
    )


@router.put("/clients/webhook")
async def update_webhook(
    payload: WebhookUpdateRequest,
    client: Client = Depends(get_current_client),
    session: AsyncSession = Depends(get_async_session),
) -> dict:
    """Set the account-level webhook used when a job does not provide its own."""
    await _require_safe(payload.webhook_url, "webhook_url")
    client.webhook_url = payload.webhook_url
    await session.commit()
    return {"status": "success", "webhook_url": client.webhook_url}
