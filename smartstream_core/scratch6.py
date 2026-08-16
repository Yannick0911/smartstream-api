import sys

sys.path.insert(0, ".")
from src.services.vision_engine import find_exact_cut, get_video_duration

video_path = "/home/sycy0911/test1.mp4"
duration = get_video_duration(video_path)
start_time = max(0.0, duration - 60.0)

exact = find_exact_cut(video_path, start_time, 60.0)
print(f"Exact cut found at {exact} for duration {duration}")

