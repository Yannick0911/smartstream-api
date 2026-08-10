"""SmartStream API - Main Application Entrypoint.

Provides the FastAPI application instance with Redis pool & PostgreSQL database
lifespan management, router inclusions, and SQLAdmin back-office dashboard.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import sentry_sdk
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI
from sentry_sdk.integrations.fastapi import FastApiIntegration

from src.api.admin import setup_admin
from src.api.exceptions import setup_exception_handlers
from src.api.routes import router as api_router
from src.core.config import settings
from src.core.database import Base
from src.core.database import engine as db_engine

if settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.environment,
        traces_sample_rate=1.0,
        integrations=[FastApiIntegration()],
    )



@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle resources."""
    if getattr(app.state, "redis_pool", None) is None:
        try:
            app.state.redis_pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        except Exception:
            app.state.redis_pool = None

    try:
        async with db_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception:
        pass

    yield

    pool = getattr(app.state, "redis_pool", None)
    if pool is not None and hasattr(pool, "close") and callable(pool.close):
        try:
            await pool.close()
        except Exception:
            pass


app = FastAPI(
    title=settings.api_title,
    description="High-Performance B2B Micro-SaaS for Video Analysis (Skip Intro/Outro)",
    version=settings.api_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.include_router(api_router)
setup_admin(app, db_engine)
setup_exception_handlers(app)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok", "service": "smartstream-core", "version": settings.api_version}
