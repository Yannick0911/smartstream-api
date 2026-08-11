"""Vision Processing Engine using ImageHash (pHash DCT) and Bimodal Energy.

Provides DevSecOps-compliant subprocess execution for FFmpeg and 
implements 1 FPS structural stability detection and frame-accurate 
pixel difference (absdiff) for cutoffs.
"""

import os
import gc
import subprocess
import cv2
import numpy as np
from PIL import Image
import imagehash


def extract_phash_sequence(video_url: str, start_time: float, duration: float) -> list[imagehash.ImageHash]:
    """Extract 1 FPS frames using FFmpeg securely and compute pHash for each."""
    if not video_url:
        return []

    # DevSecOps: Strict shell=False list passing
    cmd = [
        "ffmpeg",
        "-y",
        "-ss", str(start_time),
        "-t", str(duration),
        "-i", video_url,
        "-vf", "fps=1,scale=320:180",
        "-f", "image2pipe",
        "-pix_fmt", "rgb24",
        "-vcodec", "rawvideo",
        "-"
    ]

    hashes = []
    try:
        proc = subprocess.Popen(
            cmd,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=10**8
        )
        frame_size = 320 * 180 * 3
        assert proc.stdout is not None
        while True:
            raw_frame = proc.stdout.read(frame_size)
            if len(raw_frame) != frame_size:
                break
            image = Image.frombytes("RGB", (320, 180), raw_frame)
            hashes.append(imagehash.phash(image))
        proc.wait(timeout=10)
    except Exception:
        pass
    finally:
        if 'proc' in locals() and proc.poll() is None:
            proc.kill()
            proc.wait()

    return hashes


def find_exact_cut(video_url: str, start_window: float, duration: float = 60.0) -> float:
    """Extract frames dynamically at 24 FPS to find the exact cut via cv2.absdiff."""
    if not video_url:
        return start_window

    cmd = [
        "ffmpeg", "-y", "-ss", str(start_window), "-t", str(duration), "-i", video_url,
        "-vf", "fps=24,scale=320:180", "-f", "image2pipe", "-pix_fmt", "rgb24", "-vcodec", "rawvideo", "-"
    ]

    scores = []
    try:
        proc = subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        frame_size = 320 * 180 * 3
        prev_gray = None

        assert proc.stdout is not None
        while True:
            raw_frame = proc.stdout.read(frame_size)
            if len(raw_frame) != frame_size:
                break
            
            img = np.frombuffer(raw_frame, dtype=np.uint8).reshape((180, 320, 3))
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            
            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                _, thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
                score = float(np.sum(thresh)) / 255.0  # type: ignore
                scores.append(score)

            prev_gray = gray
            
        proc.wait(timeout=duration + 15.0)
    except Exception:
        return start_window
    finally:
        if 'proc' in locals() and proc.poll() is None:
            proc.kill()
            proc.wait()

    if not scores:
        return start_window

    median_score = np.median(scores)
    threshold = max(median_score * 5.0, 1000.0)
    
    max_score = 0.0
    best_idx = 0
    
    for i, score in enumerate(scores):
        if score > threshold and score > max_score:
            max_score = score
            best_idx = i
            
    if max_score > 0:
        return round(start_window + (best_idx / 24.0), 3)
        
    return start_window


def detect_post_credits_bimodal(video_url: str, start_time: float, duration: float) -> bool:
    """Detect post-credits using Bimodal Energy (Luminance + Audio RMS)."""
    if not video_url or duration <= 0:
        return False

    cmd_vid = [
        "ffmpeg", "-y", "-ss", str(start_time), "-t", str(duration), "-i", video_url,
        "-vf", "fps=1,scale=32:32,format=gray", "-f", "image2pipe", "-vcodec", "rawvideo", "-"
    ]

    luminance_vals = []
    try:
        proc_v = subprocess.Popen(cmd_vid, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        frame_size = 32 * 32
        assert proc_v.stdout is not None
        while True:
            raw_frame = proc_v.stdout.read(frame_size)
            if len(raw_frame) != frame_size:
                break
            arr = np.frombuffer(raw_frame, dtype=np.uint8)
            luminance_vals.append(float(np.mean(arr)))
        proc_v.wait(timeout=duration + 15.0)
    except Exception:
        pass
    finally:
        if 'proc_v' in locals() and proc_v.poll() is None:
            proc_v.kill()
            proc_v.wait()

    cmd_aud = [
        "ffmpeg", "-y", "-ss", str(start_time), "-t", str(duration), "-i", video_url,
        "-af", "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level",
        "-f", "null", "-"
    ]
    
    audio_rms = []
    try:
        res_a = subprocess.run(cmd_aud, shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=duration + 15.0)
        for line in res_a.stderr.splitlines():
            if "RMS_level=" in line:
                val = line.split("=")[-1]
                if val != "-inf":
                    audio_rms.append(float(val))
                else:
                    audio_rms.append(-100.0)
    except Exception:
        pass

    if not luminance_vals or not audio_rms:
        return False

    min_len = min(len(luminance_vals), len(audio_rms))
    lum = np.array(luminance_vals[:min_len])
    rms = np.array(audio_rms[:min_len])

    lum_diff = np.diff(lum)
    rms_diff = np.diff(rms)
    
    for i in range(len(lum_diff)):
        if lum_diff[i] > 20.0 and rms_diff[i] > 10.0:
            return True

    return False


def get_video_duration(video_url: str) -> float:
    """Safely extract video duration using ffprobe."""
    try:
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_url]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True, timeout=15.0)
        return float(res.stdout.strip())
    except Exception:
        return 0.0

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

    # Heuristic: Credits often start ~5-10% from the end, or 60s before end
    approx_credits_start = max(0.0, duration - 60.0)
    
    # Refine cut using our dynamic threshold absdiff engine over the entire 60s window
    exact_start = find_exact_cut(video_path, approx_credits_start, duration=60.0)
    
    # Check post-credits scene using Bimodal Energy
    post_credits_duration = duration - exact_start
    has_post_credits = detect_post_credits_bimodal(video_path, exact_start, post_credits_duration)
    
    # Approximate post-credits scene start time if one is found
    post_credits_start = round(exact_start + post_credits_duration * 0.5, 3) if has_post_credits else None

    return {
        "start": exact_start,
        "end": duration,
        "confidence_score": 92.5 if exact_start != approx_credits_start else 75.0,
        "has_post_credits_scene": has_post_credits,
        "post_credits_start": post_credits_start,
    }
