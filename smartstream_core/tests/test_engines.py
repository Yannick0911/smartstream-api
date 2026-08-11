"""Unit tests for Audio and Vision Engine algorithms using Mocks."""

from unittest.mock import MagicMock, patch
import numpy as np

from src.services.audio_engine import detect_intro, generate_audio_fingerprint, smith_waterman
from src.services.vision_engine import (
    extract_phash_sequence,
    find_exact_cut,
    detect_post_credits_bimodal,
    detect_outro_and_post_credits,
)


@patch("subprocess.run")
def test_generate_audio_fingerprint(mock_run):
    """Verify fpcalc fingerprint generation and subprocess security."""
    mock_res = MagicMock()
    mock_res.stdout = "FINGERPRINT=10,20,30\n"
    mock_run.return_value = mock_res

    res = generate_audio_fingerprint("http://test.com/vid.m3u8")
    assert res == [10, 20, 30]
    
    mock_run.assert_called_once()
    cmd = mock_run.call_args[0][0]
    assert cmd[0].endswith("fpcalc")
    # Ensure shell=False is used
    assert mock_run.call_args[1].get("shell") is False


def test_smith_waterman():
    """Verify local sequence alignment."""
    seq1 = [10, 20, 30, 40, 50]
    seq2 = [10, 20, 30, 40, 50]
    start, end, conf = smith_waterman(seq1, seq2)
    assert end > start
    assert conf > 0.0


@patch("subprocess.Popen")
def test_extract_phash_sequence(mock_popen):
    """Verify pHash extraction via secure FFmpeg subprocess."""
    mock_proc = MagicMock()
    mock_proc.stdout.read.return_value = b"" # empty stream
    mock_proc.poll.return_value = 0
    mock_popen.return_value = mock_proc

    res = extract_phash_sequence("http://test.com/vid.m3u8", 0.0, 10.0)
    assert isinstance(res, list)
    
    mock_popen.assert_called_once()
    assert mock_popen.call_args[1].get("shell") is False


@patch("subprocess.Popen")
def test_find_exact_cut(mock_popen):
    """Verify absdiff cutoff function."""
    mock_proc = MagicMock()
    mock_proc.stdout.read.return_value = b""
    mock_proc.poll.return_value = 0
    mock_popen.return_value = mock_proc

    res = find_exact_cut("http://test.com/vid.m3u8", 10.0)
    assert res == 10.0


def test_detect_outro_and_post_credits_mock():
    """Verify mock entry point."""
    res = detect_outro_and_post_credits("fake.mp4")
    assert "start" in res
    assert "has_post_credits_scene" in res
