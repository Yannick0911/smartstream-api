"""Audio Processing Engine using fpcalc (Chromaprint) and Smith-Waterman.

Provides DevSecOps-compliant subprocess execution and strict local alignment
for ultra-fast, robust intro skip marker detection.
"""

import os
import subprocess
import numpy as np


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


def smith_waterman(seq1: list[int], seq2: list[int]) -> tuple[float, float, float]:
    """Perform local sequence alignment on audio hashes using NumPy."""
    n, m = len(seq1), len(seq2)
    if n == 0 or m == 0:
        return 0.0, 0.0, 0.0

    match_score = 2
    mismatch_penalty = -2
    gap_penalty = -2

    a1 = np.array(seq1, dtype=np.uint32)
    a2 = np.array(seq2, dtype=np.uint32)

    xor_matrix = np.bitwise_xor(a1[:, None], a2[None, :])
    
    # Fast vectorized popcount trick for 32-bit integers
    x = xor_matrix
    x = x - ((x >> 1) & 0x55555555)
    x = (x & 0x33333333) + ((x >> 2) & 0x33333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F
    x = x + (x >> 8)
    x = x + (x >> 16)
    distances = x & 0x0000003F

    # Chromaprint robust match if bit error <= 10 (tighter constraint)
    scores = np.where(distances <= 10, match_score, mismatch_penalty)

    # Dynamic Programming
    H = np.zeros((n + 1, m + 1), dtype=np.int32)
    max_score = 0
    max_i, max_j = 0, 0

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            diag = H[i-1, j-1] + scores[i-1, j-1]
            up = H[i-1, j] + gap_penalty
            left = H[i, j, - 1] if j == 0 else H[i, j-1] + gap_penalty # Fix index bug
            left = H[i, j-1] + gap_penalty
            
            v = max(0, diag, up, left)
            H[i, j] = v
            if v > max_score:
                max_score = v
                max_i, max_j = i, j

    if max_score == 0:
        return 0.0, 0.0, 0.0

    # Backtrack
    i, j = max_i, max_j
    while i > 0 and j > 0 and H[i, j] > 0:
        if H[i, j] == H[i-1, j-1] + scores[i-1, j-1]:
            i -= 1
            j -= 1
        elif H[i, j] == H[i-1, j] + gap_penalty:
            i -= 1
        else:
            j -= 1

    start_idx = i
    end_idx = max_i

    # fpcalc hop size is ~0.1238 seconds
    rate = 0.1238
    start_time = round(start_idx * rate, 2)
    end_time = round(end_idx * rate, 2)

    expected_score = (end_idx - start_idx) * match_score
    confidence = min(100.0, max(0.0, (max_score / (expected_score + 1e-6)) * 100.0))

    if confidence < 60.0:
        return 0.0, 0.0, 0.0

    return start_time, end_time, round(confidence, 1)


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
