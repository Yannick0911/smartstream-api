"""End-credits and post-credits detection, frame-exact.

Signal (per frame, no ML model, no network):
  * text evidence  - area of high-contrast, horizontally aligned glyph lines (morphological
    text-line detection), ignoring the bottom subtitle band;
  * rigid motion   - residual left after compensating one global translation (phase
    correlation). Credit cards are static and crawls translate rigidly, story footage
    does not. A dark static night shot has no text, a subtitled scene moves: both lose.

Decision: each coarse frame scores min(text / TEXT_UNIT, CAP) - 1 (0 evidence when the
motion is not rigid); the credits are the maximum-sum contiguous run (Kadane, O(n),
provably optimal for this objective). Boundaries are then re-located on native frames
with real PTS, so the marker lands on an actual frame of the stream.
"""

from collections.abc import Iterable
from dataclasses import dataclass

import cv2
import numpy as np

from src.services.media import MediaInfo, gray_frames, probe

COARSE_FPS = 2.0
TEXT_WIDTH = 480
MOTION_WIDTH = 240
OUTRO_WINDOW = 900.0  # matches the HLS tail download

SUBTITLE_BAND = 0.18  # bottom share of the frame ignored: burned-in subtitles live there
GRAD_MIN = 60  # glyph edges are sharp: rendered text, not optical texture
LINE_MIN_H, LINE_MAX_H = 0.012, 0.08  # line height as a share of frame height
LINE_MIN_ASPECT = 2.0
LINE_MIN_FILL = 0.35
LINE_MIN_CONTRAST = 90  # p95 - p5 inside the line box: bimodal glyph vs background

TEXT_UNIT = 0.01  # text-line area (share of frame) worth one unit of evidence
EVIDENCE_CAP = 4.0
RIGID_MAX_RESIDUAL = 0.06  # share of pixels unexplained by one global translation
PIXEL_DELTA = 25
_NEIGHBOURHOOD = np.ones((3, 3), np.uint8)

MIN_CREDITS_SECONDS = 8.0
MIN_CREDITS_SCORE = 6.0  # net evidence (in frame units) a run needs to count as credits
MID_CREDITS_GAP = 240.0  # an earlier credit run within this gap belongs to the same roll

BLANK_LUMA = 4.0  # a blank frame: black, nothing legible
BLANK_TEXT = 0.001
OPENING_LOOKBACK = 3.0  # an end roll opens on black within this many seconds
LEAD_IN_SECONDS = 6.0  # lit footage swallowed before that black is trimmed away
LIT_LUMA = 20.0
STORY_SECONDS = 8.0  # lit, text-free stretch that cannot belong to a roll

POST_MIN_SECONDS = 15.0  # shorter tails are bumpers / studio logos, not scenes
POST_MAX_TEXT = 1.5 * TEXT_UNIT
POST_MIN_MOTION = 0.15  # share of frames moving like footage
REFINE_BEFORE, REFINE_AFTER = 3.0, 1.5
FADE_STEP = 0.05  # luma lift above the black floor that makes a frame visible
STILL_RESIDUAL = 0.01  # a still frame (fade-in, static backdrop)
DISSOLVE_STEP = 0.3  # per-frame luma change of a cross-dissolve
FADE_MIN_DROP = 8.0  # total luma change that makes a ramp a dissolve


@dataclass(frozen=True)
class FrameFeatures:
    time: float
    luma: float
    text: float  # share of the frame covered by text lines
    residual: float  # share of pixels not explained by a global translation


def _text_area(gray: np.ndarray) -> float:
    height, width = gray.shape
    band = gray[: int(height * (1.0 - SUBTITLE_BAND))]
    grad = cv2.morphologyEx(band, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    edges = (grad >= GRAD_MIN).astype(np.uint8)
    word_kernel = np.ones((1, max(3, width // 50)), np.uint8)
    lines = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, word_kernel)
    _, _, stats, _ = cv2.connectedComponentsWithStats(lines, connectivity=8)
    x, y, w, h, area = stats[1:].T
    keep = (
        (h >= LINE_MIN_H * height)
        & (h <= LINE_MAX_H * height)
        & (w >= LINE_MIN_ASPECT * h)
        & (area >= LINE_MIN_FILL * w * h)
    )
    covered = 0
    for bx, by, bw, bh in zip(x[keep], y[keep], w[keep], h[keep], strict=True):
        box = band[by : by + bh, bx : bx + bw]
        lo, hi = np.percentile(box, (5, 95))
        if hi - lo >= LINE_MIN_CONTRAST:
            covered += int(bw * bh)
    return covered / float(height * width)


def _residual(previous: np.ndarray | None, current: np.ndarray) -> float:
    """Share of pixels a single global translation cannot explain.

    A pixel is explained when it lies within the 3x3 min/max of the aligned previous frame
    (plus PIXEL_DELTA): sub-pixel shifts and resampling of sharp glyph edges are forgiven,
    new image content is not.
    """
    if previous is None:
        return 0.0
    (dx, dy), _ = cv2.phaseCorrelate(previous.astype(np.float32), current.astype(np.float32))
    shift = np.float32([[1, 0, dx], [0, 1, dy]])
    aligned = cv2.warpAffine(previous, shift, previous.shape[::-1], borderMode=cv2.BORDER_REPLICATE)
    lo = cv2.erode(aligned, _NEIGHBOURHOOD).astype(np.int16) - PIXEL_DELTA
    hi = cv2.dilate(aligned, _NEIGHBOURHOOD).astype(np.int16) + PIXEL_DELTA
    cur = current.astype(np.int16)
    return float(np.count_nonzero((cur < lo) | (cur > hi))) / current.size


def extract_features(frames: Iterable[tuple[float, np.ndarray]]) -> list[FrameFeatures]:
    """Frames must be TEXT_WIDTH wide; motion is measured at half resolution (4x cheaper)."""
    out: list[FrameFeatures] = []
    previous = None
    for stamp, gray in frames:
        small = cv2.resize(gray, (MOTION_WIDTH, max(2, gray.shape[0] * MOTION_WIDTH // gray.shape[1])))
        out.append(FrameFeatures(stamp, float(gray.mean()), _text_area(gray), _residual(previous, small)))
        previous = small
    return out


def evidence(features: list[FrameFeatures]) -> np.ndarray:
    text = np.array([f.text for f in features], dtype=np.float64)
    residual = np.array([f.residual for f in features], dtype=np.float64)
    units = np.minimum(text / TEXT_UNIT, EVIDENCE_CAP)
    return np.where(residual > RIGID_MAX_RESIDUAL, 0.0, units) - 1.0


def max_subarray(values: np.ndarray) -> tuple[int, int, float]:
    """Kadane: [start, end) of the maximum-sum contiguous run, and its sum."""
    best, best_start, best_end = -np.inf, 0, 0
    running, run_start = 0.0, 0
    for index, value in enumerate(values):
        if running <= 0.0:
            running, run_start = float(value), index
        else:
            running += float(value)
        if running > best:
            best, best_start, best_end = running, run_start, index + 1
    return best_start, best_end, float(best)


def _blank_runs(features: list[FrameFeatures], lo: int, hi: int, min_len: int) -> list[tuple[int, int]]:
    """[start, end) runs of at least min_len blank frames inside [lo, hi)."""
    runs, run_start = [], None
    for index in range(lo, hi + 1):
        is_blank = index < hi and _is_blank(features[index])
        if is_blank and run_start is None:
            run_start = index
        elif not is_blank and run_start is not None:
            if index - run_start >= min_len:
                runs.append((run_start, index))
            run_start = None
    return runs


def _trim_lead_in(features: list[FrameFeatures], start: int, end: int, fps: float) -> int:
    """Drop lit footage that the run swallowed before the black that opens the credits."""
    horizon = min(end, start + int(LEAD_IN_SECONDS * fps))
    runs = _blank_runs(features, start, horizon, max(1, int(fps)))
    if runs and runs[0][0] > start:
        lead = [f.luma for f in features[start : runs[0][0]]]
        if float(np.median(lead)) >= LIT_LUMA:
            return runs[0][1]
    return start


def _split_on_story(features: list[FrameFeatures], scores: np.ndarray, start: int, end: int, fps: float) -> int:
    """Kadane happily bridges a short stretch of story to reach on-screen text before it.
    A roll never holds STORY_SECONDS of lit frames without text: cut there, keep the strongest part.
    """
    min_len = int(STORY_SECONDS * fps)
    cuts, run_start = [], None
    for index in range(start, end + 1):
        story = index < end and scores[index] < 0 and features[index].luma >= LIT_LUMA
        if story and run_start is None:
            run_start = index
        elif not story and run_start is not None:
            if index - run_start >= min_len:
                cuts.append((run_start, index))
            run_start = None
    bounds = [start] + [c for cut in cuts for c in cut] + [end]
    parts = [(bounds[i], bounds[i + 1]) for i in range(0, len(bounds), 2)]
    return max(parts, key=lambda part: scores[part[0] : part[1]].sum())[0]


def _earlier_opening(features: list[FrameFeatures], scores: np.ndarray, start: int, fps: float) -> int | None:
    """Earliest black-opened, credits-grade run that ends within MID_CREDITS_GAP of `start`."""
    lo = max(0, start - int(2 * MID_CREDITS_GAP * fps))
    for _, opening in _blank_runs(features, lo, start, max(1, int(fps))):
        if opening >= start:
            continue
        sums = np.cumsum(scores[opening:start])
        best = int(np.argmax(sums))
        if sums[best] >= MIN_CREDITS_SCORE and (start - opening - best - 1) / fps <= MID_CREDITS_GAP:
            return opening
    return None


def locate_credits(features: list[FrameFeatures], fps: float = COARSE_FPS) -> tuple[int, int, float] | None:
    """Coarse credits run [start, end) in feature indices, or None when there are no credits."""
    if not features:
        return None
    scores = evidence(features)
    start, end, total = max_subarray(scores)
    start = _split_on_story(features, scores, start, end, fps)
    total = float(scores[start:end].sum())
    if total < MIN_CREDITS_SCORE or (end - start) / fps < MIN_CREDITS_SECONDS:
        return None
    start = _trim_lead_in(features, start, end, fps)
    # Credits over footage (signatures, art) or a mid-credits scene split one roll into
    # parts. An earlier part joins only if it opens on black, the way editors open an end
    # roll: on-screen text inside the story (signs, screens) is not preceded by black.
    while (opening := _earlier_opening(features, scores, start, fps)) is not None:
        start = opening
    return start, end, total


def _is_blank(feature: FrameFeatures) -> bool:
    return feature.luma <= BLANK_LUMA and feature.text < BLANK_TEXT


def _is_credit_frame(feature: FrameFeatures) -> bool:
    return feature.text >= TEXT_UNIT and feature.residual <= RIGID_MAX_RESIDUAL


def _fade_onset(frames: list[FrameFeatures], index: int) -> int:
    """Walk back over the fade that introduces frames[index]; return its first frame.

    From black: every dim, still frame lifted off the black floor belongs to the opening
    (fade-in, dim backdrop before a crawl enters); pure black does not. From footage: a
    monotonic luma ramp of a few frames is a cross-dissolve.
    """
    floor = min(f.luma for f in frames)
    onset = index
    while onset > 0:
        prev = frames[onset - 1]
        if prev.luma <= floor + FADE_STEP or prev.luma > BLANK_LUMA or prev.residual > STILL_RESIDUAL:
            break
        onset -= 1
    if onset < index:
        return onset
    ramp = index
    direction = np.sign(frames[index - 1].luma - frames[index].luma) if index > 0 else 0
    while ramp > 0 and direction and (frames[ramp - 1].luma - frames[ramp].luma) * direction > DISSOLVE_STEP:
        ramp -= 1
    if index - ramp >= 3 and abs(frames[ramp].luma - frames[index].luma) >= FADE_MIN_DROP:
        return ramp
    return index


def refine_start(frames: list[FrameFeatures], coarse_time: float) -> float:
    """First frame of the credits on native frames (QA convention): the first frame where
    credit text is legible, or the first frame of the fade that introduces it."""
    index = next((i for i, f in enumerate(frames) if f.time >= coarse_time - 1e-6), len(frames) - 1)
    index = next((i for i in range(index, len(frames)) if _is_credit_frame(frames[i])), index)
    # Text still fading or scrolling in is already the credits. Frame k-1 belongs to the shot
    # of frame k when k moved rigidly from it (k-1 itself may be the cut, hence its residual).
    while index > 0 and frames[index - 1].text >= BLANK_TEXT and frames[index].residual <= RIGID_MAX_RESIDUAL:
        index -= 1
    return frames[_fade_onset(frames, index)].time


def refine_scene_start(frames: list[FrameFeatures], coarse_time: float) -> float:
    """First frame of the post-credits scene: its first visible frame, fade-in included."""
    index = next((i for i, f in enumerate(frames) if f.time >= coarse_time - 1e-6), len(frames) - 1)
    while index > 0 and not _is_blank(frames[index - 1]):
        index -= 1
    index = next((i for i in range(index, len(frames)) if frames[i].luma > BLANK_LUMA), index)
    return frames[_fade_onset(frames, index)].time


def _native(path: str, info: MediaInfo, start: float, span: float) -> list[FrameFeatures]:
    return extract_features(gray_frames(path, info, start, span, TEXT_WIDTH))


def _post_credits_start(features: list[FrameFeatures], start: int, end: int, fps: float) -> int | None:
    """Index of a story scene after the roll: a segment that follows a black (or the run end),
    lasts long enough, moves like footage and carries little text."""
    scores = evidence(features)
    gaps = _blank_runs(features, start, len(features), max(1, int(fps)))
    for begin in sorted({end, *(gap_end for _, gap_end in gaps)}):
        stop = next((gap_start for gap_start, _ in gaps if gap_start > begin), len(features))
        segment = features[begin:stop]
        if len(segment) / fps < POST_MIN_SECONDS:
            continue
        text = float(np.mean([f.text for f in segment]))
        motion = float(np.mean([f.residual > RIGID_MAX_RESIDUAL for f in segment]))
        story_like = scores[begin:stop].mean() < 0 and text < POST_MAX_TEXT and motion >= POST_MIN_MOTION
        # Credits over footage (signature reels) look like this too, but more roll follows them.
        if story_like and max_subarray(scores[stop:])[2] < MIN_CREDITS_SCORE:
            return begin
    return None


def detect_outro_and_post_credits(video_path: str) -> dict:
    """Credits/post-credits markers on the player timeline (seconds, frame-exact)."""
    info = probe(video_path)
    window_start = max(0.0, info.duration - OUTRO_WINDOW)
    coarse = extract_features(
        gray_frames(video_path, info, window_start, info.duration - window_start, TEXT_WIDTH, COARSE_FPS)
    )
    found = locate_credits(coarse)
    result = {
        "start": 0.0,
        "end": round(info.duration, 3),
        "confidence_score": 0.0,
        "has_post_credits_scene": False,
        "post_credits_start": None,
    }
    if found is None:
        return result

    start_idx, end_idx, total = found
    coarse_start = coarse[start_idx].time
    near = _native(video_path, info, coarse_start - REFINE_BEFORE, REFINE_BEFORE + REFINE_AFTER)
    density = total / max(1, end_idx - start_idx)  # mean net evidence per frame
    result["start"] = round(refine_start(near, coarse_start) if near else coarse_start, 3)
    result["confidence_score"] = round(float(min(99.0, 60.0 + 40.0 * np.tanh(density))), 1)

    post_idx = _post_credits_start(coarse, start_idx, end_idx, COARSE_FPS)
    if post_idx is not None:
        anchor = coarse[post_idx].time
        near = _native(video_path, info, anchor - REFINE_BEFORE, REFINE_BEFORE + REFINE_AFTER)
        result["has_post_credits_scene"] = True
        result["post_credits_start"] = round(refine_scene_start(near, anchor) if near else anchor, 3)
    return result
