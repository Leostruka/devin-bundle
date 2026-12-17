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
def _manifest_repo(tmp_path, frontmatter, user_only_key=None):
    (tmp_path / "skills" / "demo").mkdir(parents=True)
    (tmp_path / "agents").mkdir()
    (tmp_path / "scripts").mkdir()
    (tmp_path / "skills" / "demo" / "SKILL.md").write_text(
        "---\n" + frontmatter + "---\n# demo\n",
        encoding="utf-8", newline="\n")
    entry = {
        "name": "demo",
        "purpose": "p",
        "export_hash": "0",
        "maturity": "standard",
    }
    if user_only_key is not None:
        entry["user_only"] = user_only_key
    manifest = {
        "skills": [entry], "agents": [], "scripts": [],
        "skill_count": 1, "agent_count": 0, "script_count": 0,
    }
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n",
                      encoding="utf-8", newline="\n")
    return target


def _sync(tmp_path):
    return subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=tmp_path,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=20)


def test_sync_derives_user_only_from_disable_model_invocation(tmp_path):
    # Picker rank-down consumes manifest user_only; the flag must be derived
    # mechanically from frontmatter or it drifts exactly like purpose did.
    target = _manifest_repo(
        tmp_path,
        "name: demo\ndescription: Use when x.\n"
        "disable-model-invocation: true\n")
    proc = _sync(tmp_path)
    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert rewritten["skills"][0].get("user_only") is True


def test_sync_derives_user_only_from_triggers_without_model(tmp_path):
    target = _manifest_repo(
        tmp_path,
        "name: demo\ndescription: Use when x.\ntriggers: [user]\n")
    proc = _sync(tmp_path)
    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert rewritten["skills"][0].get("user_only") is True


def test_sync_drops_user_only_when_skill_becomes_invocable(tmp_path):
    target = _manifest_repo(
        tmp_path,
        "name: demo\ndescription: Use when x.\ntriggers: [user, model]\n",
        user_only_key=True)
    proc = _sync(tmp_path)
    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert "user_only" not in rewritten["skills"][0]


def test_sync_absent_triggers_stays_invocable(tmp_path):
    # Absent triggers means default invocable; only explicit markers demote.
    target = _manifest_repo(
        tmp_path, "name: demo\ndescription: Use when x.\n")
    proc = _sync(tmp_path)
    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert "user_only" not in rewritten["skills"][0]


def test_sync_multiline_triggers_user_only(tmp_path):
    # continuous-improvement uses YAML dash-list triggers; the inline
    # bracket regex must not decide invocability blind to that shape.
    target = _manifest_repo(
        tmp_path,
        "name: demo\ndescription: Use when x.\n"
        "triggers:\n  - user\n")
    proc = _sync(tmp_path)
    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert rewritten["skills"][0].get("user_only") is True


def test_sync_multiline_triggers_with_model_stays_invocable(tmp_path):
    target = _manifest_repo(
        tmp_path,
        "name: demo\ndescription: Use when x.\n"
        "triggers:\n  - user\n  - model\n")
    proc = _sync(tmp_path)
    assert proc.returncode == 0, proc.stderr
    rewritten = json.loads(target.read_text(encoding="utf-8"))
    assert "user_only" not in rewritten["skills"][0]
