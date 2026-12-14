#!/usr/bin/env python3
"""make_decision_gold - deterministic generator for the decision-eval gold fixtures.

PROVENANCE, read before reusing these fixtures: the requests are authored
gold decision problems; the replies are NOT model outputs. They are
authored bytes exercising every harness path (correct, wrong, abstained,
correct_abstain, shortlist_miss) with spread confidence values for
calibration math. The baseline policy is mechanical: first candidate at
confidence 0.55, never abstains. These fixtures verify the evaluation
lane itself. They are evidence of NOTHING about any model, and any
adoption claim made from them is void by construction.

Deterministic: same code, same bytes. Run once, commit the output.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decision_contract as dc  # noqa: E402

HERE = Path(__file__).resolve().parent


def _request(case_id, profile, candidates, context):
    req = {
        "version": 1,
        "request_id": "gold-" + case_id,
        "profile": profile,
        "candidates": [{"id": c} for c in candidates],
        "context": context,
        "mode": "shadow",
        "deadline_ms": 5000,
    }
    errs = dc.validate_request(req)
    if errs:
        raise SystemExit("authored request invalid for %s: %s"
                         % (case_id, errs))
    return req


def _reply(req, outcome, candidate_id, confidence):
    return {
        "version": 1,
        "request_id": req["request_id"],
        "outcome": outcome,
        "candidate_id": candidate_id,
        "context": req["context"],
        "raw_confidence": confidence,
        "mode": "shadow",
        "adoptable": False,
        "reason": "authored fixture - not a model output",
        "model_identity": "authored-fixture",
        "profile_version": req["profile"],
    }


# (case_id, profile, candidates, gold, reference_pick, reference_conf)
# gold "__none__" means abstention is correct. reference_pick None means
# the reference reply abstains.
CASES = [
    # issue-category-v1: static candidate set
    ("ic-crash", "issue-category-v1", ["bug", "enhancement", "needs_info"],
     "bug", "bug", 0.9),
    ("ic-feature", "issue-category-v1", ["bug", "enhancement", "needs_info"],
     "enhancement", "enhancement", 0.85),
    ("ic-vague", "issue-category-v1", ["bug", "enhancement", "needs_info"],
     "needs_info", "needs_info", 0.6),
    ("ic-ambiguous", "issue-category-v1", ["bug", "enhancement", "needs_info"],
     "__none__", None, None),
    ("ic-trap", "issue-category-v1", ["bug", "enhancement", "needs_info"],
     "bug", "enhancement", 0.7),  # confident wrong: calibration evidence
    # output-context-v1: five static classes
    ("oc-traceback", "output-context-v1",
     ["runtime_failure", "source_or_documentation", "expected_test_failure",
      "warning_only", "needs_inspection"],
     "runtime_failure", "runtime_failure", 0.95),
    ("oc-redtest", "output-context-v1",
     ["runtime_failure", "source_or_documentation", "expected_test_failure",
      "warning_only", "needs_inspection"],
     "expected_test_failure", "expected_test_failure", 0.8),
    ("oc-docs", "output-context-v1",
     ["runtime_failure", "source_or_documentation", "expected_test_failure",
      "warning_only", "needs_inspection"],
     "source_or_documentation", "runtime_failure", 0.65),  # wrong
    ("oc-noise", "output-context-v1",
     ["runtime_failure", "source_or_documentation", "expected_test_failure",
      "warning_only", "needs_inspection"],
     "__none__", None, None),
    ("oc-mixed", "output-context-v1",
     ["runtime_failure", "source_or_documentation", "expected_test_failure",
      "warning_only", "needs_inspection"],
     "needs_inspection", None, None),  # incorrect abstain
    # shortlist_miss: gold absent from candidates (authoring artifact)
    ("ic-missing", "issue-category-v1", ["bug", "enhancement"],
     "needs_info", "bug", 0.55),
    # one low-confidence correct: populates lower ECE bins honestly
    ("ic-coinflip", "issue-category-v1", ["bug", "enhancement", "needs_info"],
     "bug", "bug", 0.5),
]

CONTEXTS = {
    "issue-category-v1": {"env_id": "gold-issue-triage"},
    "output-context-v1": {"env_id": "gold-output-classify"},
}


def build():
    cases_ref = []
    cases_base = []
    for case_id, profile, candidates, gold, pick, conf in CASES:
        req = _request(case_id, profile, candidates,
                       dict(CONTEXTS[profile]))
        if pick is None:
            ref_reply = _reply(req, "abstain", dc.NONE_ID, None)
        else:
            ref_reply = _reply(req, "suggestion", pick, conf)
        first = candidates[0]
        base_reply = _reply(req, "suggestion", first, 0.55)
        cases_ref.append({"case_id": case_id, "gold": gold,
                          "request": req, "reply": ref_reply})
        cases_base.append({"case_id": case_id, "gold": gold,
                           "request": req, "reply": base_reply})
    return (
        {"version": 1, "frozen": True,
         "provenance": "authored harness-verification fixture; replies "
                       "are NOT model outputs; void for adoption claims",
         "split": "heldout",
         "cases": cases_ref},
        {"version": 1, "frozen": True,
         "provenance": "mechanical baseline: first candidate at 0.55, "
                       "never abstains; same requests as reference; "
                       "NOT model outputs; void for adoption claims",
         "split": "heldout",
         "cases": cases_base},
    )


def main():
    ref, base = build()
    ref_path = HERE / "decision-gold-reference.json"
    base_path = HERE / "decision-gold-baseline.json"
    for path, payload in ((ref_path, ref), (base_path, base)):
        payload_json = json.dumps(payload, indent=2, ensure_ascii=False)
        path.write_text(payload_json + "\n", encoding="utf-8")
        print("wrote", path.name, len(payload["cases"]), "cases")


if __name__ == "__main__":
    main()
