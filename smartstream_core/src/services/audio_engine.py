"""Audio Processing Engine using FFmpeg and Librosa.

Provides FFmpeg audio stream extraction and Librosa spectrogram cross-correlation
for intro skip marker detection.
"""

import os
import subprocess

import librosa
import numpy as np


def extract_audio(video_path: str, output_wav_path: str) -> bool:
    """Extract audio track from video to 16kHz mono WAV using FFmpeg system binary."""
    if not os.path.exists(video_path):
        return False

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        video_path,
        "-vn",
        "-acodec",
        "pcm_s16le",
        "-ac",
        "1",
        "-ar",
        "16000",
        output_wav_path,
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return res.returncode == 0
    except (subprocess.SubprocessError, OSError):
        return False


def _compute_spectrogram(wav_path: str) -> np.ndarray:
    """Load audio file and compute normalized STFT magnitude spectrogram."""
    y, _ = librosa.load(wav_path, sr=16000)
    stft = np.abs(librosa.stft(y))
    return librosa.util.normalize(stft)


def _compute_cross_correlation(spec_curr: np.ndarray, spec_prev: np.ndarray) -> tuple[float, float, float]:
    """Compute cross-correlation over time frames to find matching intro timestamps."""
    energy_curr = np.mean(spec_curr, axis=0)
    energy_prev = np.mean(spec_prev, axis=0)
    sample_window = energy_prev[: min(len(energy_prev), 300)]

    corr = np.correlate(energy_curr, sample_window, mode="valid")
    if len(corr) == 0:
        return 0.0, 0.0, 0.0

    best_frame = int(np.argmax(corr))
    max_val = float(corr[best_frame])
    norm_factor = float(np.linalg.norm(energy_curr[best_frame : best_frame + len(sample_window)]) or 1.0)
    confidence = min(100.0, max(0.0, (max_val / (norm_factor + 1e-6)) * 100.0))

    start_sec = round(best_frame * 512 / 16000, 2)
    end_sec = round(start_sec + (len(sample_window) * 512 / 16000), 2)

    return start_sec, end_sec, round(confidence, 1)


def detect_intro(current_episode_wav: str, previous_episode_wav: str | None = None) -> dict[str, float]:
    """Detect intro skip markers by comparing current and previous episode audio spectrograms."""
    if not previous_episode_wav or not os.path.exists(current_episode_wav) or not os.path.exists(previous_episode_wav):
        return {"start": 0.0, "end": 0.0, "confidence_score": 0.0}

    try:
        spec_curr = _compute_spectrogram(current_episode_wav)
        spec_prev = _compute_spectrogram(previous_episode_wav)
        start, end, confidence = _compute_cross_correlation(spec_curr, spec_prev)

        return {"start": start, "end": end, "confidence_score": confidence}
    except Exception:
        return {"start": 0.0, "end": 0.0, "confidence_score": 0.0}
