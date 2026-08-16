"""API Routes - Analysis ingestion and task query endpoints."""

import secrets

from arq.jobs import Job, JobStatus
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dependencies import get_current_client
from src.core.database import get_async_session
from src.core.limiter import limiter
from src.core.security import validate_url_security
from src.models.db_models import Client
from src.models.schemas import (
    CheckoutRequest,
    ClientCreateResponse,
    SubmitTaskRequest,
    WebhookUpdateRequest,
)

router = APIRouter(prefix="/api/v1", tags=["Analysis"])


@router.post("/analyze", status_code=status.HTTP_202_ACCEPTED)
async def submit_analysis_task(
    payload: SubmitTaskRequest,
    request: Request,
    client: Client = Depends(get_current_client),
) -> JSONResponse:
    """Submit a video analysis job to the async worker queue."""
    if not validate_url_security(payload.video_url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or untrusted video URL (SSRF violation).",
        )

    if payload.webhook_url and not validate_url_security(payload.webhook_url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or untrusted webhook URL (SSRF violation).",
        )

    redis_pool = getattr(request.app.state, "redis_pool", None)
    if not redis_pool:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Task queue service is currently unavailable.",
        )

    job = await redis_pool.enqueue_job(
        "process_video_task",
        video_url=payload.video_url,
        video_id=payload.video_id,
        webhook_url=payload.webhook_url,
        client_id=client.id,
        previous_video_url=payload.previous_video_url,
    )

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"task_id": job.job_id, "status": "queued"},
    )


@router.get("/analyze/{task_id}")
async def check_task_status(
    task_id: str, 
    request: Request,
    client: Client = Depends(get_current_client),
) -> dict:
    """Query the status or result of a submitted video analysis job."""
    redis_pool = getattr(request.app.state, "redis_pool", None)
    if not redis_pool:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Task queue service is currently unavailable.",
        )

    job = Job(job_id=task_id, redis=redis_pool)
    job_status = await job.status()

    if job_status == JobStatus.complete:
        job_result = await job.result()
        return {"task_id": task_id, "status": "completed", "result": job_result}

    return {"status": "in_progress"}


@router.post("/clients/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("3/hour")
async def register_client(
    request: Request,
    session: AsyncSession = Depends(get_async_session),
) -> ClientCreateResponse:
    """Register a new client and generate an API key (rate-limited to prevent quota abuse)."""
    api_key = f"sk_prod_{secrets.token_urlsafe(32)}"
    new_client = Client(api_key=api_key)
    session.add(new_client)
    await session.commit()
    await session.refresh(new_client)

    return ClientCreateResponse(api_key=new_client.api_key, client_id=new_client.id)


@router.put("/clients/webhook")
async def update_webhook(
    payload: WebhookUpdateRequest,
    client: Client = Depends(get_current_client),
    session: AsyncSession = Depends(get_async_session),
) -> dict:
    """Update the authenticated client's webhook URL."""
    if not validate_url_security(payload.webhook_url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or untrusted webhook URL (SSRF violation).",
        )
    client.webhook_url = payload.webhook_url
    session.add(client)
    await session.commit()
    return {"status": "success", "webhook_url": client.webhook_url}


@router.post("/billing/checkout")
async def create_checkout_session(
    payload: CheckoutRequest,
    client: Client = Depends(get_current_client),
) -> dict:
    """Mock an external checkout session generation (Stripe/Paystack)."""
    mock_transaction_id = secrets.token_urlsafe(16)
    return {
        "checkout_url": f"https://checkout.paystack.com/{mock_transaction_id}"
    }
