"""Unit tests for Pydantic Schemas and Contractual JSON serialization."""

import pytest
from pydantic import ValidationError
from src.models.schemas import (
    AnalysisResponse,
    PlaybackFeatures,
    SkipMarkers,
    SubmitTaskRequest,
    TimeMarker,
    Transitions,
)


def test_submit_task_request_valid():
    """Verify valid SubmitTaskRequest instances."""
    req = SubmitTaskRequest(video_id="vid_123", video_url="https://example.com/video.mp4")
    assert req.video_id == "vid_123"
    assert req.video_url == "https://example.com/video.mp4"
    assert req.webhook_url is None

    req_with_webhook = SubmitTaskRequest(
        video_id="vid_123",
        video_url="https://example.com/video.mp4",
        webhook_url="https://client.com/webhook",
    )
    assert req_with_webhook.webhook_url == "https://client.com/webhook"



def test_analysis_response_contract_serialization():
    """Verify complete contractual AnalysisResponse structure and serialization."""
    payload = {
        "api_version": "2026-08",
        "video_id": "vid_123456",
        "processing_time_seconds": 14.25,
        "playback_features": {
            "skip_markers": {
                "intro": {"start": 12.0, "end": 85.5, "confidence_score": 95.0},
                "outro": {"start": 1320.0, "end": 1380.0, "confidence_score": 88.5},
            },
            "transitions": {
                "has_post_credits_scene": True,
                "post_credits_start": 1360.0,
            },
        },
    }

    response = AnalysisResponse(**payload)
    assert response.api_version == "2026-08"
    assert response.video_id == "vid_123456"
    assert response.processing_time_seconds == 14.25
    assert response.playback_features.skip_markers.intro.start == 12.0
    assert response.playback_features.skip_markers.intro.confidence_score == 95.0
    assert response.playback_features.transitions.has_post_credits_scene is True
    assert response.playback_features.transitions.post_credits_start == 1360.0

    # Ensure serialized dict strictly preserves key structure
    res_dict = response.model_dump()
    assert res_dict["playback_features"]["skip_markers"]["intro"]["end"] == 85.5


def test_time_marker_validation_failures():
    """Verify type hints and validation rules on TimeMarker."""
    # Negative start value should fail
    with pytest.raises(ValidationError):
        TimeMarker(start=-5.0, end=10.0, confidence_score=90.0)

    # Confidence score exceeding 100 should fail
    with pytest.raises(ValidationError):
        TimeMarker(start=0.0, end=10.0, confidence_score=105.0)

    # Invalid string type for start should fail
    with pytest.raises(ValidationError):
        TimeMarker(start="not_a_number", end=10.0, confidence_score=90.0)  # type: ignore
