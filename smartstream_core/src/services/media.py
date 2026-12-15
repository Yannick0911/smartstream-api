"""FFmpeg/ffprobe access shared by the engines: probing, PTS-exact gray frames, mono PCM.

Every timestamp returned here lives on the player timeline: container PTS minus the
container start time. That is what an HTML5 <video> / hls.js `currentTime` reports for
MP4 (edit lists applied) and for HLS (first segment mapped to 0), so markers can be
compared to `currentTime` without any per-format fudge factor.

FFmpeg stays an isolated subprocess (argv list, no shell, hard timeouts) instead of an
in-process binding: a malformed stream can crash the decoder, never the worker.
"""

import itertools
import json
import re
import subprocess
import threading
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
PROBE_TIMEOUT = 30.0
# Decoding runs far faster than real time; this only bounds a wedged decoder.
DECODE_TIMEOUT_FACTOR = 0.5
DECODE_TIMEOUT_FLOOR = 60.0
# Pre-roll ladder for seeks that land late (MPEG-TS); the last rung decodes from the start.
PREROLL_STEPS = (4.0, 30.0, float("inf"))
_PTS = re.compile(rb"\bpts_time:\s*(-?[0-9.]+)")


class MediaError(Exception):
    """The media cannot be probed or decoded."""


@dataclass(frozen=True)
class MediaInfo:
    duration: float  # seconds of player timeline
    start_time: float  # container PTS that maps to currentTime == 0
    fps: float  # nominal video frame rate
    width: int
    height: int
    audio_start: float | None  # timeline position of the first audio sample; None: no audio


def _ratio(text: str | None) -> float:
    num, _, den = (text or "0/1").partition("/")
    try:
        return float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe(path: str) -> MediaInfo:
    cmd = [FFPROBE, "-v", "error", "-show_entries", "format=duration,start_time:stream=codec_type,"
           "width,height,avg_frame_rate,r_frame_rate,start_time", "-of", "json", path]  # fmt: skip
    try:
        out = subprocess.run(cmd, capture_output=True, check=True, timeout=PROBE_TIMEOUT).stdout
        data = json.loads(out)
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        raise MediaError("Media could not be probed") from exc

    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    fmt = data.get("format", {})
    try:
        duration = float(fmt["duration"])
    except (KeyError, ValueError) as exc:
        raise MediaError("Media has no duration") from exc
    if video is None or not 0 < duration < 1e6:
        raise MediaError("Media has no decodable video stream")
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    # Frames are rescaled to a fixed width: an absurd aspect ratio would mean gigabyte frames.
    if not (width > 0 and height > 0 and 1 / 8 <= width / height <= 8):
        raise MediaError("Media has an unsupported frame size")
    fps = _ratio(video.get("avg_frame_rate")) or _ratio(video.get("r_frame_rate")) or 25.0
    start_time = float(fmt.get("start_time") or 0.0)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return MediaInfo(
        duration=duration,
        start_time=start_time,
        fps=fps,
        width=width,
        height=height,
        audio_start=None if audio is None else float(audio.get("start_time") or start_time) - start_time,
    )


def _timeout(duration: float) -> float:
    return max(DECODE_TIMEOUT_FLOOR, duration * DECODE_TIMEOUT_FACTOR)


def gray_frames(
    path: str, info: MediaInfo, start: float, duration: float, width: int, fps: float | None = None
) -> Iterator[tuple[float, np.ndarray]]:
    """Yield (timeline_seconds, HxW uint8) frames whose timestamp lies in [start, start + duration).

    fps=None keeps every native frame (frame-exact refinement); otherwise frames are
    resampled on a regular grid. FFmpeg's own seek trimming is not trusted: on MPEG-TS it
    can land on the keyframe *after* the target and silently drop frames. We pre-roll,
    keep real PTS (-copyts) and trim here; a late landing retries with a wider pre-roll.
    """
    start = max(0.0, start)
    end = start + duration
    tolerance = 1.0 / (fps or info.fps)
    for preroll in PREROLL_STEPS:
        seek = max(0.0, start - preroll)
        frames = _decode(path, info, seek, end - seek, width, fps)
        first = next(frames, None)
        if first is None:
            return
        if first[0] > start + tolerance and seek > 0.0:
            frames.close()
            continue
        for stamp, frame in itertools.chain([first], frames):
            if stamp >= end:
                break
            if stamp >= start - 1e-6:
                yield stamp, frame
        frames.close()
        return


def _decode(
    path: str, info: MediaInfo, seek: float, span: float, width: int, fps: float | None
) -> Iterator[tuple[float, np.ndarray]]:
    height = max(2, round(info.height * width / info.width / 2) * 2)
    rate = [f"fps={fps:g}:round=near"] if fps else []
    graph = ",".join([*rate, f"scale={width}:{height}:flags=area", "format=gray", "showinfo"])
    # No -t: after a keyframe seek it counts from the landing keyframe, not from `seek`.
    # The consumer stops reading at the window end and closing the generator kills FFmpeg.
    cmd = [
        FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "info", "-noaccurate_seek",
        "-ss", f"{seek:.6f}", "-copyts", "-i", path,
        "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", graph, "-fps_mode", "passthrough", "-f", "rawvideo", "-",
    ]  # fmt: skip
    frame_bytes = width * height
    stamps: list[float] = []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def read_stamps() -> None:
        for line in proc.stderr:  # type: ignore[union-attr]
            if b"showinfo" in line and (match := _PTS.search(line)):
                stamps.append(float(match.group(1)) - info.start_time)

    reader = threading.Thread(target=read_stamps, daemon=True)
    reader.start()
    timer = threading.Timer(_timeout(span), proc.kill)
    timer.start()
    pending: deque[np.ndarray] = deque()
    emitted = 0
    try:
        # Output frame i pairs with the i-th showinfo stamp, which may trail its pixels slightly.
        while len(chunk := proc.stdout.read(frame_bytes)) == frame_bytes:  # type: ignore[union-attr]
            pending.append(np.frombuffer(chunk, np.uint8).reshape(height, width))
            while pending and len(stamps) > emitted:
                yield stamps[emitted], pending.popleft()
                emitted += 1
        proc.wait()
        reader.join(timeout=5.0)
        while pending and len(stamps) > emitted:
            yield stamps[emitted], pending.popleft()
            emitted += 1
    finally:
        timer.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def pcm(path: str, info: MediaInfo, seconds: float, rate: int) -> np.ndarray:
    """Mono float32 PCM of the first `seconds` of audio; sample i plays at audio_start + i / rate.

    Decoding from the first packet (no seek) keeps the sample clock exact; FFmpeg's
    resampler band-limits before decimation.
    """
    if info.audio_start is None:
        raise MediaError("Media has no audio stream")
    cmd = [
        FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-i", path, "-t", f"{seconds:.6f}",
        "-map", "0:a:0", "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-",
    ]  # fmt: skip
    try:
        out = subprocess.run(cmd, capture_output=True, check=True, timeout=_timeout(seconds)).stdout
    except (subprocess.SubprocessError, OSError) as exc:
        raise MediaError("Audio could not be decoded") from exc
    return np.frombuffer(out, dtype=np.float32)
