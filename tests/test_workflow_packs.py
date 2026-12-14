"""Tests for extensions/workflow-packs/packs.py (ticket 06).

Gate of record: `python -m pytest tests/test_workflow_packs.py -q`.
Contract pins: manifest parsed never executed (forbidden keys fail
closed), invalid pack fails closed, valid pack passes gold, rollback
restores exact prior trust level, infra failure is not a behavioral
failure.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "extensions" / "workflow-packs" / "packs.py"
EXAMPLE = REPO / "extensions" / "workflow-packs" / "examples" \
    / "trivial-pack"


def run(*argv):
    proc = subprocess.run(
        [sys.executable, str(CLI)] + [str(a) for a in argv],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=str(REPO))
    out = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc.returncode, out


def copy_pack(tmp_path):
    dst = tmp_path / "pack"
    shutil.copytree(EXAMPLE, dst)
    return dst


def write_pack(pack_dir, manifest):
    (pack_dir / "pack.json").write_text(
        json.dumps(manifest, indent=1) + "\n", encoding="utf-8")


def load_manifest(pack_dir):
    return json.loads(
        (pack_dir / "pack.json").read_text(encoding="utf-8"))


# ---- lint ----

def test_lint_valid_pack_passes():
    rc, out = run("lint", EXAMPLE)
    assert rc == 0
    assert out["verdict"] == "validated"
    assert out["problems"] == []


def test_envelope_stamped():
    rc, out = run("lint", EXAMPLE)
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "workflow-packs"


def test_missing_manifest_fails_closed(tmp_path):
    rc, out = run("lint", tmp_path)
    assert rc == 2
    assert out["ok"] is False
    assert out["error"]["code"] == "manifest_missing"


def test_forbidden_executable_key_fails_closed(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["onboard"] = {"command": "echo hi"}
    write_pack(pack, data)
    rc, out = run("lint", pack)
    assert rc == 1
    assert out["verdict"] == "rejected"
    assert any("forbidden executable key" in p for p in out["problems"])


def test_forbidden_key_nested_in_gold_case(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["gold_cases"][0]["expect"]["script"] = "x"
    write_pack(pack, data)
    rc, out = run("lint", pack)
    assert rc == 1
    assert any("forbidden" in p for p in out["problems"])


def test_unreachable_state_fails(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["states"].append("orphan")
    write_pack(pack, data)
    rc, out = run("lint", pack)
    assert rc == 1
    assert any("unreachable" in p for p in out["problems"])


def test_path_traversal_fixture_rejected(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["gold_cases"][0]["fixture"] = "../../etc/passwd"
    write_pack(pack, data)
    rc, out = run("lint", pack)
    assert rc == 1
    assert any("inside pack dir" in p for p in out["problems"])


def test_absolute_path_fixture_rejected(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["gold_cases"][0]["fixture"] = "/etc/passwd"
    write_pack(pack, data)
    rc, out = run("lint", pack)
    assert rc == 1


def test_bad_gate_rejected(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["transitions"][0]["gate"] = "teleport"
    write_pack(pack, data)
    rc, out = run("lint", pack)
    assert rc == 1
    assert any("gate" in p for p in out["problems"])


# ---- gold ----

def test_gold_valid_pack_validated():
    rc, out = run("gold", EXAMPLE)
    assert rc == 0
    assert out["verdict"] == "validated"
    assert len(out["cases"]) == 2
    assert all(c["verdict"] == "validated" for c in out["cases"])


def test_gold_field_mismatch_rejected(tmp_path):
    pack = copy_pack(tmp_path)
    (pack / "fixtures" / "g1.json").write_text(
        json.dumps({"status": "broken", "items": 1}), encoding="utf-8")
    rc, out = run("gold", pack)
    assert rc == 1
    assert out["verdict"] == "rejected"
    assert out["cases"][0]["verdict"] == "rejected"


def test_gold_missing_fixture_is_infra_not_behavioral(tmp_path):
    pack = copy_pack(tmp_path)
    # fixture listed in manifest but deleted after lint-passing shape;
    # lint catches missing files, so craft: file exists at lint then
    # is corrupted. unreadable JSON parse failure = infra_failure.
    (pack / "fixtures" / "g1.json").write_text(
        "{not json", encoding="utf-8")
    rc, out = run("gold", pack)
    assert rc == 1
    assert out["verdict"] == "infra_failure"
    assert out["cases"][0]["verdict"] == "infra_failure"
    # second case still evaluated, failure classification per-case
    assert out["cases"][1]["verdict"] == "validated"


# ---- dry-run ----

def test_dry_run_reaches_terminal():
    rc, out = run("dry-run", EXAMPLE)
    assert rc == 0
    assert out["verdict"] == "validated"
    assert out["reason"].startswith("terminal state")
    gates = [s["gate"] for s in out["steps"]]
    assert gates == ["auto", "gold"]


def test_dry_run_human_gate_inconclusive(tmp_path):
    pack = copy_pack(tmp_path)
    data = load_manifest(pack)
    data["transitions"][0]["gate"] = "human"
    write_pack(pack, data)
    rc, out = run("dry-run", pack)
    assert rc == 1
    assert out["verdict"] == "inconclusive"
    assert "human gate" in out["reason"]


def test_dry_run_gold_failure_blocks(tmp_path):
    pack = copy_pack(tmp_path)
    (pack / "fixtures" / "g1.json").write_text(
        json.dumps({"status": "broken"}), encoding="utf-8")
    (pack / "fixtures" / "g2.json").write_text(
        json.dumps({"status": "broken"}), encoding="utf-8")
    rc, out = run("dry-run", pack)
    assert rc == 1
    assert out["verdict"] == "rejected"
    assert out["steps"][-1]["outcome"] == "gold:rejected"


# ---- progressive trust ----

def test_promote_requires_gold(tmp_path):
    pack = copy_pack(tmp_path)
    sf = tmp_path / "state.json"
    (pack / "fixtures" / "g1.json").write_text(
        json.dumps({"status": "broken"}), encoding="utf-8")
    (pack / "fixtures" / "g2.json").write_text(
        json.dumps({"status": "broken"}), encoding="utf-8")
    rc, out = run("promote", pack, "--state-file", sf)
    assert rc == 1
    assert out["verdict"] == "rejected"
    assert not sf.exists() or json.loads(
        sf.read_text(encoding="utf-8")).get("level") in (None, "shadow")


def test_promote_then_rollback_restores_exact_state(tmp_path):
    pack = copy_pack(tmp_path)
    sf = tmp_path / "state.json"

    rc, out = run("status", pack, "--state-file", sf)
    assert out["level"] == "shadow"

    rc, out = run("promote", pack, "--state-file", sf)
    assert rc == 0
    assert out["level"] == "assist"

    rc, out = run("rollback", pack, "--state-file", sf)
    assert rc == 0
    assert out["verdict"] == "validated"
    assert out["level"] == "shadow"

    rc, out = run("status", pack, "--state-file", sf)
    assert out["level"] == "shadow"


def test_rollback_without_history_inconclusive(tmp_path):
    pack = copy_pack(tmp_path)
    sf = tmp_path / "state.json"
    rc, out = run("rollback", pack, "--state-file", sf)
    assert rc == 1
    assert out["verdict"] == "inconclusive"


def test_double_promote_double_rollback(tmp_path):
    pack = copy_pack(tmp_path)
    sf = tmp_path / "state.json"
    for _ in range(2):
        rc, out = run("promote", pack, "--state-file", sf)
        assert rc == 0
    assert out["level"] == "auto"
    for _ in range(2):
        rc, out = run("rollback", pack, "--state-file", sf)
        assert rc == 0
    assert out["level"] == "shadow"
    # third rollback: history exhausted
    rc, out = run("rollback", pack, "--state-file", sf)
    assert out["verdict"] == "inconclusive"


def test_promote_at_max_inconclusive(tmp_path):
    pack = copy_pack(tmp_path)
    sf = tmp_path / "state.json"
    for _ in range(2):
        run("promote", pack, "--state-file", sf)
    rc, out = run("promote", pack, "--state-file", sf)
    assert rc == 1
    assert out["verdict"] == "inconclusive"
    assert out["level"] == "auto"

def test_state_file_refuses_to_clobber_foreign_file(tmp_path):
    """Adversarial hardening: --state-file pointing at an existing file
    that does not parse as our state shape must NOT be overwritten.
    Silent fallback-to-initial + promote would clobber user data."""
    pack = copy_pack(tmp_path)
    foreign = tmp_path / "important.json"
    foreign.write_text(json.dumps({"user": "data", "irreplaceable": True}),
                       encoding="utf-8")
    rc, out = run("promote", pack, "--state-file", foreign)
    assert rc != 0
    assert json.loads(foreign.read_text(encoding="utf-8"))["user"] == "data"


def test_state_file_valid_but_shapeless_also_protected(tmp_path):
    """Valid JSON, wrong shape: same protection."""
    pack = copy_pack(tmp_path)
    foreign = tmp_path / "other.json"
    foreign.write_text(json.dumps({"level": "definitely-not-mine"}),
                       encoding="utf-8")
    # hmm - shapeless-with-level is indistinguishable from a foreign
    # level value; corruption of OUR file should fail closed, so both
    # cases share the refusal path
    rc, out = run("promote", pack, "--state-file", foreign)
    assert rc != 0


def test_corrupt_own_state_file_fails_closed_not_silent(tmp_path):
    """A corrupted state file must surface loudly, never silently
    downgrade trust to initial - silent downgrade erases the trust
    record that progressive trust exists to keep."""
    pack = copy_pack(tmp_path)
    sf = tmp_path / "state.json"
    rc, out = run("promote", pack, "--state-file", sf)
    assert rc == 0
    sf.write_text("{corrupted", encoding="utf-8")
    rc, out = run("promote", pack, "--state-file", sf)
    assert rc != 0
    assert out["ok"] is False

