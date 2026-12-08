"""shadow_compare harness tests (issue 06 execution prep, R1).

The Kev-vs-Laya shadow evaluation is disk-blocked on model download,
but the comparison machinery is pure stdlib math over decision-record
JSONL. Building it now means execution day is capture+run only. These
tests pin the metrics contract against synthetic records: accuracy,
Brier, selective accuracy at coverage points, option-order flip rate,
latency percentiles, paired bootstrap, kill-criteria verdicts.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "laya-tools" / "shadow_compare.py"


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)


def _records(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def _gold(path, rows):
    json.dump({"cases": rows}, open(path, "w", encoding="utf-8"))


@pytest.fixture()
def fixture(tmp_path):
    """Two engines over 6 cases. challenger: 5/6 correct, confident.
    incumbent: 4/6 correct. Case c5/c6 have order-permutation variants."""
    cases = [{"case_id": "c%d" % i, "gold": "yes" if i % 2 == 0 else "no"}
             for i in range(1, 7)]
    gold = tmp_path / "cases.json"
    _gold(gold, cases)
    goldmap = {c["case_id"]: c["gold"] for c in cases}

    def mk(engine, correct_ids, flips=()):
        rows = []
        for c in cases:
            cid = c["case_id"]
            dec = c["gold"] if cid in correct_ids else (
                "no" if c["gold"] == "yes" else "yes")
            rows.append({"case_id": cid, "profile": "test-v1",
                         "decision": dec, "confidence": 0.9,
                         "abstain": False, "latency_ms": 10,
                         "prompt_variant": "original",
                         "model_id": engine})
            if cid in ("c5", "c6"):
                # permutation variant: flips decision when cid in flips
                dec2 = dec if cid not in flips else (
                    "no" if dec == "yes" else "yes")
                rows.append({"case_id": cid, "profile": "test-v1",
                             "decision": dec2, "confidence": 0.9,
                             "abstain": False, "latency_ms": 10,
                             "prompt_variant": "permuted",
                             "model_id": engine})
        return rows

    inc = tmp_path / "inc.jsonl"
    chal = tmp_path / "chal.jsonl"
    # incumbent correct on c1,c2,c3,c4 (4/6); challenger adds c5 (5/6),
    # challenger flips c6 under permutation (1 flip of 2 permuted = 50%)
    _records(inc, mk("incumbent", {"c1", "c2", "c3", "c4"}))
    _records(chal, mk("challenger", {"c1", "c2", "c3", "c4", "c5"},
                      flips={"c6"}))
    return {"gold": gold, "inc": inc, "chal": chal}


def test_envelope_and_accuracy(fixture):
    proc = _run(["--incumbent", str(fixture["inc"]),
                 "--challenger", str(fixture["chal"]),
                 "--cases", str(fixture["gold"]), "--json"])
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out["ok"] is True
    res = out["result"]
    assert res["incumbent"]["accuracy"] == pytest.approx(4 / 6, abs=1e-3)
    assert res["challenger"]["accuracy"] == pytest.approx(5 / 6, abs=1e-3)


def test_flip_rate_detected(fixture):
    proc = _run(["--incumbent", str(fixture["inc"]),
                 "--challenger", str(fixture["chal"]),
                 "--cases", str(fixture["gold"]), "--json"])
    res = json.loads(proc.stdout)["result"]
    # 1 flip over 2 permuted cases
    assert res["challenger"]["flip_rate"] == pytest.approx(0.5)
    assert res["incumbent"]["flip_rate"] == pytest.approx(0.0)


def test_kill_criteria_verdicts(fixture):
    proc = _run(["--incumbent", str(fixture["inc"]),
                 "--challenger", str(fixture["chal"]),
                 "--cases", str(fixture["gold"]), "--json"])
    res = json.loads(proc.stdout)["result"]
    kills = res["kill_criteria"]
    # flip rate 50% >> 2% threshold: must be disqualifying
    assert any(k["criterion"] == "option_order_flip" and k["triggered"]
               for k in kills)


def test_brier_and_latency_present(fixture):
    proc = _run(["--incumbent", str(fixture["inc"]),
                 "--challenger", str(fixture["chal"]),
                 "--cases", str(fixture["gold"]), "--json"])
    res = json.loads(proc.stdout)["result"]
    for side in ("incumbent", "challenger"):
        assert "brier" in res[side]
        assert "latency_p50_ms" in res[side]
        assert "latency_p95_ms" in res[side]
        assert "selective_accuracy" in res[side]


def test_bootstrap_pvalue_present(fixture):
    proc = _run(["--incumbent", str(fixture["inc"]),
                 "--challenger", str(fixture["chal"]),
                 "--cases", str(fixture["gold"]), "--json"])
    res = json.loads(proc.stdout)["result"]
    assert "accuracy_delta_pvalue" in res
    assert 0.0 <= res["accuracy_delta_pvalue"] <= 1.0


def test_missing_abstention_capability_flag(fixture):
    """System-1 must be able to say unsure: records where abstain is
    never available trigger the abstention kill criterion."""
    proc = _run(["--incumbent", str(fixture["inc"]),
                 "--challenger", str(fixture["chal"]),
                 "--cases", str(fixture["gold"]), "--json"])
    res = json.loads(proc.stdout)["result"]
    # fixture engines never abstain: criterion must report on it
    assert any(k["criterion"] == "abstention_absent" for k
               in res["kill_criteria"])


def test_missing_files_fail_loud(tmp_path):
    proc = _run(["--incumbent", str(tmp_path / "nope.jsonl"),
                 "--challenger", str(tmp_path / "nope2.jsonl"),
                 "--cases", str(tmp_path / "nope3.json"), "--json"])
    assert proc.returncode != 0
    out = json.loads(proc.stdout)
    assert out["ok"] is False


def test_abstained_cases_excluded_from_scoring(tmp_path):
    """Adversarial probe finding: abstained records were scored as wrong
    answers (decision None != gold), penalizing abstention in accuracy
    and Brier. An abstaining engine would look worse than a guessing
    one - corrupting the kill verdict on a P0 adoption decision."""
    import sys as _sys
    _sys.path.insert(0, "extensions/laya-tools")
    import shadow_compare as sc
    rows = [
        {"case_id": "c1", "decision": "yes", "confidence": 0.9,
         "abstain": False, "latency_ms": 1, "prompt_variant": "original"},
        {"case_id": "c2", "decision": None, "confidence": 0.1,
         "abstain": True, "latency_ms": 1, "prompt_variant": "original"},
    ]
    stats = sc._engine_stats(rows, {"c1": "yes", "c2": "no"})
    assert stats["cases_scored"] == 1  # abstain excluded
    assert stats["accuracy"] == 1.0    # the answered case was correct
    assert stats["abstain_rate"] == 0.5


def _big_fixture(tmp_path, challenger_correct):
    """n=40 cases, challenger correct on exactly challenger_correct ids.
    Incumbent correct on first 34. Abstentions present so abstention_absent
    does not mask the accuracy verdict."""
    cases = [{"case_id": "c%02d" % i, "gold": "yes" if i % 2 == 0 else "no"}
             for i in range(40)]
    gold = tmp_path / "cases.json"
    _gold(gold, cases)

    def mk(engine, correct_ids):
        rows = []
        for c in cases:
            cid = c["case_id"]
            dec = c["gold"] if cid in correct_ids else (
                "no" if c["gold"] == "yes" else "yes")
            rows.append({"case_id": cid, "profile": "test-v1",
                         "decision": dec, "confidence": 0.9,
                         "abstain": cid == "c00",  # one abstain: keeps
                         "latency_ms": 10,          # abstention_absent off
                         "prompt_variant": "original",
                         "model_id": engine})
        return rows

    inc_ids = {"c%02d" % i for i in range(34)}
    chal_ids = {"c%02d" % i for i in range(challenger_correct)}
    inc = tmp_path / "inc.jsonl"
    chal = tmp_path / "chal.jsonl"
    _records(inc, mk("incumbent", inc_ids))
    _records(chal, mk("challenger", chal_ids))
    return gold, inc, chal


def _kill_state(proc):
    payload = json.loads(proc.stdout)
    for k in payload["result"]["kill_criteria"]:
        if k["criterion"] == "accuracy_below":
            return k["triggered"], payload["result"]["accuracy_delta"]
    raise AssertionError("accuracy_below missing")


def test_accuracy_below_does_not_trigger_on_better_challenger(tmp_path):
    # mutation-test hole 2026-12-08: inverted accuracy sign passed 8/8 -
    # direction was never pinned. Winner must survive accuracy_below.
    gold, inc, chal = _big_fixture(tmp_path, 38)  # chal 38/40 vs inc 34/40
    proc = _run(["--incumbent", str(inc), "--challenger", str(chal),
                 "--cases", str(gold)])
    assert proc.returncode == 0, proc.stderr[-300:]
    trig, delta = _kill_state(proc)
    assert delta > 0
    assert trig is False


def test_accuracy_below_triggers_on_worse_challenger(tmp_path):
    gold, inc, chal = _big_fixture(tmp_path, 28)  # chal 28/40 vs inc 34/40
    proc = _run(["--incumbent", str(inc), "--challenger", str(chal),
                 "--cases", str(gold)])
    assert proc.returncode == 0, proc.stderr[-300:]
    trig, delta = _kill_state(proc)
    assert delta < 0
    assert trig is True


def _calib_fixture(tmp_path, chal_err_conf, inc_err_conf):
    """Both engines identical decisions (34/40 correct); confidence differs
    only on errors - isolates calibration. Abstention present."""
    cases = [{"case_id": "c%02d" % i, "gold": "yes" if i % 2 == 0 else "no"}
             for i in range(40)]
    gold = tmp_path / "cases.json"
    _gold(gold, cases)
    correct_ids = {"c%02d" % i for i in range(34)}

    def mk(engine, err_conf):
        rows = []
        for c in cases:
            cid = c["case_id"]
            ok = cid in correct_ids
            dec = c["gold"] if ok else ("no" if c["gold"] == "yes" else "yes")
            rows.append({"case_id": cid, "profile": "test-v1",
                         "decision": dec,
                         "confidence": 0.9 if ok else err_conf,
                         "abstain": cid == "c00",
                         "latency_ms": 10,
                         "prompt_variant": "original",
                         "model_id": engine})
        return rows

    inc = tmp_path / "inc.jsonl"
    chal = tmp_path / "chal.jsonl"
    _records(inc, mk("incumbent", inc_err_conf))
    _records(chal, mk("challenger", chal_err_conf))
    return gold, inc, chal


def _brier_kill(proc):
    payload = json.loads(proc.stdout)
    for k in payload["result"]["kill_criteria"]:
        if k["criterion"] == "brier_delta":
            return k["triggered"], payload["result"]["brier_delta"]
    raise AssertionError("brier_delta missing")


def test_brier_delta_triggers_on_worse_calibrated_challenger(tmp_path):
    # mutation-test hole 2026-12-08: inverted brier sign passed 10/10.
    # Challenger overconfident on errors (1.0) vs incumbent hedged (0.5):
    # brier delta approx +0.11, far past the +0.02 threshold.
    gold, inc, chal = _calib_fixture(tmp_path, 1.0, 0.5)
    proc = _run(["--incumbent", str(inc), "--challenger", str(chal),
                 "--cases", str(gold)])
    assert proc.returncode == 0, proc.stderr[-300:]
    trig, delta = _brier_kill(proc)
    assert delta > 0.02
    assert trig is True


def test_brier_delta_not_triggered_on_better_calibrated_challenger(tmp_path):
    gold, inc, chal = _calib_fixture(tmp_path, 0.5, 1.0)
    proc = _run(["--incumbent", str(inc), "--challenger", str(chal),
                 "--cases", str(gold)])
    assert proc.returncode == 0, proc.stderr[-300:]
    trig, delta = _brier_kill(proc)
    assert delta < 0
    assert trig is False
