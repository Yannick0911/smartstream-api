"""SQLAdmin back-office, mounted only when a strong ADMIN_PASSWORD is configured."""

import hmac

from fastapi import FastAPI, Request
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware

from src.core.config import settings
from src.models.db_models import AnalysisResult, AuditLog, Client, TimemarkOverride


class ClientAdmin(ModelView, model=Client):
    column_list = [Client.id, Client.key_prefix, Client.plan, Client.hours_used, Client.is_active, Client.created_at]
    column_details_exclude_list = [Client.api_key_hash, Client.webhook_secret]
    form_columns = [Client.plan, Client.is_active, Client.hours_used]
    can_create = False  # accounts are created through /clients/register so the key is shown once
    icon = "fa-solid fa-users"


class AuditLogAdmin(ModelView, model=AuditLog):
    column_list = [AuditLog.id, AuditLog.client_id, AuditLog.video_url, AuditLog.origin_domain, AuditLog.timestamp]
    can_create = can_edit = can_delete = False
    icon = "fa-solid fa-clock-rotate-left"


class AnalysisResultAdmin(ModelView, model=AnalysisResult):
    column_list = [
        AnalysisResult.id,
        AnalysisResult.client_id,
        AnalysisResult.video_id,
        AnalysisResult.status,
        AnalysisResult.created_at,
    ]
    can_create = can_edit = False
    icon = "fa-solid fa-film"


class TimemarkOverrideAdmin(ModelView, model=TimemarkOverride):
    column_list = [
        TimemarkOverride.client_id,
        TimemarkOverride.video_id,
        TimemarkOverride.intro_start,
        TimemarkOverride.intro_end,
        TimemarkOverride.outro_start,
        TimemarkOverride.outro_end,
    ]
    icon = "fa-solid fa-sliders"


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        if settings.admin_password is None:
            return False
        password = str((await request.form()).get("password", ""))
        if not hmac.compare_digest(password.encode(), settings.admin_password.get_secret_value().encode()):
            return False
        request.session.update({"admin": True})
        return True

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return request.session.get("admin") is True


def setup_admin(app: FastAPI, engine: AsyncEngine) -> Admin | None:
    if settings.admin_password is None:
        return None
    secret = settings.session_secret.get_secret_value()
    auth = AdminAuth(secret_key=secret)
    # Replace sqladmin's default session cookie with a hardened one.
    auth.middlewares = [
        Middleware(
            SessionMiddleware,
            secret_key=secret,
            https_only=settings.environment == "production",
            same_site="strict",
            max_age=8 * 3600,
        )
    ]
    admin = Admin(app, engine, authentication_backend=auth)
    for view in (ClientAdmin, AnalysisResultAdmin, AuditLogAdmin, TimemarkOverrideAdmin):
        admin.add_view(view)
    return admin
