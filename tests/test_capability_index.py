"""Tests for scripts/build-capability-index.py (issue 05, R3).

Machine-readable index of bundle capabilities (skills, extension CLIs,
scripts) with cost/permission metadata - input layer for progressive
capability activation. Deterministic, offline, envelope v2, --out guard.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "build-capability-index.py"


def _run(argv, cwd=None):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=cwd or ROOT)


def test_stdout_envelope_shape():
    proc = _run(["--json"])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "build-capability-index"
    result = payload["result"]
    assert "capabilities" in result
    assert isinstance(result["capabilities"], list)


def test_capabilities_have_required_fields():
    proc = _run(["--json"])
    caps = json.loads(proc.stdout)["result"]["capabilities"]
    assert len(caps) > 50, "bundle has 190+ skills alone"
    for cap in caps[:20]:
        assert "name" in cap and cap["name"]
        assert "kind" in cap and cap["kind"] in ("skill", "script", "extension")
        assert "summary" in cap
        assert "cost_bytes" in cap and isinstance(cap["cost_bytes"], int)


def test_covers_all_skills():
    proc = _run(["--json"])
    caps = json.loads(proc.stdout)["result"]["capabilities"]
    skill_names = {c["name"] for c in caps if c["kind"] == "skill"}
    skills_dir = ROOT / "skills"
    on_disk = {d.name for d in skills_dir.iterdir()
               if d.is_dir() and (d / "SKILL.md").is_file()}
    missing = on_disk - skill_names
    assert not missing, f"skills missing from index: {sorted(missing)[:5]}"


def test_deterministic_two_runs(tmp_path):
    out1 = tmp_path / "i1.json"
    out2 = tmp_path / "i2.json"
    p1 = _run(["--out", str(out1)])
    p2 = _run(["--out", str(out2)])
    assert p1.returncode == 0, p1.stderr
    assert p2.returncode == 0, p2.stderr
    assert out1.read_bytes() == out2.read_bytes(), "output must be deterministic"


def test_out_refuses_overwrite(tmp_path):
    out = tmp_path / "i.json"
    out.write_text("existing", encoding="utf-8")
    proc = _run(["--out", str(out)])
    assert proc.returncode != 0
    assert out.read_text(encoding="utf-8") == "existing"


def test_out_write_envelope(tmp_path):
    out = tmp_path / "i.json"
    proc = _run(["--out", str(out), "--json"])
    assert proc.returncode == 0, proc.stderr
    written = json.loads(out.read_text(encoding="utf-8"))
    caps = written["capabilities"] if "capabilities" in written else \
        written["result"]["capabilities"]
    assert len(caps) > 50


def test_sorted_output():
    proc = _run(["--json"])
    caps = json.loads(proc.stdout)["result"]["capabilities"]
    keys = [(c["kind"], c["name"]) for c in caps]
    assert keys == sorted(keys), "capabilities must be sorted"


def test_summaries_nonempty_for_skills():
    proc = _run(["--json"])
    caps = json.loads(proc.stdout)["result"]["capabilities"]
    skills = [c for c in caps if c["kind"] == "skill"]
    empty = [c["name"] for c in skills if not c["summary"].strip()]
    assert len(empty) == 0, f"empty summaries: {empty[:5]}"
