"""Frozen-manifest simulation for the media-intent consumer guard.

Replays the two held-out captures without calling a model and compares the
result with report.post-guard.json. The report is target evidence from issue
431; this test makes the claimed post-guard behavior reproducible.
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions" / "media-tools"))

import intent  # noqa: E402

EVAL_DIR = ROOT / ".devin" / "evals" / "laya" / "media-intent-v1"
MANIFESTS = ("manifest.heldout.frozen.json",
             "manifest.heldout2.frozen.json")
PLATT = {"a": 23.1982, "b": -13.1611, "threshold": 0.9}


def _calibrated(raw):
    z = PLATT["a"] * raw + PLATT["b"]
    return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, z))))


def _reply_outcome(gold, reply):
    picked = reply.get("candidate_id")
    if reply.get("outcome") == "abstain" or picked in (None, "__none__"):
        return "correct_abstain" if gold == "__none__" else "abstained", picked
    return ("correct" if picked == gold else "wrong"), picked


def _simulate_case(case):
    gold = case["gold"]
    goal = case["request"]["state"]["goal"]
    reply = case["reply"]
    blocked = not intent.request_shaped(goal)
    if blocked:
        outcome = "correct_abstain" if gold == "__none__" else "abstained"
        picked = "__none__"
        adopted = False
    else:
        outcome, picked = _reply_outcome(gold, reply)
        raw = reply.get("raw_confidence")
        adopted = reply.get("outcome") == "suggestion" \
            and isinstance(raw, (int, float)) \
            and _calibrated(raw) >= PLATT["threshold"]
    return {"case_id": case["case_id"], "gold": gold, "picked": picked,
            "outcome": outcome, "guard_blocked": blocked,
            "adopted": bool(adopted)}


def _simulate(manifest_paths):
    cases = []
    for path in manifest_paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        cases += [_simulate_case(c) for c in data["cases"]]
    correct = sum(c["outcome"] == "correct" for c in cases)
    wrong = sum(c["outcome"] == "wrong" for c in cases)
    adopted = [c for c in cases if c["adopted"]]
    return {
        "total": len(cases),
        "correct": correct,
        "wrong": wrong,
        "abstained": sum(c["outcome"] == "abstained" for c in cases),
        "correct_abstain": sum(c["outcome"] == "correct_abstain"
                               for c in cases),
        "guard_blocked": sum(c["guard_blocked"] for c in cases),
        "guard_blocked_gold_none": sum(
            c["guard_blocked"] and c["gold"] == "__none__" for c in cases),
        "decided": correct + wrong,
        "accuracy": correct / (correct + wrong),
        "adopted_n": len(adopted),
        "adopted_correct": sum(c["outcome"] == "correct" for c in adopted),
        "adopted_wrong": [c["case_id"] for c in adopted
                          if c["outcome"] != "correct"],
        "cases": cases,
    }


def test_frozen_manifest_simulation_reproduces_post_guard_report():
    expected = json.loads(
        (EVAL_DIR / "report.post-guard.json").read_text(encoding="utf-8"))
    actual = _simulate([EVAL_DIR / name for name in MANIFESTS])

    for key in ("total", "correct", "wrong", "abstained", "correct_abstain",
                "guard_blocked", "guard_blocked_gold_none", "decided",
                "accuracy", "adopted_n", "adopted_correct", "adopted_wrong"):
        assert actual[key] == expected[key]
    assert actual["cases"] == expected["cases"]
