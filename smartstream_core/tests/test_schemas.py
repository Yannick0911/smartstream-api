"""Unit tests for Pydantic Schemas and Contractual JSON serialization."""

import pytest
from pydantic import ValidationError

from src.models.schemas import (
    AnalysisResponse,
    SubmitTaskRequest,
    TimestampMarker,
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
    """Verify complete contractual AnalysisResponse structure (Netflix style)."""
    payload = {
        "video_id": "vid_123456",
        "duration_seconds": 1440.0,
        "timestamps": {
            "skip_intro": {
                "available": True,
                "start": 12.0,
                "end": 85.5,
                "label": "Passer l'intro"
            },
            "skip_credits": {
                "available": True,
                "start": 1320.0,
                "end": 1380.0,
                "label": "Passer le générique"
            },
            "post_credits_scene": {
                "available": True,
                "start": 1380.0,
                "end": 1440.0,
                "label": "Scène additionnelle"
            }
        },
        "next_episode_trigger": 1325.0
    }

    response = AnalysisResponse(**payload)
    assert response.video_id == "vid_123456"
    assert response.duration_seconds == 1440.0
    assert response.timestamps.skip_intro.start == 12.0
    assert response.timestamps.skip_intro.label == "Passer l'intro"
    assert response.timestamps.post_credits_scene.available is True
    assert response.next_episode_trigger == 1325.0

    res_dict = response.model_dump()
    assert res_dict["timestamps"]["skip_intro"]["end"] == 85.5


def test_timestamp_marker_validation_failures():
    """Verify type hints and validation rules on TimestampMarker."""
    # Negative start value should fail
    with pytest.raises(ValidationError):
        TimestampMarker(available=True, start=-5.0, end=10.0, label="Test")

    # Invalid string type for start should fail
    with pytest.raises(ValidationError):
        TimestampMarker(available=True, start="not_a_number", end=10.0, label="Test")  # type: ignore
