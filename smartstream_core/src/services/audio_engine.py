"""Intro detection: sample-exact audio alignment against the previous episode.

1. GCC-PHAT (FFT cross-correlation, phase transform) of the two opening windows gives the
   candidate lags at which the episodes share audio. PHAT whitening turns a shared passage
   into a sharp peak whatever its loudness or the codecs involved.
2. For each lag, 10 ms frames of the aligned signals are correlated; the shared passage is
   the longest run of matching frames. A recap ("previously on") matches in short clips at
   many lags; the title sequence matches continuously at one lag, so it wins.
3. Each edge is located to the sample: inside a matched region the residual of the
   least-squares fit a - g*b collapses, so the edge is the change point of the cumulative
   residual-minus-energy sum.

The result is on the current episode's player timeline.
"""

import numpy as np
from scipy import fft

from src.services.media import MediaError, MediaInfo, pcm, probe

RATE = 8000  # 0.125 ms per sample: sub-millisecond edges, small FFTs
HEAD_SECONDS = 600.0  # matches the HLS head download
FRAME = 80  # 10 ms
CANDIDATE_PEAKS = 20  # a weak true peak can trail chance peaks; the run test is decisive
PEAK_GUARD = int(0.5 * RATE)  # peaks closer than this are the same alignment
PEAK_POOL = 50 * CANDIDATE_PEAKS  # highest correlation values scanned for distinct peaks
# Decisions use the 10 ms frame correlation averaged over 250 ms: unrelated audio stays
# below ~0.25 there, a shared passage stays above ~0.45 even with dialogue mixed over it.
MATCH_RHO = 0.35
MIN_QUALITY = 0.5  # median frame correlation a shared passage must reach
SILENCE_RMS = 1e-3  # frames this quiet carry no evidence either way
SMOOTH_FRAMES = 25
MAX_DROPOUT_FRAMES = 30  # 0.3 s of disagreement (a door slam over the theme) is tolerated
MIN_INTRO_SECONDS, MAX_INTRO_SECONDS = 5.0, 180.0
EDGE_SEARCH = (MAX_DROPOUT_FRAMES + SMOOTH_FRAMES) * FRAME  # run edges are blurred by smoothing/dropouts
RMS_SAMPLES = 2 * FRAME  # local normalisation window of the edge detector
EDGE_KAPPA = 0.2  # drift between unrelated (0) and shared (>= MATCH_RHO) audio
FINE_SAMPLES = 4 * FRAME  # +-40 ms: covers the CUSUM uncertainty
CLEAN_RHO = 0.8  # a clean copy of the passage next to the edge allows the exact step

NO_INTRO = {"start": 0.0, "end": 0.0, "confidence_score": 0.0}


def gcc_phat_lags(a: np.ndarray, b: np.ndarray, count: int = CANDIDATE_PEAKS) -> list[int]:
    """Integer lags d (strongest first) for which a[n] ~ g * b[n - d]."""
    size = fft.next_fast_len(len(a) + len(b) - 1, real=True)
    spectrum = fft.rfft(a, size, workers=-1) * np.conj(fft.rfft(b, size, workers=-1))
    spectrum /= np.maximum(np.abs(spectrum), 1e-12)
    corr = fft.irfft(spectrum, size, workers=-1)
    # Valid lags run from -(len(b) - 1) to len(a) - 1; negative ones wrap to the end.
    corr = np.concatenate((corr[size - len(b) + 1 :], corr[: len(a)]))
    # Codec delays differ by fractions of a sample: the peak splits over neighbours, so rank
    # on the 3-sample sum, then settle on the raw maximum (white-ish audio needs the exact lag).
    ranking = np.convolve(corr, np.ones(3), mode="same")
    pool = np.argpartition(ranking, -PEAK_POOL)[-PEAK_POOL:]
    lags: list[int] = []
    for index in pool[np.argsort(ranking[pool])[::-1]]:
        lo = max(0, int(index) - 1)
        lag = lo + int(np.argmax(corr[lo : index + 2])) - (len(b) - 1)
        if all(abs(lag - kept) > PEAK_GUARD for kept in lags):
            lags.append(lag)
            if len(lags) == count:
                break
    return lags


def _aligned(a: np.ndarray, b: np.ndarray, lag: int) -> tuple[int, np.ndarray, np.ndarray]:
    """Overlapping parts of a and b shifted by lag, and the start of the overlap in a."""
    start = max(0, lag)
    stop = min(len(a), len(b) + lag)
    if stop <= start:
        return start, a[:0], b[:0]
    return start, a[start:stop], b[start - lag : stop - lag]


def matched_run(a: np.ndarray, b: np.ndarray, lag: int) -> tuple[int, int, float]:
    """Longest shared passage at this lag: [start, end) samples in a, and its median frame correlation."""
    offset, x, y = _aligned(a, b, lag)
    frames = len(x) // FRAME
    if frames == 0:
        return 0, 0, 0.0
    x = x[: frames * FRAME].reshape(frames, FRAME).astype(np.float64)
    y = y[: frames * FRAME].reshape(frames, FRAME).astype(np.float64)
    nx, ny = np.linalg.norm(x, axis=1), np.linalg.norm(y, axis=1)
    rho = np.einsum("ij,ij->i", x, y) / np.maximum(nx * ny, 1e-12)
    quiet = (nx / np.sqrt(FRAME) < SILENCE_RMS) & (ny / np.sqrt(FRAME) < SILENCE_RMS)
    # Band-limited audio correlates by chance over 10 ms; averaging makes chance hits rare,
    # so a run cannot creep outward into unrelated sound one lucky frame at a time.
    smooth = np.convolve(np.where(quiet, MATCH_RHO, rho), np.ones(SMOOTH_FRAMES) / SMOOTH_FRAMES, mode="same")
    good = (smooth >= MATCH_RHO) | quiet

    best = (0, 0)
    run_start, misses = None, 0
    for index, ok in enumerate(np.append(good, False)):
        if ok and not quiet[min(index, frames - 1)]:
            run_start = index if run_start is None else run_start
            misses, last_hit = 0, index
        elif run_start is not None:
            misses = misses + 1 if not ok else misses
            if misses > MAX_DROPOUT_FRAMES or index == frames:
                if last_hit + 1 - run_start > best[1] - best[0]:
                    best = (run_start, last_hit + 1)
                run_start, misses = None, 0
    if best[1] == best[0]:
        return 0, 0, 0.0
    quality = float(np.median(rho[best[0] : best[1]][~quiet[best[0] : best[1]]]))
    return offset + best[0] * FRAME, offset + best[1] * FRAME, quality


def _edge(a: np.ndarray, b: np.ndarray, lag: int, near: int, entering: bool) -> int:
    """Sample where the shared passage begins (entering) or ends, within EDGE_SEARCH of `near`.

    CUSUM change point of the product of the locally normalised signals: it drifts by
    -EDGE_KAPPA where the audio is unrelated (or silent) and upward where it is shared,
    even under episode-specific sound mixed on top. No gain estimate is needed.
    """
    lo = max(0, lag, near - EDGE_SEARCH)
    hi = min(len(a), len(b) + lag, near + EDGE_SEARCH)
    if hi - lo < 2:
        return near
    x = a[lo:hi].astype(np.float64)
    y = b[lo - lag : hi - lag].astype(np.float64)
    kernel = np.ones(RMS_SAMPLES) / RMS_SAMPLES
    floor = SILENCE_RMS**2
    x_hat = x / np.sqrt(np.convolve(x * x, kernel, mode="same") + floor)
    y_hat = y / np.sqrt(np.convolve(y * y, kernel, mode="same") + floor)
    cumulative = np.concatenate(([0.0], np.cumsum(x_hat * y_hat - EDGE_KAPPA)))
    coarse = lo + int(np.argmin(cumulative) if entering else np.argmax(cumulative))
    return _exact_edge(a, b, lag, coarse, entering)


def _exact_edge(a: np.ndarray, b: np.ndarray, lag: int, near: int, entering: bool) -> int:
    """Sample-exact edge when the passage is a clean copy (gain-only difference) near `near`.

    The CUSUM above is robust but only good to ~(1/kappa)^2 samples. Where the shared sound
    is clean, the least-squares residual a - g*b collapses inside it: its change point is exact.
    """
    # Judge cleanliness one window further in, clear of the CUSUM uncertainty.
    inside = (
        slice(near + FINE_SAMPLES, near + 2 * FINE_SAMPLES)
        if entering
        else slice(near - 2 * FINE_SAMPLES, near - FINE_SAMPLES)
    )
    x_in = a[inside].astype(np.float64)
    y_in = b[inside.start - lag : inside.stop - lag].astype(np.float64)
    if len(x_in) < FINE_SAMPLES or len(y_in) < FINE_SAMPLES:
        return near
    norm = np.linalg.norm(x_in) * np.linalg.norm(y_in)
    if norm == 0 or np.dot(x_in, y_in) / norm < CLEAN_RHO:
        return near
    gain = float(np.dot(x_in, y_in) / np.dot(y_in, y_in))
    lo = max(0, lag, near - FINE_SAMPLES)
    hi = min(len(a), len(b) + lag, near + FINE_SAMPLES)
    x = a[lo:hi].astype(np.float64)
    y = gain * b[lo - lag : hi - lag].astype(np.float64)
    # Negative inside the clean copy (residual << energy), positive outside it.
    cumulative = np.concatenate(([0.0], np.cumsum((x - y) ** 2 - 0.25 * (x**2 + y**2))))
    # Silence on both sides is a flat plateau: keep the end nearest the audible shared sound.
    tolerance = 2 * FRAME * SILENCE_RMS**2
    if entering:
        return lo + int(np.flatnonzero(cumulative >= cumulative.max() - tolerance)[-1])
    return lo + int(np.flatnonzero(cumulative <= cumulative.min() + tolerance)[0])


def align_intro(a: np.ndarray, b: np.ndarray) -> tuple[int, int, float] | None:
    """Shared opening passage of a (current) and b (previous): [start, end) samples of a."""
    best = None
    for lag in gcc_phat_lags(a, b):
        start, end, quality = matched_run(a, b, lag)
        if best is None or end - start > best[1] - best[0]:
            best = (start, end, quality, lag)
    if best is None:
        return None
    start, end, quality, lag = best
    seconds = (end - start) / RATE
    if not MIN_INTRO_SECONDS <= seconds <= MAX_INTRO_SECONDS or quality < MIN_QUALITY:
        return None
    return _edge(a, b, lag, start, True), _edge(a, b, lag, end, False), quality


def detect_intro(current_episode_path: str, previous_episode_path: str | None = None) -> dict[str, float]:
    """Intro markers of the current episode, located by its audio shared with the previous one."""
    if not previous_episode_path or not current_episode_path:
        return dict(NO_INTRO)
    current = probe(current_episode_path)
    try:
        a = pcm(current_episode_path, current, HEAD_SECONDS, RATE)
        b = pcm(previous_episode_path, probe(previous_episode_path), HEAD_SECONDS, RATE)
    except MediaError:
        return dict(NO_INTRO)
    found = align_intro(a, b)
    if found is None:
        return dict(NO_INTRO)
    start, end, quality = found
    return _markers(current, start, end, quality)


def _markers(info: MediaInfo, start: int, end: int, quality: float) -> dict[str, float]:
    origin = info.audio_start or 0.0
    return {
        "start": round(origin + start / RATE, 4),
        "end": round(origin + end / RATE, 4),
        "confidence_score": round(min(99.0, max(0.0, quality * 100.0)), 1),
    }
