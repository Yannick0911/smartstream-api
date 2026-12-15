"""Pydantic request and response contracts."""

from pydantic import BaseModel, Field

_URL = Field(min_length=1, max_length=2048)


class SubmitTaskRequest(BaseModel):
    """Payload for submitting a new video analysis task."""

    video_id: str = Field(..., min_length=1, max_length=255, pattern=r"^[\w.:-]+$")
    video_url: str = _URL
    webhook_url: str | None = Field(default=None, max_length=2048, description="Overrides the account webhook.")
    previous_video_url: str | None = Field(
        default=None, max_length=2048, description="Previous episode, enables audio intro alignment."
    )


class ClientCreateResponse(BaseModel):
    """Secrets are returned exactly once, at creation."""

    api_key: str
    webhook_secret: str
    client_id: int


class ClientProfile(BaseModel):
    plan: str
    hours_used: float
    quota_hours: float | None
    webhook_url: str | None
    key_prefix: str


class WebhookUpdateRequest(BaseModel):
    webhook_url: str = _URL


class TimestampMarker(BaseModel):
    """Represents a precise marker with availability and label."""

    available: bool
    start: float = Field(..., ge=0.0)
    end: float = Field(..., ge=0.0)
    label: str


class TimestampsContainer(BaseModel):
    skip_intro: TimestampMarker
    skip_credits: TimestampMarker
    post_credits_scene: TimestampMarker


class AnalysisResponse(BaseModel):
    """Contractual marker payload consumed by players."""

    video_id: str
    duration_seconds: float = Field(..., ge=0.0)
    timestamps: TimestampsContainer
    next_episode_trigger: float = Field(..., ge=0.0)
