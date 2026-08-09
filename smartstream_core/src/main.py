"""SmartStream API - Main Application Entrypoint.

Provides the FastAPI application instance, router inclusions, and extension hooks
for rate limiting (SlowAPI) and SQLAdmin back-office dashboard.
"""

from fastapi import FastAPI

# ==============================================================================
# RATE LIMITER CONFIGURATION (SlowAPI Placeholder)
# ==============================================================================
# from slowapi import Limiter, _rate_limit_exceeded_handler
# from slowapi.util import get_remote_address
# from slowapi.errors import RateLimitExceeded
#
# limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="SmartStream API Core",
    description="High-Performance B2B Micro-SaaS for Video Analysis (Skip Intro/Outro)",
    version="7.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# app.state.limiter = limiter
# app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ==============================================================================
# SQLADMIN BACK-OFFICE PLACEHOLDER
# ==============================================================================
# from sqladmin import Admin
# admin = Admin(app, engine=...)


@app.get("/health", tags=["System"])
async def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok", "service": "smartstream-core", "version": "7.0.0"}
