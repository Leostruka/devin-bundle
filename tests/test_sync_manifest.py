"""Regression tests for scripts/sync-manifest.py."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync-manifest.py"


def test_manifest_rewrite_preserves_lf_bytes(tmp_path):
    (tmp_path / "skills" / "demo").mkdir(parents=True)
    (tmp_path / "agents").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        "# demo\n", encoding="utf-8", newline="\n")
    (tmp_path / "agents" / "reviewer.md").write_text(
        "# reviewer\n", encoding="utf-8", newline="\n")
    (tmp_path / "scripts" / "tool.py").write_text(
        "print('ok')\n", encoding="utf-8", newline="\n")
    manifest = {
        "skills": [{"name": "demo", "export_hash": "0", "maturity": "standard"}],
        "agents": [{"name": "reviewer", "export_hash": "0"}],
        "scripts": [{"name": "tool.py", "export_hash": "0"}],
        "skill_count": 1,
        "agent_count": 1,
        "script_count": 1,
    }
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n",
                      encoding="utf-8", newline="\n")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=20)

    assert proc.returncode == 0, proc.stderr
    data = target.read_bytes()
    assert b"\r\n" not in data
    assert b"\n" in data
    rewritten = json.loads(data.decode("utf-8"))
    assert rewritten["skills"][0]["export_hash"] != "0"


def test_manifest_rewrite_preserves_escaped_unicode_bytes(tmp_path):
    (tmp_path / "skills" / "demo").mkdir(parents=True)
    (tmp_path / "agents").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        "# demo\n", encoding="utf-8", newline="\n")
    manifest = {
        "skills": [{
            "name": "demo",
            "purpose": "alpha \u2014 beta",
            "export_hash": "0",
            "maturity": "standard",
        }],
        "agents": [],
        "scripts": [],
        "skill_count": 1,
        "agent_count": 0,
        "script_count": 0,
    }
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n",
                      encoding="utf-8", newline="\n")
    before = target.read_bytes()
    assert b"\\u2014" in before

    proc = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=20)

    assert proc.returncode == 0, proc.stderr
    after = target.read_bytes()
    before_lines = before.decode("utf-8").splitlines()
    after_lines = after.decode("utf-8").splitlines()
    changed = [idx for idx, pair in enumerate(zip(before_lines, after_lines))
               if pair[0] != pair[1]]
    assert len(before_lines) == len(after_lines)
    assert len(changed) == 1
    assert "export_hash" in before_lines[changed[0]]
    assert b"\\u2014" in after


def test_manifest_sync_repairs_stale_skill_purpose(tmp_path):
    (tmp_path / "skills" / "demo").mkdir(parents=True)
    (tmp_path / "agents").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        "---\n"
        "name: demo\n"
        "description: Use when the new trigger applies. Covers concise discovery.\n"
        "---\n"
        "# demo\n",
        encoding="utf-8", newline="\n")
    manifest = {
        "skills": [{
            "name": "demo",
            "purpose": "Use when the old trigger applied.",
            "export_hash": "0",
            "maturity": "standard",
        }],
        "agents": [],
        "scripts": [],
        "skill_count": 1,
        "agent_count": 0,
        "script_count": 0,
    }
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n",
                      encoding="utf-8", newline="\n")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=20)

    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert rewritten["skills"][0]["purpose"] == (
        "Use when the new trigger applies. Covers concise discovery.")
