"""Synthetic-stream unit tests for the ensemble outro detector.

Every test drives the engine through a mocked FFmpeg byte stream, so the
detectors are proven mathematically without shipping any video fixture.
"""

import subprocess
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from src.services.vision_engine import (
    CUT_FPS,
    CUT_FRAME_PIXELS,
    CUT_HEIGHT,
    CUT_WIDTH,
    SCROLL_MIN_SECONDS,
    WindowFeatures,
    _detect_cut_timestamps,
    _longest_rhythmic_run_start,
    find_exact_cut,
    resolve_outro_window,
)

FRAME_BYTES = CUT_WIDTH * CUT_HEIGHT * 3
SHOT_BACKGROUND = 64
SCROLL_BAND_ROWS = 8


class SyntheticPipe:
    """Serves synthetic frames lazily, mimicking an FFmpeg image2pipe stdout."""

    def __init__(self, frames: Iterator[bytes]) -> None:
        self._frames = frames
        self.read_sizes: list[int] = []
        self.largest_chunk = 0

    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        chunk = next(self._frames, b"")
        self.largest_chunk = max(self.largest_chunk, len(chunk))
        return chunk


def _patterned_frame(value: int, changed_fraction: float = 0.70) -> bytes:
    """Frame whose leading fraction of pixels carries `value` over a fixed background."""
    frame = np.full((CUT_FRAME_PIXELS, 3), SHOT_BACKGROUND, dtype=np.uint8)
    frame[: int(CUT_FRAME_PIXELS * changed_fraction)] = value
    return frame.tobytes()


def _black_frame() -> bytes:
    """Fully black frame, the saturating 100 percent transition."""
    return np.zeros((CUT_FRAME_PIXELS, 3), dtype=np.uint8).tobytes()


def _scroll_frame(offset: int) -> bytes:
    """Black frame carrying a bright text band cyclically shifted by one row per step.

    np.roll keeps the band exactly SCROLL_BAND_ROWS tall even as it straddles the
    frame boundary, so both luminance and inter-frame motion stay strictly constant.
    """
    column = np.zeros(CUT_HEIGHT, dtype=np.uint8)
    column[:SCROLL_BAND_ROWS] = 255
    column = np.roll(column, offset)
    frame = np.repeat(column[:, None], CUT_WIDTH, axis=1)
    return np.repeat(frame[:, :, None], 3, axis=2).tobytes()


def _montage_stream(cut_frames: set[int], total: int, blackout_at: int) -> Iterator[bytes]:
    """Yield a bright montage that hard-cuts at the given frame indices."""
    shot = 0
    for index in range(total):
        if index in cut_frames:
            shot += 1
        yield _black_frame() if index >= blackout_at else _patterned_frame(200 if shot % 2 == 0 else 110)


def _scroll_stream(bright_frames: int, scroll_frames: int) -> Iterator[bytes]:
    """Yield a bright scene followed by a sustained dark credit scroll."""
    for _ in range(bright_frames):
        yield _patterned_frame(200)
    for offset in range(scroll_frames):
        yield _scroll_frame(offset)


def _mock_process(frames: Iterator[bytes], wait_times_out: bool = False) -> tuple[MagicMock, SyntheticPipe]:
    """Build a Popen double whose stdout streams the supplied frames."""
    pipe = SyntheticPipe(frames)
    proc = MagicMock()
    proc.stdout = pipe
    proc.poll.return_value = None if wait_times_out else 0

    def _wait(timeout: float | None = None) -> int:
        # Real FFmpeg only times out on the bounded wait; the reaping wait after
        # kill() always returns, so the double must not raise there either.
        if wait_times_out and timeout is not None:
            raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=timeout)
        return 0

    proc.wait.side_effect = _wait
    return proc, pipe


def test_rhythmic_regime_locks_onto_montage_onset():
    """Anime regime: the beat-cut burst wins over story cuts and the final blackout."""
    window_start = 600.0
    story_cuts = {24, 84, 144}
    burst_cuts = {240 + 24 * step for step in range(12)}
    proc, _ = _mock_process(_montage_stream(story_cuts | burst_cuts, total=660, blackout_at=600))

    with patch("subprocess.Popen", return_value=proc):
        res = find_exact_cut("http://test.local/anime.mp4", window_start, 27.5)

    assert res == pytest.approx(window_start + 240 / CUT_FPS, abs=1 / CUT_FPS)


def test_scroll_regime_locks_onto_dark_crawl_onset():
    """Live-action regime: a sustained dark low-motion crawl is detected with zero cuts."""
    window_start = 1500.0
    bright = int(3 * CUT_FPS)
    scroll = int((SCROLL_MIN_SECONDS + 2.0) * CUT_FPS)
    proc, _ = _mock_process(_scroll_stream(bright, scroll))

    with patch("subprocess.Popen", return_value=proc):
        res = find_exact_cut("http://test.local/movie.mp4", window_start, 13.0)

    # The crawl only qualifies once the bright-to-black transition frame is behind us.
    assert res == pytest.approx(window_start + (bright + 1) / CUT_FPS, abs=1 / CUT_FPS)


def test_scroll_regime_ignores_short_dark_shot():
    """A brief dark shot must not be promoted to a credit roll."""
    window_start = 300.0
    proc, _ = _mock_process(_scroll_stream(int(3 * CUT_FPS), int(2.0 * CUT_FPS)))

    with patch("subprocess.Popen", return_value=proc):
        res = find_exact_cut("http://test.local/dark_scene.mp4", window_start, 5.0)

    assert res == window_start


def test_stream_is_consumed_frame_by_frame():
    """RAM safety: the pipe is drained one frame at a time, never in bulk."""
    total = 240
    proc, pipe = _mock_process(_montage_stream({120}, total=total, blackout_at=total))

    with patch("subprocess.Popen", return_value=proc):
        find_exact_cut("http://test.local/ram.mp4", 0.0, 10.0)

    assert set(pipe.read_sizes) == {FRAME_BYTES}
    assert len(pipe.read_sizes) == total + 1
    assert pipe.largest_chunk == FRAME_BYTES


def test_subprocess_timeout_is_contained_and_process_killed():
    """A hung FFmpeg degrades to the unrefined marker and leaves no zombie."""
    proc, _ = _mock_process(_montage_stream({50}, total=120, blackout_at=120), wait_times_out=True)

    with patch("subprocess.Popen", return_value=proc):
        res = find_exact_cut("http://test.local/hung.mp4", 900.0, 5.0)

    assert issubclass(subprocess.TimeoutExpired, subprocess.SubprocessError)
    assert res == 900.0
    proc.kill.assert_called_once()


def test_popen_never_uses_a_shell():
    """Command injection guard: FFmpeg is always spawned with shell=False."""
    proc, _ = _mock_process(_montage_stream(set(), total=48, blackout_at=48))

    with patch("subprocess.Popen", return_value=proc) as mock_popen:
        find_exact_cut("http://test.local/shell.mp4", 0.0, 2.0)

    assert mock_popen.call_args[1]["shell"] is False
    assert isinstance(mock_popen.call_args[0][0], list)


def test_resolve_outro_window_scales_with_runtime():
    """Long formats roll longer credits, so the scanned tail widens with duration."""
    assert resolve_outro_window(680.0) == (620.0, 60.0)
    assert resolve_outro_window(1800.0) == (1680.0, 120.0)
    assert resolve_outro_window(3600.0) == (3420.0, 180.0)


def test_resolve_outro_window_clamps_to_short_media():
    """A clip shorter than the window is scanned end to end, never from a negative offset."""
    assert resolve_outro_window(25.0) == (0.0, 25.0)


def _build_outro_scores(cut_times: list[float], window_start: float, span: float) -> list[float]:
    """Synthesize a diff-score profile holding still frames except at cut_times."""
    scores = [0.0] * int(span * CUT_FPS)
    for moment in cut_times:
        scores[round((moment - window_start) * CUT_FPS) - 1] = 0.70 * CUT_FRAME_PIXELS
    return scores


def test_detect_cut_timestamps_survives_zero_median():
    """Cuts are still found on animation where over half the frames are identical."""
    window_start = 100.0
    scores = _build_outro_scores([104.0, 108.0], window_start, 20.0)

    cuts = _detect_cut_timestamps(scores, window_start)

    assert [round(c, 2) for c in cuts] == [104.0, 108.0]


def test_longest_rhythmic_run_ignores_story_cuts_and_final_blackout():
    """The credits burst wins over earlier story cuts and the terminal fade."""
    story = [622.7, 623.6, 626.5, 627.3, 632.8, 633.6, 637.0]
    credits = [649.8 + 0.8 * step for step in range(20)]
    blackout = [674.8, 675.3, 675.9]

    assert _longest_rhythmic_run_start(story + credits + blackout) == 649.8


def test_longest_rhythmic_run_requires_sustained_burst():
    """Isolated cuts yield no marker rather than a spurious one."""
    assert _longest_rhythmic_run_start([610.0, 625.0, 640.0]) is None
    assert _longest_rhythmic_run_start([]) is None


def test_find_exact_cut_selects_burst_onset_not_global_maximum():
    """The full selection path rejects the saturating fade-to-black peak."""
    window_start = 620.0
    cut_times = [623.4, 627.8, 633.5] + [649.8 + 0.8 * step for step in range(20)]
    scores = _build_outro_scores(cut_times, window_start, 60.0)
    scores[round((674.8 - window_start) * CUT_FPS) - 1] = float(CUT_FRAME_PIXELS)
    features = WindowFeatures(scores, [159.0] * (len(scores) + 1))

    with patch("src.services.vision_engine._stream_window_features", return_value=features):
        res = find_exact_cut("http://test.com/vid.mp4", window_start, 60.0)

    # The marker is quantized onto the frame grid, so tolerate one frame period.
    assert res == pytest.approx(649.8, abs=1 / CUT_FPS)
