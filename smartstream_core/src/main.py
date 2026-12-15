"""SmartStream API - application entrypoint (schema is managed by Alembic, not at startup)."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import sentry_sdk
from arq import create_pool
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from src.api.admin import setup_admin
from src.api.exceptions import setup_exception_handlers
from src.api.routes import router as api_router
from src.core.config import settings
from src.core.database import engine as db_engine
from src.core.limiter import limiter
from src.core.queue import deserialize, redis_settings, serialize

logger = logging.getLogger(__name__)

if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment, traces_sample_rate=0.1)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Open the queue pool; a missing Redis degrades to 503 on job routes instead of a crash loop."""
    if getattr(app.state, "redis_pool", None) is None:
        try:
            app.state.redis_pool = await create_pool(
                redis_settings, job_serializer=serialize, job_deserializer=deserialize
            )
        except (OSError, ConnectionError) as exc:
            logger.error("Redis unavailable, job routes will answer 503: %s", exc)
            app.state.redis_pool = None
    yield
    if app.state.redis_pool is not None:
        await app.state.redis_pool.aclose()
    await db_engine.dispose()


app = FastAPI(
    title=settings.api_title,
    description="B2B video analysis API: intro and credits skip markers.",
    version=settings.api_version,
    lifespan=lifespan,
)
app.include_router(api_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-API-Key"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
setup_admin(app, db_engine)
setup_exception_handlers(app)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "smartstream-core", "version": settings.api_version}
