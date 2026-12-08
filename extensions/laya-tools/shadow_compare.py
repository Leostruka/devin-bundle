#!/usr/bin/env python3
"""shadow_compare - paired comparison of two decision engines over
frozen gold cases (issue 06 execution prep, R1).

The Kev-vs-Laya shadow evaluation is deferred on disk preflight, but
the comparison machinery is pure math over decision-record JSONL.
Building it now means execution day is capture+run. Consumes records
in the capture_eval-aligned schema:
{case_id, profile, decision, confidence, abstain, latency_ms,
 prompt_variant, model_id}.

Metrics per engine: accuracy vs gold, Brier (binary-on-correctness:
mean (confidence - correct)^2 - honest simplification, documented),
selective accuracy at abstention coverages 10/20/30% (drop lowest-
confidence X%, score the rest), option-order flip rate across
prompt_variant pairs, latency p50/p95.

Paired bootstrap: resample case ids with replacement (fixed seed for
reproducibility), recompute accuracy delta (challenger - incumbent).
accuracy_delta_pvalue = fraction of resamples with delta >= 0; small
values mean the challenger is consistently worse (one-sided bootstrap
p-value for H0: challenger not worse).

Kill criteria (issue 06): accuracy_below (delta<0 and p<0.05),
option_order_flip (>2%), brier_delta (>+0.02), memory_over_budget
(report-only until execution budgets exist), abstention_absent
(challenger never abstains anywhere).

Envelope v2, stdlib only, offline, read-only. Exit 0 on successful
comparison regardless of verdicts; non-zero only for operational
errors. Adoption decisions belong to humans.
"""
import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from laya_envelope import _stamp, _dumps  # noqa: E402

BOOTSTRAP_RESAMPLES = 2000
BOOTSTRAP_SEED = 20261208
COVERAGE_POINTS = (0.10, 0.20, 0.30)
FLIP_THRESHOLD = 0.02
BRIER_DELTA_THRESHOLD = 0.02
PVALUE_THRESHOLD = 0.05


def _load_jsonl(path):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _percentile(values, pct):
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct / 100.0
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return round(ordered[low] + (ordered[high] - ordered[low]) * frac, 2)


def _engine_stats(rows, goldmap):
    """Metrics over original-variant non-abstain records joined to gold."""
    originals = [r for r in rows
                 if r.get("prompt_variant", "original") == "original"]
    # abstained records are not answers: scoring them as wrong would
    # penalize abstention and corrupt the adoption verdict (probe fix)
    scored = [r for r in originals if r.get("case_id") in goldmap
              and not r.get("abstain")]
    correct = {r["case_id"]: r.get("decision") == goldmap[r["case_id"]]
               for r in scored}
    n = len(scored)
    accuracy = (sum(1 for v in correct.values() if v) / n) if n else 0.0
    brier = 0.0
    if n:
        brier = sum((float(r.get("confidence") or 0.0)
                     - (1.0 if correct[r["case_id"]] else 0.0)) ** 2
                    for r in scored) / n
    selective = {}
    for cov in COVERAGE_POINTS:
        ordered = sorted(scored,
                         key=lambda r: float(r.get("confidence") or 0.0))
        drop = int(len(ordered) * cov)
        kept = ordered[drop:]
        if kept:
            selective[str(int(cov * 100))] = round(
                sum(1 for r in kept if correct[r["case_id"]]) / len(kept), 4)
        else:
            selective[str(int(cov * 100))] = None
    latencies = [float(r.get("latency_ms") or 0.0) for r in scored]
    # option-order flip rate: cases with 2+ variants, decision differs
    by_case = {}
    for r in rows:
        if r.get("case_id") in goldmap:
            by_case.setdefault(r["case_id"], set()).add(r.get("decision"))
    permuted_cases = {}
    for r in rows:
        if r.get("prompt_variant", "original") != "original":
            permuted_cases.setdefault(r["case_id"], []).append(r)
    flips = 0
    pairs = 0
    for cid, variants in permuted_cases.items():
        orig = [r for r in originals if r.get("case_id") == cid]
        if not orig:
            continue
        pairs += 1
        decisions = {orig[0].get("decision")}
        decisions.update(v.get("decision") for v in variants)
        if len(decisions) > 1:
            flips += 1
    flip_rate = (flips / pairs) if pairs else 0.0
    abstain_rate = (sum(1 for r in rows if r.get("abstain")) / len(rows)
                    ) if rows else 0.0
    return {
        "cases_scored": n,
        "accuracy": round(accuracy, 4),
        "brier": round(brier, 4),
        "selective_accuracy": selective,
        "flip_rate": round(flip_rate, 4),
        "latency_p50_ms": _percentile(latencies, 50),
        "latency_p95_ms": _percentile(latencies, 95),
        "abstain_rate": round(abstain_rate, 4),
        "correct_by_case": correct,
    }


def _bootstrap_pvalue(inc_correct, chal_correct, resamples=BOOTSTRAP_RESAMPLES):
    """One-sided paired bootstrap p-value for H0: challenger not worse.

    Resamples shared case ids with replacement; delta = chal_acc -
    inc_acc per resample. pvalue = fraction of resamples with
    delta >= 0. Small pvalue = challenger consistently worse."""
    shared = sorted(set(inc_correct) & set(chal_correct))
    if len(shared) < 2:
        return None
    rng = random.Random(BOOTSTRAP_SEED)
    observed = (sum(1 for c in shared if chal_correct[c])
                - sum(1 for c in shared if inc_correct[c])) / len(shared)
    negative_or_zero = 0
    total = resamples
    ge_zero = 0
    for _ in range(resamples):
        sample = [rng.choice(shared) for _ in shared]
        delta = (sum(1 for c in sample if chal_correct[c])
                 - sum(1 for c in sample if inc_correct[c])) / len(sample)
        if delta >= 0:
            ge_zero += 1
        if delta <= 0:
            negative_or_zero += 1
    # one-sided p for "challenger worse": how often resampled delta is
    # non-negative despite observed inferiority
    if observed < 0:
        return round(ge_zero / total, 4)
    return round(negative_or_zero / total, 4)


def compare(inc_rows, chal_rows, goldmap):
    inc = _engine_stats(inc_rows, goldmap)
    chal = _engine_stats(chal_rows, goldmap)
    pvalue = _bootstrap_pvalue(inc["correct_by_case"],
                               chal["correct_by_case"])
    delta = round(chal["accuracy"] - inc["accuracy"], 4)
    brier_delta = round(chal["brier"] - inc["brier"], 4)
    kills = [
        {"criterion": "accuracy_below",
         "triggered": bool(delta < 0 and pvalue is not None
                           and pvalue < PVALUE_THRESHOLD),
         "detail": "delta %.4f, bootstrap p %s" % (delta, pvalue)},
        {"criterion": "option_order_flip",
         "triggered": chal["flip_rate"] > FLIP_THRESHOLD,
         "detail": "challenger flip rate %.4f (threshold %.2f)"
                   % (chal["flip_rate"], FLIP_THRESHOLD)},
        {"criterion": "brier_delta",
         "triggered": brier_delta > BRIER_DELTA_THRESHOLD,
         "detail": "brier delta %+.4f (threshold +%.2f)"
                   % (brier_delta, BRIER_DELTA_THRESHOLD)},
        {"criterion": "memory_over_budget",
         "triggered": False,
         "detail": "report-only until execution budgets are recorded"},
        {"criterion": "abstention_absent",
         "triggered": chal["abstain_rate"] == 0.0,
         "detail": "challenger abstain rate %.4f" % chal["abstain_rate"]},
    ]
    inc.pop("correct_by_case", None)
    chal.pop("correct_by_case", None)
    return {
        "incumbent": inc,
        "challenger": chal,
        "accuracy_delta": delta,
        "accuracy_delta_pvalue": pvalue,
        "brier_delta": brier_delta,
        "kill_criteria": kills,
        "disqualified": any(k["triggered"] for k in kills),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="paired shadow comparison of two decision engines")
    parser.add_argument("--incumbent", required=True)
    parser.add_argument("--challenger", required=True)
    parser.add_argument("--cases", required=True,
                        help="frozen cases.json with gold labels")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        inc_rows = _load_jsonl(args.incumbent)
        chal_rows = _load_jsonl(args.challenger)
        cases_doc = json.load(open(args.cases, encoding="utf-8"))
    except OSError as exc:
        print(_dumps({"ok": False, "error": "input_unreadable:%s" % exc}))
        return 2
    except ValueError as exc:
        print(_dumps({"ok": False, "error": "input_invalid_json:%s" % exc}))
        return 2
    goldmap = {c["case_id"]: c["gold"] for c in cases_doc.get("cases", [])
               if "case_id" in c and "gold" in c}
    if not goldmap:
        print(_dumps({"ok": False, "error": "cases_gold_empty"}))
        return 2

    result = compare(inc_rows, chal_rows, goldmap)
    payload = {"ok": True, "result": result}
    if args.json:
        print(_dumps(payload, indent=1))
    else:
        print(_dumps(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
