import sys

sys.path.insert(0, ".")
import numpy as np

from src.services.audio_engine import generate_audio_fingerprint


def smith_waterman_tuned(seq1: list[int], seq2: list[int], match=2, mismatch=-2, gap=-2, threshold_bits=10) -> tuple[float, float, float]:
    n, m = len(seq1), len(seq2)
    if n == 0 or m == 0: return 0.0, 0.0, 0.0
    a1 = np.array(seq1, dtype=np.uint32)
    a2 = np.array(seq2, dtype=np.uint32)
    xor_matrix = np.bitwise_xor(a1[:, None], a2[None, :])
    x = xor_matrix
    x = x - ((x >> 1) & 0x55555555)
    x = (x & 0x33333333) + ((x >> 2) & 0x33333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F
    x = x + (x >> 8)
    x = x + (x >> 16)
    distances = x & 0x0000003F
    scores = np.where(distances <= threshold_bits, match, mismatch)
    H = np.zeros((n + 1, m + 1), dtype=np.int32)
    max_score, max_i, max_j = 0, 0, 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            diag = H[i-1, j-1] + scores[i-1, j-1]
            up = H[i-1, j] + gap
            left = H[i, j-1] + gap
            v = max(0, diag, up, left)
            H[i, j] = v
            if v > max_score:
                max_score = v
                max_i, max_j = i, j
    if max_score == 0: return 0.0, 0.0, 0.0
    i, j = max_i, max_j
    while i > 0 and j > 0 and H[i, j] > 0:
        if H[i, j] == H[i-1, j-1] + scores[i-1, j-1]: i -= 1; j -= 1
        elif H[i, j] == H[i-1, j] + gap: i -= 1
        else: j -= 1
    start_idx, end_idx = i, max_i
    rate = 0.1238
    start_time = round(start_idx * rate, 2)
    end_time = round(end_idx * rate, 2)
    expected_score = (end_idx - start_idx) * match
    confidence = min(100.0, max(0.0, (max_score / (expected_score + 1e-6)) * 100.0))
    return start_time, end_time, round(confidence, 1)

seq1 = generate_audio_fingerprint("/home/sycy0911/test1.mp4")
seq2 = generate_audio_fingerprint("/home/sycy0911/test2.mp4")

for threshold in [8, 10, 12]:
    for penalty in [-1, -2, -3]:
        s, e, c = smith_waterman_tuned(seq1, seq2, match=2, mismatch=penalty, gap=penalty, threshold_bits=threshold)
        print(f"thresh={threshold}, penalty={penalty} => start={s}, end={e}, conf={c}, length={e-s:.2f}")
