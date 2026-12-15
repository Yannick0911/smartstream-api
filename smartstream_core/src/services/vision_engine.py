"""Vision Processing Engine using ImageHash (pHash DCT) and Bimodal Energy.

Provides DevSecOps-compliant subprocess execution for FFmpeg and implements an
ensemble outro detector covering the two credit regimes observed in production:
rhythmic montages (animation, action) and slow scrolls over black (live action).
"""

import subprocess
from typing import NamedTuple

import cv2
import imagehash
import numpy as np
from PIL import Image

CUT_FPS = 24.0
CUT_WIDTH = 320
CUT_HEIGHT = 180
CUT_FRAME_PIXELS = CUT_WIDTH * CUT_HEIGHT

# A shot change is an outlier relative to the local motion baseline, floored by
# an absolute share of the frame: animation holds identical frames (median diff
# is 0 on cartoon content), which would otherwise collapse the statistical
# threshold down onto compression noise.
CUT_Z_THRESHOLD = 3.0
CUT_MIN_FRAME_FRACTION = 0.20
CUT_MERGE_SECONDS = 0.30

# Regime A. End-credit montages are cut on the musical beat (~0.7-1.3s per shot
# on the validated corpus). Story scenes and the terminal fade-to-black only
# produce short isolated bursts, so the longest regular run isolates the credits.
RHYTHM_MAX_GAP_SECONDS = 1.5
RHYTHM_MIN_CUTS = 4

# Regime B. Live-action credits scroll over black: luminance collapses and stays
# down, while the crawling text keeps inter-frame motion small but non-zero.
# The sustain requirement is what separates a credit roll from a dark shot.
SCROLL_MAX_LUMINANCE = 40.0
SCROLL_MAX_DIFF_FRACTION = 0.05
SCROLL_MIN_SECONDS = 8.0
SCROLL_BASELINE_SECONDS = 3.0
SCROLL_LUMA_DROP_FACTOR = 2.0

# Credit length scales with production size, so the scanned tail scales with the
# runtime instead of being pinned to a single 60s guess.
OUTRO_WINDOW_SHORT = 60.0
OUTRO_WINDOW_MEDIUM = 120.0
OUTRO_WINDOW_LONG = 180.0
MEDIUM_FORM_SECONDS = 1200.0
LONG_FORM_SECONDS = 2400.0

POST_CREDITS_LUMA_JUMP = 20.0
POST_CREDITS_RMS_JUMP = 10.0


class WindowFeatures(NamedTuple):
    """Per-frame signals extracted from a single FFmpeg streaming pass."""

    diff_scores: list[float]
    luminances: list[float]


def extract_phash_sequence(video_url: str, start_time: float, duration: float) -> list[imagehash.ImageHash]:
    """Extract 1 FPS frames using FFmpeg securely and compute pHash for each."""
    if not video_url:
        return []

    # DevSecOps: Strict shell=False list passing
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start_time),
        "-t",
        str(duration),
        "-i",
        video_url,
        "-vf",
        "fps=1,scale=320:180",
        "-f",
        "image2pipe",
        "-pix_fmt",
        "rgb24",
        "-vcodec",
        "rawvideo",
        "-",
    ]
    frame_size = 320 * 180 * 3
    hashes: list[imagehash.ImageHash] = []
    proc = None

    try:
        proc = subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        while True:
            raw_frame = proc.stdout.read(frame_size)
            if len(raw_frame) != frame_size:
                break
            hashes.append(imagehash.phash(Image.frombytes("RGB", (320, 180), raw_frame)))
        proc.wait(timeout=duration + 15.0)
    except (subprocess.SubprocessError, OSError, ValueError):
        return []
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()

    return hashes


def _stream_window_features(video_url: str, start_window: float, duration: float) -> WindowFeatures:
    """Stream frames from FFmpeg and extract motion and luminance signals.

    Frames are consumed one at a time (172 800 bytes) so RAM stays O(1)
    regardless of the analysed window length.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start_window),
        "-t",
        str(duration),
        "-i",
        video_url,
        "-vf",
        f"fps={CUT_FPS:g},scale={CUT_WIDTH}:{CUT_HEIGHT}",
        "-f",
        "image2pipe",
        "-pix_fmt",
        "rgb24",
        "-vcodec",
        "rawvideo",
        "-",
    ]
    frame_size = CUT_WIDTH * CUT_HEIGHT * 3
    scores: list[float] = []
    luminances: list[float] = []
    prev_gray = None
    proc = None

    try:
        proc = subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        while True:
            raw_frame = proc.stdout.read(frame_size)
            if len(raw_frame) != frame_size:
                break
            img = np.frombuffer(raw_frame, dtype=np.uint8).reshape((CUT_HEIGHT, CUT_WIDTH, 3))
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            luminances.append(float(gray.mean()))
            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                _, mask = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
                scores.append(float(np.count_nonzero(mask)))
            prev_gray = gray
        proc.wait(timeout=duration + 15.0)
    except (subprocess.SubprocessError, OSError, ValueError, cv2.error):
        return WindowFeatures([], [])
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()

    return WindowFeatures(scores, luminances)


def _detect_cut_timestamps(scores: list[float], start_window: float) -> list[float]:
    """Convert per-frame diff scores into de-duplicated shot-cut timestamps."""
    if not scores:
        return []

    arr = np.asarray(scores, dtype=np.float64)
    threshold = max(
        CUT_MIN_FRAME_FRACTION * CUT_FRAME_PIXELS,
        float(arr.mean() + CUT_Z_THRESHOLD * arr.std()),
    )

    timestamps: list[float] = []
    for index in np.flatnonzero(arr >= threshold):
        # scores[i] compares output frames i and i+1, hence the +1 offset.
        moment = start_window + float(index + 1) / CUT_FPS
        if timestamps and moment - timestamps[-1] < CUT_MERGE_SECONDS:
            continue
        timestamps.append(moment)

    return timestamps


def _longest_rhythmic_run_start(cut_timestamps: list[float]) -> float | None:
    """Return the first timestamp of the longest regularly spaced burst of cuts."""
    if len(cut_timestamps) < RHYTHM_MIN_CUTS:
        return None

    best_start = 0
    best_length = 0
    run_start = 0

    for index in range(1, len(cut_timestamps) + 1):
        continues = index < len(cut_timestamps) and (
            cut_timestamps[index] - cut_timestamps[index - 1] <= RHYTHM_MAX_GAP_SECONDS
        )
        if continues:
            continue
        if index - run_start > best_length:
            best_length = index - run_start
            best_start = run_start
        run_start = index

    if best_length < RHYTHM_MIN_CUTS:
        return None
    return cut_timestamps[best_start]


def _has_luminance_drop(luminances: np.ndarray, onset: int) -> bool:
    """Verify the frames preceding onset were substantially brighter."""
    history_start = max(0, onset - int(SCROLL_BASELINE_SECONDS * CUT_FPS))
    if onset - history_start < CUT_FPS:
        # The window already opens dark: no brighter reference exists to contradict.
        return True

    baseline = float(np.median(luminances[history_start:onset]))
    return baseline >= SCROLL_LUMA_DROP_FACTOR * SCROLL_MAX_LUMINANCE


def _detect_scroll_onset(features: WindowFeatures, start_window: float) -> float | None:
    """Return the onset of a sustained dark, low-motion credit scroll."""
    lumas = np.asarray(features.luminances, dtype=np.float64)
    diffs = np.asarray(features.diff_scores, dtype=np.float64)
    hold_frames = int(SCROLL_MIN_SECONDS * CUT_FPS)
    if lumas.size <= hold_frames or diffs.size + 1 != lumas.size:
        return None

    # diffs[i] describes the transition into frame i+1, so both signals are
    # evaluated on the arriving frame rather than the one being left behind.
    qualifies = np.zeros(lumas.size, dtype=bool)
    qualifies[1:] = (lumas[1:] <= SCROLL_MAX_LUMINANCE) & (diffs <= SCROLL_MAX_DIFF_FRACTION * CUT_FRAME_PIXELS)

    edges = np.diff(np.concatenate(([False], qualifies, [False])).astype(np.int8))
    for onset, end in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True):
        if end - onset < hold_frames or not _has_luminance_drop(lumas, int(onset)):
            continue
        return start_window + float(onset) / CUT_FPS

    return None


def find_exact_cut(video_url: str, start_window: float, duration: float = 60.0) -> float:
    """Locate the credits marker by running both regime detectors on one pass.

    Selecting the globally strongest peak is unusable: the terminal fade-to-black
    saturates every pixel and always wins. Selecting the first outlier is equally
    unusable: ordinary story cuts precede the credits. Each regime is therefore
    identified by its own structure, and the earliest validated onset wins.
    """
    if not video_url:
        return start_window

    features = _stream_window_features(video_url, start_window, duration)
    if not features.diff_scores:
        return start_window

    candidates = [
        _longest_rhythmic_run_start(_detect_cut_timestamps(features.diff_scores, start_window)),
        _detect_scroll_onset(features, start_window),
    ]
    validated = [onset for onset in candidates if onset is not None]
    if not validated:
        return start_window

    return round(min(validated), 3)


def _stream_luminance_series(video_url: str, start_time: float, duration: float) -> list[float]:
    """Stream 1 FPS thumbnails and return their mean luminance."""
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start_time),
        "-t",
        str(duration),
        "-i",
        video_url,
        "-vf",
        "fps=1,scale=32:32,format=gray",
        "-f",
        "image2pipe",
        "-vcodec",
        "rawvideo",
        "-",
    ]
    frame_size = 32 * 32
    values: list[float] = []
    proc = None

    try:
        proc = subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        while True:
            raw_frame = proc.stdout.read(frame_size)
            if len(raw_frame) != frame_size:
                break
            values.append(float(np.mean(np.frombuffer(raw_frame, dtype=np.uint8))))
        proc.wait(timeout=duration + 15.0)
    except (subprocess.SubprocessError, OSError, ValueError):
        return []
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()

    return values


def _probe_audio_rms_series(video_url: str, start_time: float, duration: float) -> list[float]:
    """Return the per-window audio RMS levels reported by the FFmpeg astats filter."""
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start_time),
        "-t",
        str(duration),
        "-i",
        video_url,
        "-af",
        "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
        "-f",
        "null",
        "-",
    ]

    try:
        res = subprocess.run(
            cmd,
            shell=False,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=duration + 15.0,
        )
    except (subprocess.SubprocessError, OSError):
        return []

    values: list[float] = []
    for line in res.stderr.splitlines():
        if "RMS_level=" not in line:
            continue
        raw = line.split("=")[-1].strip()
        # A silent window reports -inf, which floats as a finite floor instead.
        values.append(-100.0 if raw == "-inf" else _safe_float(raw))

    return values


def _safe_float(raw: str) -> float:
    """Parse an FFmpeg metadata value, falling back to the silence floor."""
    try:
        return float(raw)
    except ValueError:
        return -100.0


def detect_post_credits_bimodal(video_url: str, start_time: float, duration: float) -> bool:
    """Detect post-credits using Bimodal Energy (Luminance + Audio RMS)."""
    if not video_url or duration <= 0:
        return False

    luminance_vals = _stream_luminance_series(video_url, start_time, duration)
    audio_rms = _probe_audio_rms_series(video_url, start_time, duration)
    if not luminance_vals or not audio_rms:
        return False

    min_len = min(len(luminance_vals), len(audio_rms))
    lum_diff = np.diff(np.asarray(luminance_vals[:min_len], dtype=np.float64))
    rms_diff = np.diff(np.asarray(audio_rms[:min_len], dtype=np.float64))

    joint_surge = (lum_diff > POST_CREDITS_LUMA_JUMP) & (rms_diff > POST_CREDITS_RMS_JUMP)
    return bool(np.any(joint_surge))


def get_video_duration(video_url: str) -> float:
    """Safely extract video duration using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        video_url,
    ]
    try:
        res = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=True,
            timeout=15.0,
        )
        return float(res.stdout.strip())
    except (subprocess.SubprocessError, OSError, ValueError):
        return 0.0


def resolve_outro_window(duration: float) -> tuple[float, float]:
    """Scale the scanned tail with the runtime: long formats roll longer credits."""
    if duration >= LONG_FORM_SECONDS:
        span = OUTRO_WINDOW_LONG
    elif duration >= MEDIUM_FORM_SECONDS:
        span = OUTRO_WINDOW_MEDIUM
    else:
        span = OUTRO_WINDOW_SHORT

    span = min(span, duration)
    return max(0.0, duration - span), span


def detect_outro_and_post_credits(video_path: str) -> dict:
    """Main entry point integrating visual heuristics for outro detection."""
    duration = get_video_duration(video_path)
    if duration <= 0:
        return {
            "start": 0.0,
            "end": 0.0,
            "confidence_score": 0.0,
            "has_post_credits_scene": False,
            "post_credits_start": None,
        }

    window_start, window_span = resolve_outro_window(duration)
    exact_start = find_exact_cut(video_path, window_start, duration=window_span)

    post_credits_duration = duration - exact_start
    has_post_credits = detect_post_credits_bimodal(video_path, exact_start, post_credits_duration)
    post_credits_start = round(exact_start + post_credits_duration * 0.5, 3) if has_post_credits else None

    return {
        "start": exact_start,
        "end": duration,
        "confidence_score": 92.5 if exact_start != window_start else 75.0,
        "has_post_credits_scene": has_post_credits,
        "post_credits_start": post_credits_start,
    }
