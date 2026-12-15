"""Engine guarantees, checked against media whose truth is known to the frame / sample.

The media are generated here with FFmpeg (a few seconds each), so the checks run on the
real decode path: container timestamps, seeking, codecs, resampling.
"""

import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from src.services import audio_engine as ae
from src.services import vision_engine as ve
from src.services.media import MediaError, gray_frames, probe

FFMPEG = shutil.which("ffmpeg")
FONT = (
    subprocess.run(["fc-match", "-f", "%{file}", "sans"], capture_output=True, text=True).stdout
    if shutil.which("fc-match")
    else ""
)
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="ffmpeg not installed")


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


# --- Timeline: frames carry their exact presentation time ---------------------------------


@needs_ffmpeg
@pytest.mark.parametrize("container", ["mp4", "ts"])
def test_frames_are_pts_exact_after_any_seek(tmp_path: Path, container: str) -> None:
    """Frame n is encoded with luma 20 + 8 * (n mod 25): every yielded (time, frame) must agree.

    The MPEG-TS variant starts its clock at 11.4 s and seeks land mid-GOP, the two traps
    where FFmpeg's own seek trimming drops frames.
    """
    fps = Fraction(24000, 1001)
    mp4 = tmp_path / "count.mp4"
    _ffmpeg("-f", "lavfi", "-i", f"color=black:s=160x96:r={fps}:d=40,format=gray,geq=lum='8*mod(N\\,25)+20'",
            "-c:v", "libx264", "-bf", "3", "-g", "48", "-qp", "0", "-pix_fmt", "yuv420p", str(mp4))  # fmt: skip
    path = mp4
    if container == "ts":
        path = tmp_path / "count.ts"
        _ffmpeg("-i", str(mp4), "-c", "copy", "-output_ts_offset", "10", str(path))
    info = probe(str(path))
    for start in (0.0, 17.3, 31.99, 38.5):
        got = list(gray_frames(str(path), info, start, 1.0, 64))
        first = int(np.ceil(Fraction(start).limit_denominator(1000) * fps))
        assert round(got[0][0] * float(fps)) == first, f"first frame after seek {start}"
        for stamp, frame in got:
            index = round(stamp * float(fps))
            assert abs(stamp - index / float(fps)) < 1e-4
            assert round((float(frame.mean()) - 20) / 8) == index % 25


# --- Credits: segmentation logic -----------------------------------------------------------


def test_max_subarray_matches_brute_force() -> None:
    rng = np.random.default_rng(1)
    for _ in range(200):
        values = rng.normal(size=int(rng.integers(1, 40)))
        start, end, total = ve.max_subarray(values)
        best = max(values[i:j].sum() for i in range(len(values)) for j in range(i + 1, len(values) + 1))
        assert total == pytest.approx(best)
        assert values[start:end].sum() == pytest.approx(best)


def _frames(spec: list[tuple[float, float, float, float]], fps: float = ve.COARSE_FPS) -> list[ve.FrameFeatures]:
    """spec: (seconds, luma, text, residual) segments."""
    out, t = [], 0.0
    for seconds, luma, text, residual in spec:
        for _ in range(int(seconds * fps)):
            out.append(ve.FrameFeatures(t, luma, text, residual))
            t += 1.0 / fps
    return out


STORY = (60, 80, 0.0, 0.3)
BLACK = (2, 0.5, 0.0, 0.0)
ROLL = (90, 8, 0.05, 0.005)


def test_roll_after_black_is_found_and_bounded() -> None:
    feats = _frames([STORY, BLACK, ROLL])
    start, end, _ = ve.locate_credits(feats)
    assert feats[start].time == pytest.approx(62.0)
    assert end == len(feats)


def test_no_text_means_no_credits_even_when_dark_and_still() -> None:
    night = (300, 10, 0.0, 0.001)  # a long static night shot: the regime-B trap
    assert ve.locate_credits(_frames([STORY, night, STORY])) is None


def test_on_screen_text_in_the_story_is_not_bridged_into_the_roll() -> None:
    sign = (10, 70, 0.03, 0.01)  # a legible sign or screen, static, inside the story
    feats = _frames([STORY, sign, (18, 70, 0.0, 0.02), BLACK, ROLL])
    start, _, _ = ve.locate_credits(feats)
    assert feats[start].time == pytest.approx(60 + 10 + 18 + 2)


def test_weak_part_of_a_roll_that_opens_on_black_is_kept() -> None:
    # Cards over artwork (weak evidence) open the roll on black, the strong crawl follows.
    cards = (6, 20, 0.04, 0.0)
    art = (60, 90, 0.004, 0.03)
    feats = _frames([STORY, BLACK, cards, art, ROLL])
    start, _, _ = ve.locate_credits(feats)
    assert feats[start].time == pytest.approx(62.0)


def test_post_credits_scene_needs_story_motion_and_length() -> None:
    feats = _frames([STORY, BLACK, ROLL, BLACK, (40, 90, 0.002, 0.3)])
    start, end, _ = ve.locate_credits(feats)
    post = ve._post_credits_start(feats, start, end, ve.COARSE_FPS)
    # Coarse anchor: the black before the scene; refine_scene_start then finds its first frame.
    assert post is not None and 60 + 2 + 90 <= feats[post].time <= 60 + 2 + 90 + 2
    logo = _frames([STORY, BLACK, ROLL, BLACK, (8, 120, 0.0, 0.3)])  # studio bumper
    start, end, _ = ve.locate_credits(logo)
    assert ve._post_credits_start(logo, start, end, ve.COARSE_FPS) is None


def test_fade_from_black_starts_at_first_lifted_frame() -> None:
    lumas = [0.0] * 5 + [0.1, 0.3, 0.6, 0.9] + [1.2] * 5
    texts = [0.0] * 9 + [0.03] * 5
    frames = [ve.FrameFeatures(i / 25, lu, tx, 0.001) for i, (lu, tx) in enumerate(zip(lumas, texts, strict=True))]
    assert ve.refine_start(frames, frames[11].time) == pytest.approx(5 / 25)


# --- Credits: end to end on generated media ------------------------------------------------


@needs_ffmpeg
@pytest.mark.skipif(not FONT, reason="no font for drawtext")
@pytest.mark.parametrize("fps", ["25", "30000/1001"])
def test_credits_start_is_frame_exact(tmp_path: Path, fps: str) -> None:
    rate = Fraction(fps)
    story_frames, black_frames = int(14 * rate), int(1 * rate)
    names = tmp_path / "names.txt"
    names.write_text("\n".join(f"Role {i}    Firstname Lastname" for i in range(40)))
    graph = (
        f"gradients=s=640x360:r={fps}:speed=0.05,trim=end_frame={story_frames},setpts=N/({fps})/TB[s];"
        f"color=black:s=640x360:r={fps},trim=end_frame={black_frames},setpts=N/({fps})/TB[b];"
        f"color=black:s=640x360:r={fps}:d=14,drawtext=fontfile={FONT}:fontsize=18:fontcolor=white:"
        f"textfile={names}:line_spacing=9:x=(w-tw)/2:y=0.3*h-t*40[c];"
        "[s][b][c]concat=n=3:v=1:a=0,format=yuv420p[v]"
    )
    path = tmp_path / "episode.mp4"
    _ffmpeg("-filter_complex", graph, "-map", "[v]", "-c:v", "libx264", "-preset", "ultrafast", "-r", fps, str(path))
    result = ve.detect_outro_and_post_credits(str(path))
    assert round(result["start"] * float(rate)) == story_frames + black_frames
    assert result["has_post_credits_scene"] is False


@needs_ffmpeg
def test_no_credits_is_reported_as_unavailable(tmp_path: Path) -> None:
    path = tmp_path / "story.mp4"
    _ffmpeg("-f", "lavfi", "-i", "gradients=s=640x360:r=25:d=30:speed=0.05", "-c:v", "libx264", "-preset",
            "ultrafast", "-pix_fmt", "yuv420p", str(path))  # fmt: skip
    result = ve.detect_outro_and_post_credits(str(path))
    assert result["start"] == 0.0 and result["confidence_score"] == 0.0


# --- Intro: sample-exact alignment ---------------------------------------------------------


def test_shared_passage_edges_are_sub_millisecond() -> None:
    """Random intro, random placement, gain and 20 dB of independent "codec" noise on the copy."""
    rng = np.random.default_rng(7)
    noise = lambda seconds, level=0.1: rng.standard_normal(int(seconds * ae.RATE)) * level  # noqa: E731
    for _ in range(12):
        intro = noise(rng.uniform(8, 60))
        before_a, before_b, gain = rng.uniform(0, 200), rng.uniform(0, 200), rng.uniform(0.3, 2.0)
        a = np.concatenate([noise(before_a), intro, noise(100)]).astype(np.float32)
        copy = gain * intro + noise(len(intro) / ae.RATE, 0.01 * gain)
        b = np.concatenate([noise(before_b), copy, noise(150)]).astype(np.float32)
        start, end, _ = ae.align_intro(a, b)
        truth = int(before_a * ae.RATE)
        assert abs(start - truth) <= 8  # 1 ms
        assert abs(end - truth - len(intro)) <= 8


def test_unrelated_episodes_share_no_intro() -> None:
    rng = np.random.default_rng(3)
    a = (rng.standard_normal(ae.RATE * 120) * 0.1).astype(np.float32)
    b = (rng.standard_normal(ae.RATE * 120) * 0.1).astype(np.float32)
    assert ae.align_intro(a, b) is None


@needs_ffmpeg
def test_intro_survives_different_codecs_and_rates(tmp_path: Path) -> None:
    rng = np.random.default_rng(11)
    intro = rng.standard_normal(48000 * 20) * 0.1

    def make(name: str, before: float, codec: list[str]) -> Path:
        noise = rng.standard_normal(int(48000 * (before + 30))) * 0.1
        audio = np.concatenate([noise[: int(48000 * before)], intro, noise[int(48000 * before) :]])
        raw = tmp_path / f"{name}.f32"
        raw.write_bytes(audio.astype(np.float32).tobytes())
        out = tmp_path / f"{name}.mp4"
        _ffmpeg("-f", "lavfi", "-i", "color=black:s=64x36:r=25", "-f", "f32le", "-ar", "48000", "-ac", "1", "-i",
                str(raw), "-shortest", "-c:v", "libx264", "-preset", "ultrafast", *codec, str(out))  # fmt: skip
        return out

    current = make("current", 31.25, ["-c:a", "aac", "-b:a", "128k"])
    previous = make("previous", 77.5, ["-c:a", "aac", "-b:a", "64k", "-ar", "22050"])
    markers = ae.detect_intro(str(current), str(previous))
    assert markers["start"] == pytest.approx(31.25, abs=0.002)
    assert markers["end"] == pytest.approx(51.25, abs=0.002)


@needs_ffmpeg
def test_hostile_frame_geometry_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "sliver.mp4"
    _ffmpeg("-f", "lavfi", "-i", "color=black:s=16x1024:r=5:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path))
    with pytest.raises(MediaError):
        probe(str(path))
