import sys
sys.path.insert(0, ".")
from src.services.vision_engine import get_video_duration, find_exact_cut
import cv2
import numpy as np
import subprocess

def find_all_cuts(video_url: str, start_time: float, duration: float = 60.0):
    cmd = [
        "ffmpeg", "-y", "-ss", str(start_time), "-t", str(duration), "-i", video_url,
        "-vf", "fps=24,scale=320:180", "-f", "image2pipe", "-pix_fmt", "rgb24", "-vcodec", "rawvideo", "-"
    ]
    proc = subprocess.Popen(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_size = 320 * 180 * 3
    prev_gray = None
    frame_idx = 0
    cuts = []
    
    while True:
        raw = proc.stdout.read(frame_size)
        if len(raw) != frame_size: break
        img = np.frombuffer(raw, dtype=np.uint8).reshape((180, 320, 3))
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        if prev_gray is not None:
            diff = cv2.absdiff(gray, prev_gray)
            _, thresh = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
            score = float(np.sum(thresh)) / 255.0
            if score > 80.0:  # Noticeable cut threshold
                cuts.append((start_time + frame_idx / 24.0, score))
        prev_gray = gray
        frame_idx += 1
    proc.wait()
    return cuts

duration = get_video_duration("/home/sycy0911/test1.mp4")
print(f"duration: {duration}")
cuts = find_all_cuts("/home/sycy0911/test1.mp4", max(0.0, duration - 60.0), 60.0)
for c in cuts:
    print(f"Cut at {c[0]:.2f} with score {c[1]:.2f}")
