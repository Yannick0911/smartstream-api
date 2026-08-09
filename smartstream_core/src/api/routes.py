"""API Routes - Analysis ingestion and task query endpoints."""

from arq.jobs import Job, JobStatus
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse

from src.api.dependencies import get_current_client
from src.core.security import validate_url_security
from src.models.db_models import Client
from src.models.schemas import SubmitTaskRequest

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
    )

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"task_id": job.job_id, "status": "queued"},
    )


@router.get("/results/{task_id}")
async def get_task_result(task_id: str, request: Request) -> dict:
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

    return {"task_id": task_id, "status": str(job_status.value)}
