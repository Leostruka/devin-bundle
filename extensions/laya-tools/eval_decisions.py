"""eval_decisions — deterministic evaluation over FROZEN captures.

Consumes a frozen manifest: labeled cases with the exact request sent
and the exact reply recorded. It never calls an engine, never
dispatches tools, never reads production data, never flips a feature
flag. Report content depends only on manifest bytes.

  eval_decisions.py --manifest frozen.json --mode evaluate --out r.json

Manifest shape (authored by the maintainer, not generated to favor a
result):
  {"version": 1, "frozen": true,
   "cases": [{"case_id", "gold": candidate_id|"__none__",
              "request": {...§5.1...}, "reply": {...§5.1...}}]}
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
import decision_contract as dc  # noqa: E402

from laya_envelope import _stamp, _dumps


OUTCOMES = ("correct", "wrong", "abstained", "correct_abstain",
            "shortlist_miss")


def wilson_lower(k, n, z=1.645):
    """Wilson score lower bound for k successes in n trials.
    z=1.645 gives a one-sided 95% lower confidence bound — the right
    shape for a floor (two-sided 95% would use 1.96)."""
    if n <= 0:
        return 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return min(1.0, max(0.0, (center - spread) / denom))


def score_case(case):
    """Classify one frozen case. Gold '__none__' means the correct
    answer was abstention."""
    gold = case.get("gold")
    req = case.get("request") or {}
    reply = case.get("reply") or {}
    cands = {c.get("id") for c in req.get("candidates") or []
             if isinstance(c, dict)}
    picked = reply.get("candidate_id")
    if gold not in cands and gold != dc.NONE_ID:
        return {"case_id": case.get("case_id"), "outcome":
                "shortlist_miss", "gold": gold, "picked": picked}
    if picked in (None, dc.NONE_ID) or \
            reply.get("outcome") == "abstain":
        return {"case_id": case.get("case_id"),
                "outcome": "correct_abstain" if gold == dc.NONE_ID
                else "abstained",
                "gold": gold, "picked": picked}
    return {"case_id": case.get("case_id"),
            "outcome": "correct" if picked == gold else "wrong",
            "gold": gold, "picked": picked}


def calibration_error(scored, cases, bins=10):
    """Expected calibration error over decided cases with raw_confidence.

    ECE = sum_b (n_b/N) * |acc_b - meanconf_b| over equal-width bins.
    Cases without a numeric confidence are excluded and counted honestly
    in confidence_coverage; fabricating confidence for them would be
    worse than a partial measurement."""
    pairs = []
    missing = 0
    for s, c in zip(scored, cases):
        if s["outcome"] not in ("correct", "wrong"):
            continue
        conf = (c.get("reply") or {}).get("raw_confidence")
        if (not isinstance(conf, (int, float)) or isinstance(conf, bool)
                or not 0.0 <= conf <= 1.0):
            # Out-of-range confidence is malformed model output. Silent
            # binning corrupts ECE (negative/overflowing bin keys) with
            # no signal; honest exclusion matches the missing contract.
            missing += 1
            continue
        pairs.append((float(conf), 1.0 if s["outcome"] == "correct" else 0.0))
    n = len(pairs)
    if not n:
        return {"calibration_error": None, "calibration_bins": [],
                "mean_confidence": None, "confidence_cases": 0,
                "confidence_missing": missing}
    bin_acc = {}
    for conf, correct in pairs:
        idx = min(bins - 1, int(conf * bins))
        bin_acc.setdefault(idx, []).append((conf, correct))
    ece = 0.0
    detail = []
    for idx in sorted(bin_acc):
        rows = bin_acc[idx]
        acc = sum(r[1] for r in rows) / len(rows)
        meanconf = sum(r[0] for r in rows) / len(rows)
        dev = abs(acc - meanconf)
        ece += (len(rows) / n) * dev
        detail.append({"bin": idx, "count": len(rows),
                       "accuracy": acc, "mean_confidence": meanconf,
                       "deviation": dev})
    return {"calibration_error": ece, "calibration_bins": detail,
            "mean_confidence": sum(p[0] for p in pairs) / n,
            "confidence_cases": n, "confidence_missing": missing}


# Verdict taxonomy mirror of scripts/validate-eval-manifest.py (T02).
# Extensions are self-contained dirs by contract, so the tuple is
# duplicated deliberately; the lane never emits "validated" on its own.
ADVERSARIAL_VERDICTS = (
    "validated", "inconclusive", "infra_failure",
    "shortcut_detected", "rejected",
)


def evaluate(cases, name="eval"):
    """Aggregate metrics over frozen cases in their manifest order."""
    scored = [score_case(c) for c in cases]
    total = len(scored)
    counts = {o: sum(1 for s in scored if s["outcome"] == o)
              for o in OUTCOMES}
    decided = counts["correct"] + counts["wrong"]
    decided_gold = total - counts["shortlist_miss"]
    report = {
        "name": name,
        "total": total,
        **counts,
        "decided": decided,
        "accuracy": (counts["correct"] / decided) if decided else None,
        "wilson_accuracy_low": wilson_lower(counts["correct"], decided)
        if decided else None,
        "coverage": (decided / decided_gold) if decided_gold else None,
        "abstain_precision": (
            counts["correct_abstain"]
            / (counts["correct_abstain"] + counts["abstained"]))
        if (counts["correct_abstain"] + counts["abstained"]) else None,
        "cases": scored,
    }
    report.update(calibration_error(scored, cases))
    return report


def compare(report_b0, report_b1):
    """Same candidates, same case order — delta of headline metrics."""
    def _d(key):
        a, b = report_b0.get(key), report_b1.get(key)
        return None if a is None or b is None else b - a
    return {
        "names": [report_b0.get("name"), report_b1.get("name")],
        "accuracy_delta": _d("accuracy"),
        "coverage_delta": _d("coverage"),
        "abstained_delta": report_b1.get("abstained", 0)
        - report_b0.get("abstained", 0),
        "shortlist_miss_delta": report_b1.get("shortlist_miss", 0)
        - report_b0.get("shortlist_miss", 0),
    }


def _emit(obj, code=0):
    print(_dumps(obj, ensure_ascii=False))
    return code


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True)
    p.add_argument("--mode", choices=["evaluate", "compare"], required=True)
    p.add_argument("--baseline", default=None,
                   help="compare mode: frozen baseline manifest path")
    p.add_argument("--out", required=True)
    p.add_argument("--name", default="eval")
    args = p.parse_args(argv)

    def _load_frozen(path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            return None, f"manifest_unreadable:{e}"
        if not isinstance(data, dict) or data.get("frozen") is not True:
            return None, ("manifest_not_frozen:evaluate only consumes "
                          "frozen captures")
        if not isinstance(data.get("cases"), list):
            return None, "manifest_cases_invalid"
        return data, None

    manifest, err = _load_frozen(args.manifest)
    if err:
        return _emit({"ok": False, "error": err}, 2)
    cases = manifest["cases"]
    report = evaluate(cases, name=args.name)
    if args.mode == "compare":
        if not args.baseline:
            return _emit({"ok": False, "error":
                          "compare_requires_baseline_manifest"}, 2)
        baseline, err = _load_frozen(args.baseline)
        if err:
            return _emit({"ok": False, "error": "baseline_" + err}, 2)
        base_report = evaluate(baseline["cases"], name="baseline")
        report = {
            "candidate": report,
            "baseline": base_report,
            "delta": compare(base_report, report),
            # adoption is a human claim backed by the adversarial schema
            # (T02); a deterministic harness lane never self-validates.
            "verdict": "inconclusive",
            "verdict_taxonomy": list(ADVERSARIAL_VERDICTS),
            "adoption": "pending-evidence",
        }
    if Path(args.out).exists():
        return _emit({"ok": False,
                      "error": f"out exists: {args.out} (refusing to "
                               "overwrite; pick another --out or "
                               "delete it first)"}, 2)
    Path(args.out).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")
    if args.mode == "compare":
        return _emit({"ok": True, "out": str(args.out),
                      "verdict": report["verdict"],
                      "accuracy_delta": report["delta"]["accuracy_delta"],
                      "coverage_delta": report["delta"]["coverage_delta"]})
    return _emit({"ok": True, "out": str(args.out),
                  "total": report["total"],
                  "accuracy": report["accuracy"],
                  "coverage": report["coverage"],
                  "calibration_error": report["calibration_error"]})


if __name__ == "__main__":
    sys.exit(main())
