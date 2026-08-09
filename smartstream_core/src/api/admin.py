"""SQLAdmin Back-Office Dashboard Configuration.

Provides administrative views for client accounts, audit logs, and timemark
overrides zero-code management.
"""

from fastapi import FastAPI
from sqladmin import Admin, ModelView
from sqlalchemy.ext.asyncio import AsyncEngine

from src.models.db_models import AuditLog, Client, TimemarkOverride


class ClientAdmin(ModelView, model=Client):
    """Admin view for managing Client API accounts."""

    column_list = [Client.id, Client.api_key, Client.is_active, Client.plan]
    icon = "fa-solid fa-users"


class AuditLogAdmin(ModelView, model=AuditLog):
    """Admin view for inspecting API usage audit logs (Read-only)."""

    column_list = [
        AuditLog.id,
        AuditLog.client_id,
        AuditLog.video_url,
        AuditLog.origin_domain,
        AuditLog.timestamp,
    ]
    can_create = False
    can_edit = False
    can_delete = False
    icon = "fa-solid fa-clock-rotate-left"


class TimemarkOverrideAdmin(ModelView, model=TimemarkOverride):
    """Admin view for overriding video intro/outro timemarks."""

    column_list = [
        TimemarkOverride.id,
        TimemarkOverride.video_id,
        TimemarkOverride.intro_start,
        TimemarkOverride.intro_end,
        TimemarkOverride.outro_start,
        TimemarkOverride.outro_end,
    ]
    icon = "fa-solid fa-sliders"


def setup_admin(app: FastAPI, engine: AsyncEngine) -> Admin:
    """Instantiate and configure SQLAdmin dashboard on FastAPI application."""
    admin = Admin(app, engine)
    admin.add_view(ClientAdmin)
    admin.add_view(AuditLogAdmin)
    admin.add_view(TimemarkOverrideAdmin)
    return admin
