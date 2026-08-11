"""SQLAlchemy Database Models for Clients, Audit Logs, and Timemark Overrides."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base


class Client(Base):
    """Client account model managing API keys, active status, and subscription plans."""

    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    api_key: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    plan: Mapped[str] = mapped_column(String(50), default="free", nullable=False)
    hours_used: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    webhook_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)

    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="client")


class AuditLog(Base):
    """Audit log model recording API invocation metadata per client."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(Integer, ForeignKey("clients.id"), nullable=False)
    video_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    origin_domain: Mapped[str] = mapped_column(String(255), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    client: Mapped["Client"] = relationship("Client", back_populates="audit_logs")


class TimemarkOverride(Base):
    """Manual timemark override model for instant administrative support adjustments."""

    __tablename__ = "timemark_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    intro_start: Mapped[float] = mapped_column(Float, nullable=False)
    intro_end: Mapped[float] = mapped_column(Float, nullable=False)
    outro_start: Mapped[float] = mapped_column(Float, nullable=False)
    outro_end: Mapped[float] = mapped_column(Float, nullable=False)


class AudioFingerprint(Base):
    """Global hash database for Anti-Cold-Start and Data Poisoning prevention."""

    __tablename__ = "audio_fingerprints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    series_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    hash_data: Mapped[str] = mapped_column(String, nullable=False)  # JSON or comma-separated
    trust_score: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
