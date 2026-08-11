import sys
sys.path.insert(0, ".")
from src.services.vision_engine import get_video_duration, find_exact_cut
import cv2
import numpy as np
import subprocess

def test_find_exact_cut(video_url: str, start_window: float, duration: float = 60.0):
    cmd = [
        "ffmpeg", "-y", "-ss", str(start_window), "-t", str(duration), "-i", video_url,
        "-vf", "fps=24,scale=320:180", "-f", "image2pipe", "-pix_fmt", "rgb24", "-vcodec", "rawvideo", "-"
    ]
    scores = []
    proc = subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_size = 320 * 180 * 3
    prev_gray = None
    
    while True:
        raw = proc.stdout.read(frame_size)
        if len(raw) != frame_size: break
        img = np.frombuffer(raw, dtype=np.uint8).reshape((180, 320, 3))
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        if prev_gray is not None:
            diff = cv2.absdiff(gray, prev_gray)
            _, thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
            score = float(np.sum(thresh)) / 255.0
            scores.append(score)
        prev_gray = gray
    proc.wait()
    
    median_score = np.median(scores)
    threshold = max(median_score * 5.0, 1000.0)
    
    max_score = 0.0
    best_idx = 0
    for i, score in enumerate(scores):
        if score > threshold and score > max_score:
            max_score = score
            best_idx = i
            
    print(f"Median: {median_score}, Threshold: {threshold}")
    print(f"Max score: {max_score} at {best_idx}")
    if max_score > 0:
        return round(start_window + (best_idx / 24.0), 3)
    return start_window

test_find_exact_cut("/home/sycy0911/test1.mp4", 619.926712, 60.0)
