"""Pydantic Schemas - Data Transfer Objects (DTO) & Contractual Specs.

Defines input payload models and output AnalysisResponse matching the exact
contractual JSON structure specified in the SmartStream API Netflix-like manifesto.
"""

from pydantic import BaseModel, Field


class SubmitTaskRequest(BaseModel):
    """Payload for submitting a new video analysis task."""

    video_id: str = Field(..., description="Unique video asset identifier.")
    video_url: str = Field(..., description="Publicly accessible HTTP/HTTPS video URL.")
    webhook_url: str | None = Field(
        default=None, description="Optional customer endpoint for asynchronous JSON result delivery."
    )
    previous_video_url: str | None = Field(
        default=None, description="Optional previous episode URL for cold-start audio fingerprinting."
    )


class ClientCreateResponse(BaseModel):
    """Response returned upon successful client API key generation."""

    api_key: str = Field(..., description="The generated secret API key.")
    client_id: int = Field(..., description="The unique ID of the client.")


class WebhookUpdateRequest(BaseModel):
    """Payload to update the webhook URL for the current client."""

    webhook_url: str = Field(..., description="The new webhook URL.")


class CheckoutRequest(BaseModel):
    """Payload to request a payment checkout session."""

    plan_id: str = Field(..., description="The ID of the plan (e.g., 'individual', 'growth').")


class TimestampMarker(BaseModel):
    """Represents a precise marker with availability and label."""

    available: bool = Field(..., description="Is this marker available?")
    start: float = Field(..., ge=0.0, description="Start timestamp in seconds.")
    end: float = Field(..., ge=0.0, description="End timestamp in seconds.")
    label: str = Field(..., description="UI label for the marker.")


class TimestampsContainer(BaseModel):
    """Container for intro, credits, and post-credits temporal markers."""

    skip_intro: TimestampMarker
    skip_credits: TimestampMarker
    post_credits_scene: TimestampMarker


class AnalysisResponse(BaseModel):
    """Strict contractual JSON response returned by SmartStream API (Netflix-like)."""

    video_id: str = Field(..., description="Unique video asset identifier.")
    duration_seconds: float = Field(..., ge=0.0, description="Total video duration in seconds.")
    timestamps: TimestampsContainer
    next_episode_trigger: float = Field(..., ge=0.0, description="Trigger for next episode countdown.")
