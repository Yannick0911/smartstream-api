#!/usr/bin/env python3
"""Live-action QA campaign (smartstream_core/QA_CRASH_TEST.md) against operator ground truth.

Scenario 1: credits / post-credits on every corpus media, run twice (determinism).
Scenario 2: intro of LA-02 against LA-01, and of LA-01 against LA-02.
Negatives: unrelated pairs must share no intro.
Prints a table and the section 7 verdict; exits non-zero unless GO.

    python scripts/run_qa_campaign.py [--json report.json]
"""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "smartstream_core"))

from src.services.audio_engine import detect_intro  # noqa: E402
from src.services.vision_engine import detect_outro_and_post_credits  # noqa: E402

CORPUS = ROOT / "tests" / "fixtures" / "qa_corpus"
TRUTH = ROOT / "tests" / "fixtures" / "ground_truth.json"
INTRO_PAIRS = (("LA-02", "LA-01"), ("LA-01", "LA-02"))
UNRELATED_PAIRS = (("LA-01", "LA-06"), ("LA-04", "LA-03"), ("LA-06", "LA-05"))
DEGRADED_S = 5.0  # section 5: beyond the operator uncertainty, up to this, is DEGRADE
FALSE_CERTAINTY = (92.5, 5.0)  # score >= 92.5 with an error > 5 s


def seconds(text: str | None) -> float | None:
    if text is None:
        return None
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def grade(error: float | None, tolerance: float) -> str:
    if error is None:
        return "ECHEC"
    return "CONFORME" if abs(error) <= tolerance else "DEGRADE" if abs(error) <= DEGRADED_S else "ECHEC"


def timed(job, *args):
    began = time.perf_counter()
    return job(*args), round(time.perf_counter() - began, 2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path, help="write the full record set here")
    args = parser.parse_args()
    truth = json.loads(TRUTH.read_text())
    tolerance, media = truth["operator_uncertainty_s"], truth["media"]
    missing = [ref for ref in media if not (CORPUS / f"{ref}.mp4").is_file()]
    if missing:
        print(f"Corpus incomplet dans {CORPUS}: {missing}")
        return 2

    records, failures = [], []
    header = ("media", "generique", "verite", "erreur", "score", "post", "verite", "temps")
    print("{:6} {:>10} {:>8} {:>7} {:>5} {:>9} {:>8} {:>6}  verdict".format(*header))
    for ref, gt in media.items():
        path = str(CORPUS / f"{ref}.mp4")
        result, elapsed = timed(detect_outro_and_post_credits, path)
        deterministic = detect_outro_and_post_credits(path) == result
        start = result["start"] if result["confidence_score"] > 0 else None
        error = None if start is None else start - seconds(gt["outro_start_s"])
        post, gt_post = result["post_credits_start"], seconds(gt["post_credits_start_s"])
        post_ok = (post is None) == (gt_post is None) and (post is None or abs(post - gt_post) <= tolerance)
        verdict = grade(error, tolerance)
        if not post_ok:
            verdict = "ECHEC"
        if error is not None and result["confidence_score"] >= FALSE_CERTAINTY[0] and abs(error) > FALSE_CERTAINTY[1]:
            failures.append(f"{ref}: fausse certitude")
        if not deterministic:
            failures.append(f"{ref}: non deterministe")
        if verdict != "CONFORME":
            failures.append(f"{ref}: generique {verdict}")
        records.append({"media": ref, "result": result, "error_s": error, "verdict": verdict, "seconds": elapsed})
        print(
            f"{ref:6} {start or 0:10.3f} {seconds(gt['outro_start_s']):8.0f} {error or 0:+7.2f} "
            f"{result['confidence_score']:5.1f} {post or '-':>9} {gt_post or '-':>8} {elapsed:6.1f}  {verdict}"
        )

    print()
    for current, previous in INTRO_PAIRS:
        gt = media[current]
        result, elapsed = timed(detect_intro, str(CORPUS / f"{current}.mp4"), str(CORPUS / f"{previous}.mp4"))
        errors = (result["start"] - seconds(gt["intro_start_s"]), result["end"] - seconds(gt["intro_end_s"]))
        verdict = "CONFORME" if result["confidence_score"] and all(abs(e) <= tolerance for e in errors) else "ECHEC"
        if verdict != "CONFORME":
            failures.append(f"intro {current}/{previous}: {verdict}")
        records.append({"intro": [current, previous], "result": result, "errors_s": errors, "verdict": verdict})
        print(
            f"intro {current} vs {previous}: {result['start']:.4f}-{result['end']:.4f} s, "
            f"erreurs {errors[0]:+.2f}/{errors[1]:+.2f} s, score {result['confidence_score']}, {elapsed} s  {verdict}"
        )
    for current, previous in UNRELATED_PAIRS:
        result = detect_intro(str(CORPUS / f"{current}.mp4"), str(CORPUS / f"{previous}.mp4"))
        verdict = "CONFORME" if result["confidence_score"] == 0 else "FAUX POSITIF"
        if verdict != "CONFORME":
            failures.append(f"intro {current}/{previous}: faux positif")
        records.append({"intro": [current, previous], "result": result, "verdict": verdict})
        print(f"intro {current} vs {previous} (sans rapport): {verdict}")

    verdict = "GO" if not failures else "NO-GO"
    print(f"\nVerdict : {verdict}" + "".join(f"\n  - {f}" for f in failures))
    if args.json:
        args.json.write_text(json.dumps({"verdict": verdict, "failures": failures, "records": records}, indent=2))
    return 0 if verdict == "GO" else 1


if __name__ == "__main__":
    raise SystemExit(main())
