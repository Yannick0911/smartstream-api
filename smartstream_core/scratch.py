import sys
from src.services.audio_engine import generate_audio_fingerprint, smith_waterman
from src.services.vision_engine import get_video_duration, find_exact_cut

print("Durations:")
d1 = get_video_duration("/home/sycy0911/test1.mp4")
d2 = get_video_duration("/home/sycy0911/test2.mp4")
print(f"test1: {d1}, test2: {d2}")

print("Audio:")
seq1 = generate_audio_fingerprint("/home/sycy0911/test1.mp4")
seq2 = generate_audio_fingerprint("/home/sycy0911/test2.mp4")
print(f"Length of seq1: {len(seq1)}, seq2: {len(seq2)}")
start, end, conf = smith_waterman(seq1, seq2)
print(f"Intro match: start={start}, end={end}, conf={conf}")

print("Vision:")
exact = find_exact_cut("/home/sycy0911/test1.mp4", max(0.0, d1 - 60.0))
print(f"Outro cut found at: {exact} (window start was {max(0.0, d1 - 60.0)})")
