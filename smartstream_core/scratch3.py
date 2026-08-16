import sys

sys.path.insert(0, ".")
from src.services.vision_engine import extract_phash_sequence, find_exact_cut, get_video_duration

video_path = "/home/sycy0911/test1.mp4"
duration = get_video_duration(video_path)
start_time = max(0.0, duration - 120.0)

print(f"Extracting pHash from {start_time} to {duration}")
hashes = extract_phash_sequence(video_path, start_time, 120.0)

max_diff = 0
best_i = 0
for i in range(1, len(hashes)):
    diff = hashes[i] - hashes[i-1]
    if diff > max_diff:
        max_diff = diff
        best_i = i

approx_time = start_time + best_i
print(f"pHash max diff {max_diff} at {approx_time}")

exact = find_exact_cut(video_path, approx_time)
print(f"Exact cut found at {exact}")
