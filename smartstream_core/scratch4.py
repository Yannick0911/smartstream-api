import sys
sys.path.insert(0, ".")
from src.services.vision_engine import get_video_duration, extract_phash_sequence, find_exact_cut

video_path = "/home/sycy0911/test1.mp4"
duration = get_video_duration(video_path)
start_time = max(0.0, duration - 120.0)

hashes = extract_phash_sequence(video_path, start_time, 120.0)

print(f"duration: {duration}")
for i in range(1, len(hashes)):
    diff = hashes[i] - hashes[i-1]
    if diff > 15:
        print(f"Cut at {start_time + i} with diff {diff}")

