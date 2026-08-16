"""Audio Processing Engine using fpcalc (Chromaprint) and Smith-Waterman.

Provides DevSecOps-compliant subprocess execution and strict local alignment
for ultra-fast, robust intro skip marker detection.
"""

import os
import subprocess

import numpy as np

MATCH_SCORE = 2
MISMATCH_PENALTY = -2
GAP_PENALTY = -2

# Chromaprint frames stay robust up to ~10 differing bits out of 32.
MAX_BIT_ERRORS = 10

# fpcalc emits one 32-bit frame every ~0.1238 seconds.
FPCALC_HOP_SECONDS = 0.1238
MIN_ALIGNMENT_CONFIDENCE = 60.0


def generate_audio_fingerprint(video_url: str) -> list[int]:
    """Generate 32-bit audio fingerprint integers using fpcalc securely."""
    if not video_url:
        return []

    # DevSecOps: Strict shell=False list passing to prevent Command Injection.
    cmd = [os.path.expanduser("~/.local/bin/fpcalc"), "-raw", "-length", "180", video_url]
    
    try:
        res = subprocess.run(
            cmd,
            shell=False,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=45.0  # DevSecOps: Zombie Process Prevention
        )
    except (subprocess.SubprocessError, OSError, subprocess.TimeoutExpired):
        return []

    # Parse output: FINGERPRINT=123,456,...
    for line in res.stdout.splitlines():
        if line.startswith("FINGERPRINT="):
            csv = line.split("=", 1)[1]
            return [int(x) for x in csv.split(",") if x.strip()]
            
    return []


def _pairwise_match_scores(seq1: list[int], seq2: list[int]) -> np.ndarray:
    """Score every hash pair by Hamming distance using a vectorized popcount."""
    a1 = np.array(seq1, dtype=np.uint32)
    a2 = np.array(seq2, dtype=np.uint32)

    # Classic SWAR popcount: sum bits in parallel lanes instead of looping.
    x = np.bitwise_xor(a1[:, None], a2[None, :])
    x = x - ((x >> 1) & 0x55555555)
    x = (x & 0x33333333) + ((x >> 2) & 0x33333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F
    x = x + (x >> 8)
    x = x + (x >> 16)
    distances = x & 0x0000003F

    return np.where(distances <= MAX_BIT_ERRORS, MATCH_SCORE, MISMATCH_PENALTY)


def _fill_alignment_matrix(scores: np.ndarray) -> tuple[np.ndarray, int, int, int]:
    """Build the Smith-Waterman matrix and locate its global maximum cell."""
    n, m = scores.shape
    matrix = np.zeros((n + 1, m + 1), dtype=np.int32)
    max_score = 0
    max_i, max_j = 0, 0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best = max(
                0,
                matrix[i - 1, j - 1] + scores[i - 1, j - 1],
                matrix[i - 1, j] + GAP_PENALTY,
                matrix[i, j - 1] + GAP_PENALTY,
            )
            matrix[i, j] = best
            if best > max_score:
                max_score = best
                max_i, max_j = i, j

    return matrix, max_score, max_i, max_j


def _backtrack_alignment_start(matrix: np.ndarray, scores: np.ndarray, max_i: int, max_j: int) -> int:
    """Walk back from the peak cell to the first index of the aligned segment."""
    i, j = max_i, max_j
    while i > 0 and j > 0 and matrix[i, j] > 0:
        if matrix[i, j] == matrix[i - 1, j - 1] + scores[i - 1, j - 1]:
            i -= 1
            j -= 1
        elif matrix[i, j] == matrix[i - 1, j] + GAP_PENALTY:
            i -= 1
        else:
            j -= 1

    return i


def smith_waterman(seq1: list[int], seq2: list[int]) -> tuple[float, float, float]:
    """Perform local sequence alignment on audio hashes using NumPy."""
    if not seq1 or not seq2:
        return 0.0, 0.0, 0.0

    scores = _pairwise_match_scores(seq1, seq2)
    matrix, max_score, max_i, max_j = _fill_alignment_matrix(scores)
    if max_score == 0:
        return 0.0, 0.0, 0.0

    start_idx = _backtrack_alignment_start(matrix, scores, max_i, max_j)
    expected_score = (max_i - start_idx) * MATCH_SCORE
    confidence = min(100.0, max(0.0, (max_score / (expected_score + 1e-6)) * 100.0))
    if confidence < MIN_ALIGNMENT_CONFIDENCE:
        return 0.0, 0.0, 0.0

    return (
        round(start_idx * FPCALC_HOP_SECONDS, 2),
        round(max_i * FPCALC_HOP_SECONDS, 2),
        round(confidence, 1),
    )


def detect_intro(current_episode_path: str, previous_episode_path: str | None = None) -> dict[str, float]:
    """Detect intro skip markers by comparing current and previous episode via fpcalc."""
    if not previous_episode_path or not current_episode_path:
        return {"start": 0.0, "end": 0.0, "confidence_score": 0.0}

    try:
        seq_curr = generate_audio_fingerprint(current_episode_path)
        seq_prev = generate_audio_fingerprint(previous_episode_path)
        
        start, end, confidence = smith_waterman(seq_curr, seq_prev)
        return {"start": start, "end": end, "confidence_score": confidence}
    except Exception:
        return {"start": 0.0, "end": 0.0, "confidence_score": 0.0}
