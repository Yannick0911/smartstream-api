"""Unit tests for Audio and Vision Engine algorithms using Mocks."""

from unittest.mock import MagicMock, patch

import numpy as np

from src.services.audio_engine import detect_intro, extract_audio
from src.services.vision_engine import (
    calculate_cut_density,
    detect_outro_and_post_credits,
    find_candidate_blocks,
)


def test_extract_audio_success():
    """Verify extract_audio calls FFmpeg with correct arguments."""
    with patch("os.path.exists", return_value=True), patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        result = extract_audio("fake_input.mp4", "fake_output.wav")

        assert result is True
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert "ffmpeg" in cmd
        assert "fake_input.mp4" in cmd
        assert "fake_output.wav" in cmd


def test_detect_intro_cold_start():
    """Verify detect_intro handles cold start when previous episode is missing."""
    res = detect_intro("current_ep.wav", previous_episode_wav=None)
    assert res == {"start": 0.0, "end": 0.0, "confidence_score": 0.0}


@patch("os.path.exists", return_value=True)
@patch("librosa.load")
def test_detect_intro_success(mock_load, mock_exists):
    """Verify detect_intro calculates cross-correlation from spectrograms."""
    sr = 16000
    dummy_signal = np.sin(np.linspace(0, 100, sr * 10))
    mock_load.side_effect = [(dummy_signal, sr), (dummy_signal, sr)]

    res = detect_intro("current_ep.wav", "previous_ep.wav")
    assert "start" in res
    assert "end" in res
    assert "confidence_score" in res
    assert res["confidence_score"] >= 0.0


@patch("cv2.VideoCapture")
@patch("easyocr.Reader")
def test_detect_outro_and_post_credits(mock_reader_cls, mock_video_capture_cls):
    """Verify detect_outro_and_post_credits processes frames and releases resources."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.side_effect = lambda prop: 25.0 if prop == 5 else 15000.0  # FPS=25, FRAMES=15000 (600s)

    dummy_frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    mock_cap.read.side_effect = [
        (True, dummy_frame),
        (True, dummy_frame),
    ] + [(False, None)] * 20
    mock_video_capture_cls.return_value = mock_cap

    mock_reader = MagicMock()
    mock_reader.readtext.return_value = ["Directed by John Doe"]
    mock_reader_cls.return_value = mock_reader

    res = detect_outro_and_post_credits("fake_video.mp4")

    assert res["end"] == 600.0
    assert "start" in res
    assert "has_post_credits_scene" in res
    assert mock_cap.release.called


@patch("subprocess.run")
def test_find_candidate_blocks(mock_run):
    """Verify find_candidate_blocks parses ffmpeg stderr."""
    mock_res = MagicMock()
    mock_res.stderr = "black_end: 15.0\nsilence_end: 15.0\nblack_end: 45.0"
    mock_run.return_value = mock_res
    
    blocks = find_candidate_blocks("fake.mp4", 60)
    assert len(blocks) == 2
    assert blocks[0] == (0.0, 15.0)
    assert blocks[1] == (15.0, 45.0)

@patch("cv2.VideoCapture")
def test_calculate_cut_density(mock_video_capture_cls):
    """Verify calculate_cut_density compares histograms."""
    mock_cap = MagicMock()
    mock_cap.isOpened.return_value = True
    mock_cap.get.return_value = 5000.0
    
    dummy_frame1 = np.zeros((1080, 1920, 3), dtype=np.uint8)
    dummy_frame2 = np.zeros((1080, 1920, 3), dtype=np.uint8)
    dummy_frame2[:, :, 2] = 255  # Red channel -> completely red
    mock_cap.read.side_effect = [
        (True, dummy_frame1),
        (True, dummy_frame2),
        (False, None)
    ]
    mock_video_capture_cls.return_value = mock_cap
    
    density = calculate_cut_density("fake.mp4", 0.0, 10.0)
    assert density > 0.0
