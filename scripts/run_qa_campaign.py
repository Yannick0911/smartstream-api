#!/usr/bin/env python3
"""Automated execution of the live-action QA crash-test protocol (QA_CRASH_TEST.md).

Locks the environment (section 2), loads the operator ground truth (section 4),
runs Scenario 1 over the six-media corpus (section 5) and Scenario 2 on LA-02
against LA-01 (section 6), arbitrates the GO/NO-GO rule (section 7) with the
defect taxonomy (section 8), then emits the JSON record set (section 9) and a
full console report.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CORE_ROOT = PROJECT_ROOT / "smartstream_core"
sys.path.insert(0, str(CORE_ROOT))

# ruff: noqa: E402
from src.services import audio_engine as ae
from src.services import vision_engine as ve

T = TypeVar("T")

CORPUS_DIR = PROJECT_ROOT / "tests" / "fixtures" / "qa_corpus"
GROUND_TRUTH_CANDIDATES = (
    CORPUS_DIR / "ground_truth.json",
    PROJECT_ROOT / "tests" / "fixtures" / "ground_truth.json",
)
MEDIA_ORDER = ("LA-01", "LA-02", "LA-03", "LA-04", "LA-05", "LA-06")
NIGHT_TRAP_MEDIA = "LA-04"
S2_CURRENT_MEDIA = "LA-02"
S2_PREVIOUS_MEDIA = "LA-01"

OUTRO_CONFORM_S = 2.0
OUTRO_DEGRADED_S = 5.0
INTRO_CONFORM_S = 2.0
INTRO_DEGRADED_S = 4.0
FALSE_CERTAINTY_SCORE = 92.5
FALSE_CERTAINTY_ERROR_S = 5.0
DEFAULT_OPERATOR_UNCERTAINTY_S = 1.0
LOAD_AVERAGE_CEILING = 0.5
RSS_SAMPLE_INTERVAL_S = 0.25
CONSOLE_WIDTH = 118

_TIME_PATTERN = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$")
_PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")


# --------------------------------------------------------------------------------------
# Step 1 - Time conversion utility
# --------------------------------------------------------------------------------------

def parse_time(time_str: str | float | None) -> float | None:
    """Convert a "MM:SS" / "HH:MM:SS" literal or a raw numeric value into absolute seconds."""
    if time_str is None:
        return None
    if isinstance(time_str, (int, float)):
        return float(time_str)

    raw = time_str.strip()
    if not raw:
        return None

    match = _TIME_PATTERN.match(raw)
    if match is not None:
        hours, minutes, seconds = match.groups()
        return float(hours or 0) * 3600.0 + float(minutes) * 60.0 + float(seconds)

    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"Unparsable time literal: {time_str!r}") from exc


def format_time(seconds: float | None) -> str:
    """Render absolute seconds back into the HH:MM:SS.mmm operator notation."""
    if seconds is None:
        return "-"
    sign = "-" if seconds < 0 else ""
    total = abs(seconds)
    hours, remainder = divmod(total, 3600.0)
    minutes, secs = divmod(remainder, 60.0)
    return f"{sign}{int(hours):02d}:{int(minutes):02d}:{secs:06.3f}"


# --------------------------------------------------------------------------------------
# Step 2 - Environment lock
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class EnvironmentLock:
    """Section 2 invariants captured before any measurement."""

    commit: str
    worktree_dirty: list[str]
    ffmpeg: str
    fpcalc: str
    opencv: str
    numpy: str
    cpu_logical: str
    memory_total_gb: str
    load_average: float
    uptime: str

    @property
    def load_compliant(self) -> bool:
        return self.load_average < LOAD_AVERAGE_CEILING

    def to_dict(self) -> dict[str, Any]:
        return {
            "commit": self.commit,
            "worktree_clean": not self.worktree_dirty,
            "worktree_dirty_entries": self.worktree_dirty,
            "ffmpeg": self.ffmpeg,
            "fpcalc": self.fpcalc,
            "opencv": self.opencv,
            "numpy": self.numpy,
            "cpu_logical": self.cpu_logical,
            "memory_total_gb": self.memory_total_gb,
            "load_average": round(self.load_average, 3),
            "load_average_ceiling": LOAD_AVERAGE_CEILING,
            "load_compliant": self.load_compliant,
            "uptime": self.uptime,
        }


def _run_command(cmd: list[str], timeout: float = 15.0) -> str:
    """Execute a probe command with strict shell=False passing and bounded runtime."""
    try:
        res = subprocess.run(
            cmd, shell=False, check=False, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, timeout=timeout,
        )
    except (subprocess.SubprocessError, OSError):
        return "UNAVAILABLE"
    return res.stdout.strip()


def _first_line(text: str) -> str:
    return text.splitlines()[0].strip() if text else "UNAVAILABLE"


def _memory_total_gb() -> str:
    """Extract the total column of `free -g`."""
    output = _run_command(["free", "-g"])
    for line in output.splitlines():
        if line.lower().startswith("mem"):
            parts = line.split()
            return parts[1] if len(parts) > 1 else "UNKNOWN"
    return "UNKNOWN"


def capture_environment() -> EnvironmentLock:
    """Collect every section 2 invariant in a single pass."""
    dirty = [line for line in _run_command(["git", "status", "--porcelain"]).splitlines() if line.strip()]
    return EnvironmentLock(
        commit=_run_command(["git", "rev-parse", "HEAD"]) or "UNKNOWN",
        worktree_dirty=dirty,
        ffmpeg=_first_line(_run_command(["ffmpeg", "-version"])),
        fpcalc=_first_line(_run_command([os.path.expanduser("~/.local/bin/fpcalc"), "-version"])),
        opencv=cv2.__version__,
        numpy=np.__version__,
        cpu_logical=_run_command(["nproc"]),
        memory_total_gb=_memory_total_gb(),
        load_average=os.getloadavg()[0],
        uptime=_run_command(["uptime"]),
    )


# --------------------------------------------------------------------------------------
# Resource instrumentation (S1-18, S1-19)
# --------------------------------------------------------------------------------------

def _ppid_map() -> dict[int, list[int]]:
    """Build the parent-to-children index from /proc in one sweep."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat_line = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            ppid = int(stat_line.rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            continue
        children.setdefault(ppid, []).append(int(entry.name))
    return children


def _tree_rss_mb(root_pid: int) -> float:
    """Sum the resident set size of the process and every descendant it spawned."""
    children = _ppid_map()
    pending = [root_pid]
    total_pages = 0
    while pending:
        pid = pending.pop()
        pending.extend(children.get(pid, []))
        try:
            total_pages += int((Path("/proc") / str(pid) / "statm").read_text().split()[1])
        except (OSError, IndexError, ValueError):
            continue
    return total_pages * _PAGE_SIZE / (1024.0 * 1024.0)


async def _sample_peak_rss(stop: asyncio.Event) -> float:
    """Track the peak RSS of the whole process tree while a blocking job runs."""
    peak = 0.0
    while not stop.is_set():
        peak = max(peak, _tree_rss_mb(os.getpid()))
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=RSS_SAMPLE_INTERVAL_S)
    return max(peak, _tree_rss_mb(os.getpid()))


async def run_measured(job: Callable[[], T]) -> tuple[T, float, float]:
    """Run a blocking engine call off the event loop while sampling CPU time and RSS."""
    stop = asyncio.Event()
    sampler = asyncio.create_task(_sample_peak_rss(stop))
    started = time.perf_counter()
    try:
        result = await asyncio.to_thread(job)
    finally:
        stop.set()
    return result, time.perf_counter() - started, await sampler


def count_ffmpeg_zombies() -> int:
    """Count residual ffmpeg processes left behind by the engine (S1-19)."""
    output = _run_command(["pgrep", "-a", "ffmpeg"])
    if output in ("", "UNAVAILABLE"):
        return 0
    return len([line for line in output.splitlines() if line.strip()])


# --------------------------------------------------------------------------------------
# Step 3 - Ground truth loading
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class GroundTruth:
    """Operator readings for a single media, converted to absolute seconds."""

    ref: str
    intro_start_s: float | None
    intro_end_s: float | None
    outro_start_s: float
    credits_duration_s: float
    post_credits_start_s: float | None

    @property
    def implied_duration_s(self) -> float:
        return self.outro_start_s + self.credits_duration_s

    def to_dict(self, uncertainty: float) -> dict[str, Any]:
        return {
            "duration_s": round(self.implied_duration_s, 3),
            "intro_start_s": self.intro_start_s,
            "intro_end_s": self.intro_end_s,
            "outro_start_s": self.outro_start_s,
            "credits_duration_s": self.credits_duration_s,
            "post_credits_start_s": self.post_credits_start_s,
            "operator_uncertainty_s": uncertainty,
        }


def _build_truth(ref: str, entry: dict[str, Any]) -> GroundTruth:
    outro = parse_time(entry.get("outro_start_s"))
    credits = parse_time(entry.get("credits_duration_s"))
    if outro is None or credits is None:
        raise ValueError(f"{ref}: outro_start_s and credits_duration_s are mandatory readings")
    return GroundTruth(
        ref=ref,
        intro_start_s=parse_time(entry.get("intro_start_s")),
        intro_end_s=parse_time(entry.get("intro_end_s")),
        outro_start_s=outro,
        credits_duration_s=credits,
        post_credits_start_s=parse_time(entry.get("post_credits_start_s")),
    )


def load_ground_truth(path: Path) -> tuple[float, dict[str, GroundTruth]]:
    """Parse the operator readings and convert every time literal via parse_time."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    uncertainty = float(payload.get("operator_uncertainty_s", DEFAULT_OPERATOR_UNCERTAINTY_S))
    media = payload.get("media", {})
    if not media:
        raise ValueError(f"{path}: no media entry found")
    return uncertainty, {ref: _build_truth(ref, entry) for ref, entry in media.items()}


def resolve_ground_truth_path(explicit: Path | None) -> Path:
    """Locate the readings file, tolerating both fixture layouts."""
    if explicit is not None:
        return explicit
    for candidate in GROUND_TRUTH_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"ground_truth.json not found in {[str(p) for p in GROUND_TRUTH_CANDIDATES]}")


# --------------------------------------------------------------------------------------
# Regime instrumentation (S1-07, S1-08, S1-11 to S1-14)
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class WindowInstrumentation:
    """Per-regime signals recomputed on the exact window the engine scanned."""

    frames_analysed: int
    cut_count: int
    cut_threshold: float
    threshold_component: str
    regime_a_candidate: float | None
    regime_b_candidate: float | None
    median_luminance: float | None
    guard_margin: float | None


EMPTY_INSTRUMENTATION = WindowInstrumentation(0, 0, 0.0, "none", None, None, None, None)


def _cut_threshold_components(scores: list[float]) -> tuple[float, str]:
    """Report the effective cut threshold and which of its two components dominated."""
    arr = np.asarray(scores, dtype=np.float64)
    floor = ve.CUT_MIN_FRAME_FRACTION * ve.CUT_FRAME_PIXELS
    statistical = float(arr.mean() + ve.CUT_Z_THRESHOLD * arr.std())
    if floor >= statistical:
        return float(floor), "floor"
    return statistical, "statistical"


def _guard_margin(luminances: list[float], onset_time: float, window_start: float) -> float | None:
    """Distance between the pre-onset luminance baseline and the anti-false-positive guard."""
    onset = round((onset_time - window_start) * ve.CUT_FPS)
    history_start = max(0, onset - int(ve.SCROLL_BASELINE_SECONDS * ve.CUT_FPS))
    if onset - history_start < ve.CUT_FPS:
        return None
    baseline = float(np.median(np.asarray(luminances[history_start:onset], dtype=np.float64)))
    return round(baseline - ve.SCROLL_LUMA_DROP_FACTOR * ve.SCROLL_MAX_LUMINANCE, 3)


def instrument_window(video_path: str, window_start: float, window_span: float) -> WindowInstrumentation:
    """Replay the engine window to expose each regime candidate separately."""
    features = ve._stream_window_features(video_path, window_start, window_span)
    if not features.diff_scores:
        return EMPTY_INSTRUMENTATION

    threshold, component = _cut_threshold_components(features.diff_scores)
    cuts = ve._detect_cut_timestamps(features.diff_scores, window_start)
    regime_b = ve._detect_scroll_onset(features, window_start)
    return WindowInstrumentation(
        frames_analysed=len(features.luminances),
        cut_count=len(cuts),
        cut_threshold=round(threshold, 3),
        threshold_component=component,
        regime_a_candidate=ve._longest_rhythmic_run_start(cuts),
        regime_b_candidate=regime_b,
        median_luminance=round(float(np.median(np.asarray(features.luminances, dtype=np.float64))), 3),
        guard_margin=None if regime_b is None else _guard_margin(features.luminances, regime_b, window_start),
    )


def resolve_regime(inst: WindowInstrumentation) -> tuple[str, float | None]:
    """Identify which regime supplied the arbitration min, and what the loser proposed."""
    candidates: dict[str, float | None] = {"A": inst.regime_a_candidate, "B": inst.regime_b_candidate}
    validated = {name: value for name, value in candidates.items() if value is not None}
    if not validated:
        return "none", None
    winner = min(validated, key=lambda name: validated[name])
    return winner, candidates["B" if winner == "A" else "A"]


# --------------------------------------------------------------------------------------
# Step 4 - Scenario 1
# --------------------------------------------------------------------------------------

@dataclass
class ScenarioOneRecord:
    """One section 9 record for a media analysed in isolation."""

    media_ref: str
    media_path: str
    truth: GroundTruth
    uncertainty: float
    duration_probed: float = 0.0
    window_start: float = 0.0
    window_span: float = 0.0
    engine_output: dict[str, Any] = field(default_factory=dict)
    instrumentation: WindowInstrumentation = EMPTY_INSTRUMENTATION
    triggering_regime: str = "none"
    competing_candidate: float | None = None
    cpu_seconds: float = 0.0
    peak_rss_mb: float = 0.0
    ffmpeg_zombies: int = 0
    deterministic: bool = True
    replay_output: dict[str, Any] | None = None
    defect_codes: list[str] = field(default_factory=list)

    @property
    def conform_threshold(self) -> float:
        return max(OUTRO_CONFORM_S, self.uncertainty)

    @property
    def degraded_threshold(self) -> float:
        return max(OUTRO_DEGRADED_S, self.uncertainty)

    @property
    def outro_start(self) -> float:
        return float(self.engine_output.get("start", 0.0))

    @property
    def confidence(self) -> float:
        return float(self.engine_output.get("confidence_score", 0.0))

    @property
    def outro_signed_error(self) -> float:
        return round(self.outro_start - self.truth.outro_start_s, 3)

    @property
    def outro_abs_error(self) -> float:
        return abs(self.outro_signed_error)

    @property
    def window_covers_gt(self) -> bool:
        return self.truth.outro_start_s >= self.window_start

    @property
    def window_deficit(self) -> float:
        return round(self.window_start - self.truth.outro_start_s, 3)

    @property
    def unrefined_fallback(self) -> bool:
        return self.outro_start == self.window_start

    @property
    def has_post_credits(self) -> bool:
        return bool(self.engine_output.get("has_post_credits_scene", False))

    @property
    def post_credits_start(self) -> float | None:
        value = self.engine_output.get("post_credits_start")
        return None if value is None else float(value)

    @property
    def post_credits_error(self) -> float | None:
        if self.post_credits_start is None or self.truth.post_credits_start_s is None:
            return None
        return round(abs(self.post_credits_start - self.truth.post_credits_start_s), 3)

    @property
    def post_credits_confusion(self) -> str:
        expected = self.truth.post_credits_start_s is not None
        if self.has_post_credits and expected:
            return "VP"
        if self.has_post_credits:
            return "FP"
        return "FN" if expected else "VN"

    @property
    def window_limited(self) -> bool:
        return "E-WIN" in self.defect_codes

    @property
    def verdict(self) -> str:
        if self.outro_abs_error <= self.conform_threshold:
            return "CONFORME"
        return "DEGRADE" if self.outro_abs_error <= self.degraded_threshold else "ECHEC"


async def run_scenario_one(record: ScenarioOneRecord, replay: bool) -> ScenarioOneRecord:
    """Execute the cold-start pass, its determinism replay and the regime instrumentation."""
    record.duration_probed = await asyncio.to_thread(ve.get_video_duration, record.media_path)
    record.window_start, record.window_span = ve.resolve_outro_window(record.duration_probed)

    output, cpu_seconds, peak_rss = await run_measured(
        lambda: ve.detect_outro_and_post_credits(record.media_path)
    )
    record.engine_output = output
    record.cpu_seconds = round(cpu_seconds, 3)
    record.peak_rss_mb = round(peak_rss, 2)
    record.ffmpeg_zombies = count_ffmpeg_zombies()

    if replay:
        record.replay_output = await asyncio.to_thread(ve.detect_outro_and_post_credits, record.media_path)
        record.deterministic = record.replay_output == output

    record.instrumentation = await asyncio.to_thread(
        instrument_window, record.media_path, record.window_start, record.window_span
    )
    record.triggering_regime, record.competing_candidate = resolve_regime(record.instrumentation)
    record.defect_codes = assign_scenario_one_defects(record)
    return record


# --------------------------------------------------------------------------------------
# Step 5 - Scenario 2
# --------------------------------------------------------------------------------------

@dataclass
class ScenarioTwoRecord:
    """Section 9 record for the two-episode audio comparison plus its visual cross-check."""

    current_ref: str
    previous_ref: str
    truth: GroundTruth
    uncertainty: float
    fingerprint_current_len: int = 0
    fingerprint_previous_len: int = 0
    fingerprint_cpu_seconds: float = 0.0
    alignment_cpu_seconds: float = 0.0
    alignment_matrix_mb: float = 0.0
    engine_output: dict[str, float] = field(default_factory=dict)
    peak_rss_mb: float = 0.0
    total_cpu_seconds: float = 0.0
    ffmpeg_zombies: int = 0
    visual_output: dict[str, Any] = field(default_factory=dict)
    visual_reference: dict[str, Any] = field(default_factory=dict)
    defect_codes: list[str] = field(default_factory=list)

    @property
    def conform_threshold(self) -> float:
        return max(INTRO_CONFORM_S, self.uncertainty)

    @property
    def degraded_threshold(self) -> float:
        return max(INTRO_DEGRADED_S, self.uncertainty)

    @property
    def intro_start(self) -> float:
        return float(self.engine_output.get("start", 0.0))

    @property
    def intro_end(self) -> float:
        return float(self.engine_output.get("end", 0.0))

    @property
    def confidence(self) -> float:
        return float(self.engine_output.get("confidence_score", 0.0))

    @property
    def matrix_dimensions(self) -> str:
        return f"{self.fingerprint_current_len} x {self.fingerprint_previous_len}"

    @property
    def intro_abs_error(self) -> float | None:
        if self.truth.intro_end_s is None:
            return None
        return round(abs(self.intro_end - self.truth.intro_end_s), 3)

    @property
    def silent_rejection(self) -> bool:
        both_present = self.fingerprint_current_len > 0 and self.fingerprint_previous_len > 0
        return both_present and self.confidence == 0.0 and self.intro_end == 0.0

    @property
    def cross_regression_ok(self) -> bool:
        return self.visual_output == self.visual_reference

    @property
    def verdict(self) -> str:
        error = self.intro_abs_error
        if error is None:
            return "NON MESURE"
        if error <= self.conform_threshold:
            return "CONFORME"
        return "DEGRADE" if error <= self.degraded_threshold else "ECHEC"


def _fingerprint_pair(current: str, previous: str) -> tuple[list[int], list[int]]:
    return ae.generate_audio_fingerprint(current), ae.generate_audio_fingerprint(previous)


def _matrix_footprint_mb(n: int, m: int) -> float:
    """int32 Smith-Waterman matrix on (n+1) x (m+1) cells."""
    return round((n + 1) * (m + 1) * 4 / (1024.0 * 1024.0), 3)


async def run_scenario_two(record: ScenarioTwoRecord, current: str, previous: str) -> ScenarioTwoRecord:
    """Run the audio comparison with fingerprint and alignment costs measured separately."""
    started = time.perf_counter()
    fingerprints, fingerprint_cpu, fingerprint_rss = await run_measured(
        lambda: _fingerprint_pair(current, previous)
    )
    seq_current, seq_previous = fingerprints
    record.fingerprint_current_len = len(seq_current)
    record.fingerprint_previous_len = len(seq_previous)
    record.fingerprint_cpu_seconds = round(fingerprint_cpu, 3)
    record.alignment_matrix_mb = _matrix_footprint_mb(len(seq_current), len(seq_previous))

    alignment, alignment_cpu, alignment_rss = await run_measured(
        lambda: ae.smith_waterman(seq_current, seq_previous)
    )
    start, end, confidence = alignment
    record.engine_output = {"start": start, "end": end, "confidence_score": confidence}
    record.alignment_cpu_seconds = round(alignment_cpu, 3)
    record.peak_rss_mb = round(max(fingerprint_rss, alignment_rss), 2)
    record.total_cpu_seconds = round(time.perf_counter() - started, 3)
    record.ffmpeg_zombies = count_ffmpeg_zombies()
    record.defect_codes = assign_scenario_two_defects(record)
    return record


async def run_visual_cross_check(record: ScenarioTwoRecord, media_path: str) -> None:
    """S2-12: the visual path must not depend on the previous episode."""
    record.visual_output = await asyncio.to_thread(ve.detect_outro_and_post_credits, media_path)
    record.defect_codes = assign_scenario_two_defects(record)


# --------------------------------------------------------------------------------------
# Step 6 - Defect taxonomy (section 8) and GO / NO-GO arbitration (section 7)
# --------------------------------------------------------------------------------------

def _regime_defects(record: ScenarioOneRecord) -> list[str]:
    codes: list[str] = []
    conform = record.outro_abs_error <= record.conform_threshold
    regime_b = record.instrumentation.regime_b_candidate
    trap_miss = regime_b is not None and abs(regime_b - record.truth.outro_start_s) > record.degraded_threshold
    if record.media_ref == NIGHT_TRAP_MEDIA and trap_miss:
        codes.append("E-REG-B-FP")
    if record.window_covers_gt and regime_b is None:
        codes.append("E-REG-B-FN")
    if record.triggering_regime == "A" and not conform and record.window_covers_gt:
        codes.append("E-REG-A")
    competitor = record.competing_candidate
    rescuable = competitor is not None and abs(competitor - record.truth.outro_start_s) <= record.conform_threshold
    if not conform and rescuable:
        codes.append("E-ARB")
    return codes


def _post_credits_defects(record: ScenarioOneRecord) -> list[str]:
    confusion = record.post_credits_confusion
    if confusion == "FP":
        return ["E-PC-FP"]
    if confusion == "FN":
        return ["E-PC-FN"]
    error = record.post_credits_error
    if confusion == "VP" and error is not None and error > record.degraded_threshold:
        return ["E-PC-POS"]
    return []


def assign_scenario_one_defects(record: ScenarioOneRecord) -> list[str]:
    """Map the observed signature of a media onto the section 8 codes."""
    codes: list[str] = []
    if not record.window_covers_gt:
        codes.append("E-WIN")
    codes.extend(_regime_defects(record))
    if record.confidence == FALSE_CERTAINTY_SCORE and record.outro_abs_error > FALSE_CERTAINTY_ERROR_S:
        codes.append("E-CONF")
    codes.extend(_post_credits_defects(record))
    if record.ffmpeg_zombies > 0 or record.duration_probed <= 0.0:
        codes.append("E-RES")
    if not record.deterministic:
        codes.append("E-DET")
    return codes


def assign_scenario_two_defects(record: ScenarioTwoRecord) -> list[str]:
    """Map the audio comparison signature onto the section 8 codes."""
    codes: list[str] = []
    if record.fingerprint_current_len == 0 or record.fingerprint_previous_len == 0:
        codes.append("E-FP-EMPTY")
    if record.truth.intro_end_s is not None and record.truth.intro_end_s > ae.FPCALC_HOP_SECONDS * 1454:
        codes.append("E-FP-CAP")
    if record.silent_rejection:
        codes.append("E-SW-SILENT")
    if record.ffmpeg_zombies > 0:
        codes.append("E-RES")
    if record.visual_reference and not record.cross_regression_ok:
        codes.append("E-DET")
    return codes


@dataclass(frozen=True)
class CampaignVerdict:
    """Section 7 decision with every clause kept auditable."""

    verdict: str
    clauses: list[tuple[str, bool, str]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "clauses": [{"clause": name, "satisfied": ok, "detail": detail} for name, ok, detail in self.clauses],
        }


def _verdict_clauses(records: list[ScenarioOneRecord], s2: ScenarioTwoRecord | None) -> list[tuple[str, bool, str]]:
    conform = [r.media_ref for r in records if r.verdict == "CONFORME"]
    unexplained = [r.media_ref for r in records if r.verdict == "ECHEC" and not r.window_limited]
    certainties = [r.media_ref for r in records if "E-CONF" in r.defect_codes]
    trap = [r.media_ref for r in records if "E-REG-B-FP" in r.defect_codes]
    non_det = [r.media_ref for r in records if not r.deterministic]
    s2_error = None if s2 is None else s2.intro_abs_error
    s2_ok = s2 is not None and s2_error is not None and s2_error <= s2.conform_threshold
    cross_ok = s2 is None or s2.cross_regression_ok
    return [
        ("S1-05 conforme sur >= 5 / 6", len(conform) >= 5, f"{len(conform)}/{len(records)} : {conform or 'aucun'}"),
        ("Zero echec S1-05 non explique par S1-03", not unexplained, f"{unexplained or 'aucun'}"),
        ("Zero fausse certitude S1-10", not certainties, f"{certainties or 'aucune'}"),
        ("Zero faux positif Regime B sur LA-04", not trap, f"{trap or 'aucun'}"),
        ("S2-07 conforme", s2_ok, "non execute" if s2 is None else f"erreur = {s2_error} s"),
        ("S1-20 determinisme", not non_det, f"{non_det or 'stable'}"),
        ("S2-12 non-regression visuelle", cross_ok, "identique" if cross_ok else "divergence detectee"),
    ]


def decide_campaign(records: list[ScenarioOneRecord], s2: ScenarioTwoRecord | None) -> CampaignVerdict:
    """Apply the section 7 decision table to the corpus taken as a whole."""
    clauses = _verdict_clauses(records, s2)
    satisfied = {name: ok for name, ok, _ in clauses}
    blocking = (
        not satisfied["Zero echec S1-05 non explique par S1-03"]
        or not satisfied["Zero faux positif Regime B sur LA-04"]
        or not satisfied["S1-20 determinisme"]
        or not satisfied["S2-12 non-regression visuelle"]
    )
    if blocking:
        return CampaignVerdict("NO-GO", clauses)
    if all(ok for _, ok, _ in clauses):
        return CampaignVerdict("GO", clauses)
    if all(r.verdict in ("CONFORME", "DEGRADE") or r.window_limited for r in records):
        return CampaignVerdict("GO CONDITIONNEL", clauses)
    return CampaignVerdict("NO-GO", clauses)


# --------------------------------------------------------------------------------------
# Step 7 - JSON report
# --------------------------------------------------------------------------------------

def _scenario_one_metrics(record: ScenarioOneRecord) -> dict[str, Any]:
    inst = record.instrumentation
    return {
        "duration_probed_s": round(record.duration_probed, 3),
        "duration_gt_delta_s": round(record.duration_probed - record.truth.implied_duration_s, 3),
        "window_start_s": round(record.window_start, 3),
        "window_span_s": round(record.window_span, 3),
        "window_covers_ground_truth": record.window_covers_gt,
        "window_deficit_s": record.window_deficit,
        "outro_abs_error_s": record.outro_abs_error,
        "outro_signed_error_s": record.outro_signed_error,
        "triggering_regime": record.triggering_regime,
        "regime_a_candidate_s": inst.regime_a_candidate,
        "regime_b_candidate_s": inst.regime_b_candidate,
        "competing_candidate_s": record.competing_candidate,
        "unrefined_fallback": record.unrefined_fallback,
        "cut_count": inst.cut_count,
        "cut_threshold": inst.cut_threshold,
        "cut_threshold_component": inst.threshold_component,
        "median_window_luminance": inst.median_luminance,
        "scroll_guard_margin": inst.guard_margin,
        "frames_analysed": inst.frames_analysed,
        "post_credits_confusion": record.post_credits_confusion,
        "post_credits_abs_error_s": record.post_credits_error,
        "cpu_seconds": record.cpu_seconds,
        "cpu_per_window_span": round(record.cpu_seconds / record.window_span, 3) if record.window_span else None,
        "peak_rss_mb": record.peak_rss_mb,
        "ffmpeg_zombies": record.ffmpeg_zombies,
        "deterministic": record.deterministic,
    }


def scenario_one_document(record: ScenarioOneRecord, env: EnvironmentLock, run_id: str) -> dict[str, Any]:
    return {
        "run_id": f"{run_id}/{record.media_ref}/S1",
        "commit": env.commit,
        "media_ref": record.media_ref,
        "scenario": 1,
        "environment": env.to_dict(),
        "ground_truth": record.truth.to_dict(record.uncertainty),
        "engine_output": record.engine_output,
        "replay_output": record.replay_output,
        "metrics": _scenario_one_metrics(record),
        "defect_codes": record.defect_codes,
        "verdict": record.verdict,
        "operator": "run_qa_campaign.py",
    }


def _scenario_two_metrics(record: ScenarioTwoRecord) -> dict[str, Any]:
    return {
        "fingerprint_frames_current": record.fingerprint_current_len,
        "fingerprint_frames_previous": record.fingerprint_previous_len,
        "fingerprint_cap_seconds": 180.0,
        "matrix_dimensions": record.matrix_dimensions,
        "matrix_footprint_mb": record.alignment_matrix_mb,
        "fingerprint_cpu_seconds": record.fingerprint_cpu_seconds,
        "alignment_cpu_seconds": record.alignment_cpu_seconds,
        "total_cpu_seconds": record.total_cpu_seconds,
        "quantisation_floor_s": ae.FPCALC_HOP_SECONDS,
        "intro_abs_error_s": record.intro_abs_error,
        "silent_rejection": record.silent_rejection,
        "cross_visual_identical": record.cross_regression_ok,
        "peak_rss_mb": record.peak_rss_mb,
        "ffmpeg_zombies": record.ffmpeg_zombies,
    }


def scenario_two_document(record: ScenarioTwoRecord, env: EnvironmentLock, run_id: str) -> dict[str, Any]:
    return {
        "run_id": f"{run_id}/{record.current_ref}/S2",
        "commit": env.commit,
        "media_ref": record.current_ref,
        "previous_media_ref": record.previous_ref,
        "scenario": 2,
        "environment": env.to_dict(),
        "ground_truth": record.truth.to_dict(record.uncertainty),
        "engine_output": record.engine_output,
        "visual_output": record.visual_output,
        "visual_reference_scenario_one": record.visual_reference,
        "metrics": _scenario_two_metrics(record),
        "defect_codes": record.defect_codes,
        "verdict": record.verdict,
        "operator": "run_qa_campaign.py",
    }


def write_report(payload: dict[str, Any], output_dir: Path, timestamp: str) -> Path:
    """Persist the consolidated campaign record set."""
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"qa_report_{timestamp}.json"
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    return target


# --------------------------------------------------------------------------------------
# Step 8 - Console report
# --------------------------------------------------------------------------------------

def _rule(title: str) -> None:
    print()
    print("=" * CONSOLE_WIDTH)
    print(title.upper())
    print("=" * CONSOLE_WIDTH)


def _print_environment(env: EnvironmentLock) -> None:
    _rule("Section 2 - Verrouillage de l'environnement")
    rows = [
        ("Commit de reference", env.commit),
        ("Arbre de travail", "PROPRE" if not env.worktree_dirty else f"MODIFIE ({len(env.worktree_dirty)} entrees)"),
        ("FFmpeg", env.ffmpeg),
        ("fpcalc", env.fpcalc),
        ("OpenCV / NumPy", f"{env.opencv} / {env.numpy}"),
        ("CPU logique / RAM", f"{env.cpu_logical} vCPU / {env.memory_total_gb} Go"),
        ("Charge machine", (f"{env.load_average:.2f} (plafond {LOAD_AVERAGE_CEILING}) -> "
                            f"{'CONFORME' if env.load_compliant else 'HORS PROTOCOLE'}")),
        ("Uptime", env.uptime),
    ]
    for label, value in rows:
        print(f"  {label:<22}: {value}")


def _print_scenario_one_table(records: list[ScenarioOneRecord]) -> None:
    _rule("Scenario 1 - Episode isole (cold start absolu)")
    header = (f"  {'Media':<7} {'Duree':>10} {'Fenetre':>10} {'GT outro':>12} {'Detecte':>12} "
              f"{'Err (s)':>9} {'Reg':>4} {'Conf':>6} {'CPU (s)':>8} {'RSS (Mo)':>9} {'Verdict':<9}")
    print(header)
    print("  " + "-" * (CONSOLE_WIDTH - 4))
    for rec in records:
        print(f"  {rec.media_ref:<7} {rec.duration_probed:>10.1f} {rec.window_start:>10.1f} "
              f"{rec.truth.outro_start_s:>12.1f} {rec.outro_start:>12.1f} {rec.outro_signed_error:>+9.2f} "
              f"{rec.triggering_regime:>4} {rec.confidence:>6.1f} {rec.cpu_seconds:>8.2f} "
              f"{rec.peak_rss_mb:>9.1f} {rec.verdict:<9}")


def _print_media_detail(rec: ScenarioOneRecord) -> None:
    inst = rec.instrumentation
    print(f"\n  [{rec.media_ref}] {Path(rec.media_path).name}  -  verdict {rec.verdict}")
    print(f"    S1-01 duree sondee        : {rec.duration_probed:.3f} s "
          f"(ecart vs verite terrain {rec.duration_probed - rec.truth.implied_duration_s:+.1f} s)")
    print(f"    S1-02 fenetre appliquee   : depart {rec.window_start:.1f} s / palier {rec.window_span:.0f} s")
    print(f"    S1-03 couverture fenetre  : {'OUI' if rec.window_covers_gt else 'NON'} "
          f"(deficit {rec.window_deficit:+.1f} s)")
    print(f"    S1-04/05/06 outro         : {rec.outro_start:.3f} s | erreur absolue {rec.outro_abs_error:.2f} s "
          f"| signe {rec.outro_signed_error:+.2f} s")
    print(f"    S1-07/08 regimes          : declencheur {rec.triggering_regime} | A={inst.regime_a_candidate} "
          f"| B={inst.regime_b_candidate} | concurrent {rec.competing_candidate}")
    print(f"    S1-09 repli non raffine   : {'OUI' if rec.unrefined_fallback else 'NON'}")
    print(f"    S1-10 confiance           : {rec.confidence} "
          f"{'(FAUSSE CERTITUDE)' if 'E-CONF' in rec.defect_codes else ''}")
    print(f"    S1-11/12 coupures         : {inst.cut_count} coupures | seuil {inst.cut_threshold:.0f} "
          f"(composante {inst.threshold_component})")
    print(f"    S1-13/14 luminance        : mediane {inst.median_luminance} "
          f"(plafond {ve.SCROLL_MAX_LUMINANCE}) | marge garde {inst.guard_margin}")
    print(f"    S1-15/16 post-generique   : {rec.post_credits_confusion} | detecte {rec.post_credits_start} "
          f"| GT {rec.truth.post_credits_start_s} | erreur {rec.post_credits_error}")
    print(f"    S1-17/18/19 ressources    : {rec.cpu_seconds:.2f} s CPU "
          f"(ratio {rec.cpu_seconds / rec.window_span if rec.window_span else 0:.3f}) | "
          f"RSS pic {rec.peak_rss_mb:.1f} Mo | zombies {rec.ffmpeg_zombies}")
    print(f"    S1-20 determinisme        : {'IDENTIQUE' if rec.deterministic else 'DIVERGENT'}")
    print(f"    Codes defauts             : {', '.join(rec.defect_codes) if rec.defect_codes else 'aucun'}")


def _print_scenario_two(record: ScenarioTwoRecord | None) -> None:
    _rule("Scenario 2 - Deux episodes successifs (Smith-Waterman)")
    if record is None:
        print("  Non execute.")
        return
    print(f"  Courant {record.current_ref} / reference {record.previous_ref}")
    print(f"    S2-01 empreintes          : {record.fingerprint_current_len} et "
          f"{record.fingerprint_previous_len} trames ({record.fingerprint_cpu_seconds:.2f} s)")
    print(f"    S2-02 plafond 180 s       : GT intro_end = {record.truth.intro_end_s} s -> "
          f"{'HORS PORTEE' if 'E-FP-CAP' in record.defect_codes else 'dans la portee'}")
    print(f"    S2-03/05 matrice          : {record.matrix_dimensions} | {record.alignment_matrix_mb} Mo int32")
    print(f"    S2-04 CPU alignement      : {record.alignment_cpu_seconds:.2f} s")
    print(f"    S2-06/07 intro            : start {record.intro_start} s | end {record.intro_end} s | "
          f"GT end {record.truth.intro_end_s} s | erreur {record.intro_abs_error}")
    print(f"    S2-08 plancher            : {ae.FPCALC_HOP_SECONDS} s")
    print(f"    S2-09/10 confiance        : {record.confidence} | rejet silencieux "
          f"{'OUI' if record.silent_rejection else 'NON'}")
    print(f"    S2-12 non-regression      : {'IDENTIQUE' if record.cross_regression_ok else 'DIVERGENCE'}")
    print(f"    S2-13 bout en bout        : {record.total_cpu_seconds:.2f} s | RSS pic {record.peak_rss_mb:.1f} Mo")
    print(f"    Codes defauts             : {', '.join(record.defect_codes) if record.defect_codes else 'aucun'}")
    print(f"    Verdict                   : {record.verdict}")


def _collect_anomalies(records: list[ScenarioOneRecord], s2: ScenarioTwoRecord | None) -> list[tuple[str, str, str]]:
    anomalies = [(rec.media_ref, "S1", code) for rec in records for code in rec.defect_codes]
    if s2 is not None:
        anomalies.extend((s2.current_ref, "S2", code) for code in s2.defect_codes)
    return anomalies


def _print_anomalies(anomalies: list[tuple[str, str, str]]) -> None:
    _rule("Section 8 - Anomalies relevees")
    if not anomalies:
        print("  Aucune anomalie.")
        return
    print(f"  {'Media':<8} {'Scenario':<9} {'Code':<12} Nature")
    print("  " + "-" * (CONSOLE_WIDTH - 4))
    for media, scenario, code in anomalies:
        print(f"  {media:<8} {scenario:<9} {code:<12} {DEFECT_LABELS.get(code, 'non documente')}")


def _print_synthesis(records: list[ScenarioOneRecord], anomalies: list[tuple[str, str, str]]) -> None:
    _rule("Synthese")
    counts: dict[str, int] = {}
    for _, _, code in anomalies:
        counts[code] = counts.get(code, 0) + 1
    print("  Occurrences par code de defaut :")
    for code, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        print(f"    {code:<12} x{count}  {DEFECT_LABELS.get(code, '')}")
    if not counts:
        print("    aucun")

    confusion: dict[str, int] = {"VP": 0, "FP": 0, "VN": 0, "FN": 0}
    for rec in records:
        confusion[rec.post_credits_confusion] += 1
    print(f"\n  Matrice de confusion post-generique (S1-15) : "
          f"VP={confusion['VP']} FP={confusion['FP']} VN={confusion['VN']} FN={confusion['FN']}")

    verdicts: dict[str, int] = {}
    for rec in records:
        verdicts[rec.verdict] = verdicts.get(rec.verdict, 0) + 1
    detail = " | ".join(f"{name}={count}" for name, count in sorted(verdicts.items()))
    print(f"  Verdicts S1-05 : {detail}")
    print(f"  Temps CPU cumule Scenario 1 : {sum(rec.cpu_seconds for rec in records):.2f} s")
    print(f"  RSS maximal observe         : {max((rec.peak_rss_mb for rec in records), default=0.0):.1f} Mo")


def _print_timings(records: list[ScenarioOneRecord], s2: ScenarioTwoRecord | None, wall: float) -> None:
    _rule("Temps d'execution par media")
    for rec in records:
        ratio = rec.cpu_seconds / rec.window_span if rec.window_span else 0.0
        print(f"  {rec.media_ref:<8} {rec.cpu_seconds:>8.2f} s   ratio cpu/fenetre {ratio:>6.3f}   "
              f"duree media {rec.duration_probed / 60:.1f} min")
    if s2 is not None:
        print(f"  {'S2':<8} {s2.total_cpu_seconds:>8.2f} s   fpcalc {s2.fingerprint_cpu_seconds:.2f} s   "
              f"alignement {s2.alignment_cpu_seconds:.2f} s")
    print(f"  {'TOTAL':<8} {wall:>8.2f} s de campagne")


def _print_verdict(decision: CampaignVerdict, report_path: Path) -> None:
    _rule(f"Section 7 - Verdict final : {decision.verdict}")
    for name, satisfied, detail in decision.clauses:
        print(f"  [{'OK ' if satisfied else 'KO '}] {name:<42} {detail}")
    print(f"\n  Rapport JSON consolide : {report_path}")


DEFECT_LABELS: dict[str, str] = {
    "E-WIN": "Fenetre trop courte (GT_outro_start < window_start)",
    "E-REG-A": "Rafale rythmique erronee sur un generique defilant",
    "E-REG-B-FP": "Faux positif de defilement sur scene nocturne",
    "E-REG-B-FN": "Defilement manque, aucun candidat Regime B valide",
    "E-ARB": "Arbitrage min fautif",
    "E-CONF": "Fausse certitude (confidence 92.5 avec erreur > 5 s)",
    "E-PC-FP": "Faux positif post-generique",
    "E-PC-FN": "Faux negatif post-generique",
    "E-PC-POS": "Position post-generique hors sujet (milieu arithmetique)",
    "E-FP-EMPTY": "Empreinte fpcalc vide",
    "E-FP-CAP": "Intro au-dela du plafond de 180 s",
    "E-SW-SILENT": "Rejet silencieux indistinguable du cold start",
    "E-RES": "Ressource : zombie ffmpeg, RAM ou timeout",
    "E-DET": "Non-determinisme ou couplage inter-moteurs",
}


def render_console_report(
    env: EnvironmentLock,
    records: list[ScenarioOneRecord],
    s2: ScenarioTwoRecord | None,
    decision: CampaignVerdict,
    report_path: Path,
    wall_seconds: float,
) -> None:
    """Emit the complete campaign report on stdout."""
    _print_environment(env)
    _print_scenario_one_table(records)
    _rule("Scenario 1 - Grille de metriques detaillee")
    for rec in records:
        _print_media_detail(rec)
    _print_scenario_two(s2)
    anomalies = _collect_anomalies(records, s2)
    _print_anomalies(anomalies)
    _print_synthesis(records, anomalies)
    _print_timings(records, s2, wall_seconds)
    _print_verdict(decision, report_path)


# --------------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------------

def _resolve_media_path(corpus: Path, ref: str) -> Path:
    matches = sorted(corpus.glob(f"{ref}.*"))
    if not matches:
        raise FileNotFoundError(f"{ref}: no media file found in {corpus}")
    return matches[0]


def _guard_environment(env: EnvironmentLock, allow_high_load: bool) -> None:
    """Section 2 gate: no measurement is admissible above the load ceiling."""
    if env.load_compliant or allow_high_load:
        return
    raise SystemExit(
        f"Charge machine {env.load_average:.2f} >= {LOAD_AVERAGE_CEILING} : "
        "protocole section 2 non respecte. Relancer au repos ou forcer avec --allow-high-load."
    )


async def _execute_scenario_one(
    refs: list[str], corpus: Path, truths: dict[str, GroundTruth], uncertainty: float, replay: bool,
) -> list[ScenarioOneRecord]:
    records: list[ScenarioOneRecord] = []
    for ref in refs:
        if ref not in truths:
            raise KeyError(f"{ref}: absent du fichier de verite terrain")
        path = _resolve_media_path(corpus, ref)
        print(f"[S1] {ref} -> {path.name}", flush=True)
        record = ScenarioOneRecord(ref, str(path), truths[ref], uncertainty)
        records.append(await run_scenario_one(record, replay))
    return records


async def _execute_scenario_two(
    corpus: Path, truths: dict[str, GroundTruth], uncertainty: float, records: list[ScenarioOneRecord],
) -> ScenarioTwoRecord | None:
    if S2_CURRENT_MEDIA not in truths or S2_PREVIOUS_MEDIA not in truths:
        return None
    current = _resolve_media_path(corpus, S2_CURRENT_MEDIA)
    previous = _resolve_media_path(corpus, S2_PREVIOUS_MEDIA)
    print(f"[S2] {S2_CURRENT_MEDIA} vs {S2_PREVIOUS_MEDIA}", flush=True)
    record = ScenarioTwoRecord(S2_CURRENT_MEDIA, S2_PREVIOUS_MEDIA, truths[S2_CURRENT_MEDIA], uncertainty)
    reference = next((r for r in records if r.media_ref == S2_CURRENT_MEDIA), None)
    record.visual_reference = dict(reference.engine_output) if reference else {}
    await run_scenario_two(record, str(current), str(previous))
    if record.visual_reference:
        await run_visual_cross_check(record, str(current))
    return record


def _build_payload(
    env: EnvironmentLock, records: list[ScenarioOneRecord], s2: ScenarioTwoRecord | None,
    decision: CampaignVerdict, run_id: str, uncertainty: float, wall: float,
) -> dict[str, Any]:
    documents = [scenario_one_document(rec, env, run_id) for rec in records]
    if s2 is not None:
        documents.append(scenario_two_document(s2, env, run_id))
    return {
        "run_id": run_id,
        "protocol": "QA_CRASH_TEST.md",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "operator_uncertainty_s": uncertainty,
        "thresholds": {
            "outro_conform_s": max(OUTRO_CONFORM_S, uncertainty),
            "outro_degraded_s": max(OUTRO_DEGRADED_S, uncertainty),
            "intro_conform_s": max(INTRO_CONFORM_S, uncertainty),
            "intro_degraded_s": max(INTRO_DEGRADED_S, uncertainty),
        },
        "environment": env.to_dict(),
        "campaign_verdict": decision.to_dict(),
        "wall_seconds": round(wall, 3),
        "records": documents,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Execute the QA_CRASH_TEST.md live-action campaign.")
    parser.add_argument("--corpus", type=Path, default=CORPUS_DIR, help="Directory holding LA-01..LA-06.")
    parser.add_argument("--ground-truth", type=Path, default=None, help="Operator readings JSON file.")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "tests" / "qa_reports")
    parser.add_argument("--media", nargs="*", default=list(MEDIA_ORDER), help="Subset of media references.")
    parser.add_argument("--operator-uncertainty", type=float, default=None, help="Override the declared uncertainty.")
    parser.add_argument("--allow-high-load", action="store_true", help="Record the load deviation instead of aborting.")
    parser.add_argument("--skip-determinism", action="store_true", help="Skip the S1-20 replay pass.")
    parser.add_argument("--skip-scenario-2", action="store_true", help="Skip the audio comparison scenario.")
    return parser.parse_args(argv)


async def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    env = capture_environment()
    _guard_environment(env, args.allow_high_load)

    declared_uncertainty, truths = load_ground_truth(resolve_ground_truth_path(args.ground_truth))
    uncertainty = args.operator_uncertainty if args.operator_uncertainty is not None else declared_uncertainty

    started = time.perf_counter()
    run_id = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    records = await _execute_scenario_one(args.media, args.corpus, truths, uncertainty, not args.skip_determinism)
    s2 = None if args.skip_scenario_2 else await _execute_scenario_two(args.corpus, truths, uncertainty, records)
    wall = time.perf_counter() - started

    decision = decide_campaign(records, s2)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    payload = _build_payload(env, records, s2, decision, run_id, uncertainty, wall)
    report_path = write_report(payload, args.output_dir, timestamp)
    render_console_report(env, records, s2, decision, report_path, wall)
    return 0 if decision.verdict != "NO-GO" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
