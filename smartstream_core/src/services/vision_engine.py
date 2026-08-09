"""Vision Processing Engine using OpenCV and EasyOCR.

Detects credits outro markers and post-credit scenes on CPU with spatial cropping,
downsampling, and explicit Python garbage collection memory management.
"""

import gc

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


def _analyze_outro_frames(
    cap: cv2.VideoCapture,
    reader: easyocr.Reader,
    duration_sec: float,
    start_sec: float,
) -> tuple[float, bool, float | None]:
    """Sample frames at 2s interval to detect outro start and post-credit scene."""
    current_msec = start_sec * 1000.0
    end_msec = duration_sec * 1000.0
    step_msec = 2000.0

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
        if remaining_time >= 5.0:
            has_post_credits = True
            post_credits_start = round((last_credit_msec / 1000.0) + 2.0, 2)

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

        start_sec = max(0.0, duration_sec - 420.0)
        reader = easyocr.Reader(["en", "fr"], gpu=False)

        outro_start, has_post, post_start = _analyze_outro_frames(cap, reader, duration_sec, start_sec)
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

