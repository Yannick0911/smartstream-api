"""Pydantic Schemas - Data Transfer Objects (DTO) & Contractual Specs.

Defines input payload models and output AnalysisResponse matching the exact
contractual JSON structure specified in the SmartStream API framing manifesto.
"""

from pydantic import BaseModel, Field


class SubmitTaskRequest(BaseModel):
    """Payload for submitting a new video analysis task."""

    video_id: str = Field(..., description="Unique video asset identifier.")
    video_url: str = Field(..., description="Publicly accessible HTTP/HTTPS video URL.")
    webhook_url: str | None = Field(
        default=None, description="Optional customer endpoint for asynchronous JSON result delivery."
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



class TimeMarker(BaseModel):
    """Represents precise start/end markers in seconds with a confidence score."""

    start: float = Field(..., ge=0.0, description="Start timestamp in seconds.")
    end: float = Field(..., ge=0.0, description="End timestamp in seconds.")
    confidence_score: float = Field(
        ..., ge=0.0, le=100.0, description="Algorithm confidence score percentage (0-100)."
    )


class SkipMarkers(BaseModel):
    """Container for intro and outro temporal markers."""

    intro: TimeMarker
    outro: TimeMarker


class Transitions(BaseModel):
    """Container for post-credit scene indicators and transition markers."""

    has_post_credits_scene: bool = Field(
        default=False, description="Flag indicating if a post-credit scene was detected."
    )
    post_credits_start: float | None = Field(
        default=None, ge=0.0, description="Timestamp in seconds where the post-credit scene starts."
    )


class PlaybackFeatures(BaseModel):
    """Top-level container for all playback markers and transitions."""

    skip_markers: SkipMarkers
    transitions: Transitions


class AnalysisResponse(BaseModel):
    """Strict contractual JSON response returned by SmartStream API."""

    api_version: str = Field(..., description="API version identifier (YYYY-MM).")
    video_id: str = Field(..., description="Unique video asset identifier.")
    processing_time_seconds: float = Field(..., ge=0.0, description="Total execution time in seconds.")
    playback_features: PlaybackFeatures
