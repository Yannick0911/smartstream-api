"""Vision Processing Engine using OpenCV and EasyOCR.

Detects credits outro markers and post-credit scenes on CPU with spatial cropping,
downsampling, and explicit Python garbage collection memory management.
"""

import gc
import re
import subprocess
import cv2
import easyocr
import numpy as np

CREDIT_KEYWORDS = {
    "directed",
    "producer",
    "executive",
    "cast",
    "written",
    "music",
    "starring",
    "copyright",
    "editor",
    "director",
    "credits",
    "production",
}

INTRO_KEYWORDS = {
    "starring",
    "created",
    "executive",
    "producer",
    "written",
    "directed",
    "cast",
    "guest",
    "presents",
}

_READER = None

def _get_reader():
    """Lazy initialize and cache EasyOCR reader singleton to avoid reloading models."""
    global _READER
    if _READER is None:
        _READER = easyocr.Reader(["en", "fr"], gpu=False)
    return _READER


def _crop_and_resize_frame(frame: np.ndarray) -> np.ndarray:
    """Crop frame to bottom third (credits area) and resize width to max 640px."""
    h, w, _ = frame.shape
    cropped = frame[int(h * 0.66) : h, :]
    if w <= 640:
        return cropped

    scale = 640.0 / w
    new_h = int(cropped.shape[0] * scale)
    return cv2.resize(cropped, (640, new_h), interpolation=cv2.INTER_AREA)


def _contains_credit_text(reader: easyocr.Reader, frame: np.ndarray) -> bool:
    """Detect if frame contains scrolling credit keywords using EasyOCR."""
    processed = _crop_and_resize_frame(frame)
    results = reader.readtext(processed, detail=0)
    for text in results:
        words = text.lower().split()
        if any(w in CREDIT_KEYWORDS for w in words):
            return True
    return False


def check_intro_ocr_on_frame(video_path: str, timestamp_sec: float) -> bool:
    """Extract a single frame and check for intro keywords using EasyOCR."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return False
    
    cap.set(cv2.CAP_PROP_POS_MSEC, timestamp_sec * 1000.0)
    ret, frame = cap.read()
    cap.release()
    
    if not ret:
        return False
        
    reader = _get_reader()
    h, w, _ = frame.shape
    if w > 640:
        scale = 640.0 / w
        new_h = int(h * scale)
        frame = cv2.resize(frame, (640, new_h), interpolation=cv2.INTER_AREA)

    results = reader.readtext(frame, detail=0)
    for text in results:
        words = text.lower().split()
        if any(w in INTRO_KEYWORDS for w in words):
            return True
            
    return False


def _detect_motion(video_path: str, start_time: float, end_time: float) -> bool:
    """
    Anti-Overfitting Directive: Use universal mathematical variance (cv2.absdiff) 
    to distinguish static production logos from live-action scenes, instead of 
    relying on specific hardcoded time thresholds (like 15s) which fail on different media.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return False
        
    duration = end_time - start_time
    if duration <= 0:
        cap.release()
        return False
        
    step = duration / 6.0  # To get 5 spaced frames inside the interval
    frames = []
    
    for i in range(1, 6):
        cap.set(cv2.CAP_PROP_POS_MSEC, (start_time + i * step) * 1000.0)
        ret, frame = cap.read()
        if not ret:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        scale = 160.0 / max(1.0, float(w))
        small = cv2.resize(gray, (160, int(h * scale)), interpolation=cv2.INTER_AREA)
        frames.append(small)
        
    cap.release()
    
    if len(frames) < 2:
        return False
        
    diffs = []
    for i in range(len(frames) - 1):
        diff = cv2.absdiff(frames[i], frames[i+1])
        # Threshold to remove tiny compression noise
        _, thresh = cv2.threshold(diff, 10, 255, cv2.THRESH_BINARY)
        mean_val = np.mean(thresh)
        diffs.append(mean_val)
        
    std_dev = np.std(diffs)
    mean_diff = np.mean(diffs)
    
    return mean_diff > 2.0 or std_dev > 1.0


def _analyze_outro_frames(
    cap: cv2.VideoCapture,
    reader: easyocr.Reader,
    duration_sec: float,
    start_sec: float,
    video_path: str,
) -> tuple[float, bool, float | None]:
    """Sample frames at 2.5s interval to detect outro start and post-credit scene."""
    current_msec = start_sec * 1000.0
    end_msec = duration_sec * 1000.0
    step_msec = 2500.0

    outro_start: float | None = None
    last_credit_msec: float | None = None
    credit_detected_sequence = False

    while current_msec < end_msec:
        cap.set(cv2.CAP_PROP_POS_MSEC, current_msec)
        ret, frame = cap.read()
        if not ret:
            break

        try:
            if _contains_credit_text(reader, frame):
                timestamp = current_msec / 1000.0
                if outro_start is None:
                    outro_start = timestamp
                last_credit_msec = current_msec
                credit_detected_sequence = True
        finally:
            del frame
            gc.collect()

        current_msec += step_msec

    has_post_credits = False
    post_credits_start: float | None = None
    if credit_detected_sequence and last_credit_msec is not None:
        remaining_time = (end_msec - last_credit_msec) / 1000.0
        if remaining_time > 5.0:
            candidate_start = round((last_credit_msec / 1000.0) + 2.0, 2)
            has_post_credits = _detect_motion(video_path, candidate_start, duration_sec)
            if has_post_credits:
                post_credits_start = candidate_start

    final_outro_start = round(outro_start if outro_start is not None else max(0.0, duration_sec - 60.0), 2)
    return final_outro_start, has_post_credits, post_credits_start


def detect_outro_and_post_credits(video_path: str) -> dict:
    """Detect outro markers and post-credit scene using OpenCV and EasyOCR."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return {
            "start": 0.0,
            "end": 0.0,
            "confidence_score": 0.0,
            "has_post_credits_scene": False,
            "post_credits_start": None,
        }

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        total_frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
        duration_sec = total_frames / fps

        start_sec = max(0.0, duration_sec - 90.0)
        reader = _get_reader()

        outro_start, has_post, post_start = _analyze_outro_frames(cap, reader, duration_sec, start_sec, video_path)
        confidence = 90.0 if outro_start > 0 else 50.0

        return {
            "start": outro_start,
            "end": round(duration_sec, 2),
            "confidence_score": confidence,
            "has_post_credits_scene": has_post,
            "post_credits_start": post_start,
        }
    finally:
        cap.release()
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        gc.collect()


def find_candidate_blocks(video_path: str, search_window: int = 360) -> list[tuple[float, float]]:
    """Use FFmpeg to find black/silence blocks in initial video window that might delimit an intro."""
    cmd = [
        "ffmpeg",
        "-i", video_path,
        "-t", str(search_window),
        "-vf", "blackdetect=d=0.2:pix_th=0.1",
        "-af", "silencedetect=noise=-30dB:d=0.5",
        "-f", "null",
        "-"
    ]
    try:
        res = subprocess.run(cmd, stderr=subprocess.PIPE, text=True, check=False)
    except Exception:
        return []

    stderr = res.stderr
    breaks = [0.0]

    black_re = re.compile(r"black_end:\s*([0-9.]+)")
    silence_re = re.compile(r"silence_end:\s*([0-9.]+)")

    for line in stderr.splitlines():
        bm = black_re.search(line)
        if bm:
            breaks.append(float(bm.group(1)))
        sm = silence_re.search(line)
        if sm:
            breaks.append(float(sm.group(1)))

    breaks = sorted(list(set(breaks)))
    blocks = []
    start_t = 0.0
    for b in breaks:
        if b - start_t > 10.0:
            blocks.append((start_t, b))
        start_t = b

    return blocks


def calculate_cut_density(video_path: str, start_time: float, end_time: float) -> float:
    """Calculate the density of visual cuts in a video segment using OpenCV histograms."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return 0.0

    cap.set(cv2.CAP_PROP_POS_MSEC, start_time * 1000.0)
    cuts = 0
    prev_hist = None
    frames_processed = 0

    try:
        while True:
            current_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
            if current_msec > end_time * 1000.0:
                break

            ret, frame = cap.read()
            if not ret:
                break

            h, w, _ = frame.shape
            scale = 160.0 / max(1.0, float(w))
            new_h = int(h * scale)
            small_frame = cv2.resize(frame, (160, new_h), interpolation=cv2.INTER_AREA)

            hsv = cv2.cvtColor(small_frame, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [50, 60], [0, 180, 0, 256])
            cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)

            if prev_hist is not None:
                dist = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA)
                if dist > 0.4:
                    cuts += 1

            prev_hist = hist
            frames_processed += 1

            del frame
            del small_frame
            del hsv
            if frames_processed % 50 == 0:
                gc.collect()
    finally:
        cap.release()
        gc.collect()

    duration = end_time - start_time
    if duration <= 0:
        return 0.0
    return float(cuts) / duration

