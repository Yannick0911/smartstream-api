"""SmartStream API - Main Application Entrypoint.

Provides the FastAPI application instance with Redis pool lifespan management
and router inclusions.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI
from src.api.routes import router as api_router
from src.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle resources."""
    try:
        app.state.redis_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    except Exception:
        # Fallback to None if Redis is unreachable during local test suites
        app.state.redis_pool = None

    yield

    if getattr(app.state, "redis_pool", None) is not None:
        await app.state.redis_pool.close()


app = FastAPI(
    title=settings.api_title,
    description="High-Performance B2B Micro-SaaS for Video Analysis (Skip Intro/Outro)",
    version=settings.api_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.include_router(api_router)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok", "service": "smartstream-core", "version": settings.api_version}
