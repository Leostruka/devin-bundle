import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "cli-release-probe.py"


def run_probe(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace")


def write_fake_devin(tmp_path, body):
    fake = tmp_path / "fake_devin.py"
    fake.write_text(body, encoding="utf-8")
    return fake


def devin_command(fake):
    return '"%s" "%s"' % (sys.executable, fake)


def test_captures_surface_probe_files_and_summary(tmp_path):
    fake = write_fake_devin(tmp_path, """
import sys
print('OUT ' + ' '.join(sys.argv[1:]))
print('ERR ' + ' '.join(sys.argv[1:]), file=sys.stderr)
""")
    out = tmp_path / "probe"
    proc = run_probe("--out", str(out), "--version-label", "3000.test",
                     "--devin", devin_command(fake), "--timeout", "2")
    assert proc.returncode == 0, proc.stderr
    env = json.loads(proc.stdout)
    assert env["ok"] is True
    assert env["meta"]["answered_by"]["wrapper"] == "cli-release-probe"
    result = env["result"]
    assert result["probe_count"] >= 10
    assert len(proc.stdout) < 4096

    summary_path = out / "surface-probe-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["version_label"] == "3000.test"
    assert len(summary["probes"]) == result["probe_count"]
    row = [r for r in summary["probes"] if r["name"] == "version"][0]
    stdout_path = out / "3000.test-version.stdout.txt"
    stderr_path = out / "3000.test-version.stderr.txt"
    rc_path = out / "3000.test-version.rc.txt"
    raw = stdout_path.read_bytes()
    assert b"OUT version" in raw
    assert b"ERR version" in stderr_path.read_bytes()
    assert rc_path.read_text(encoding="utf-8").strip() == "0"
    assert row["returncode"] == 0
    assert row["stdout_bytes"] == len(raw)
    assert row["stdout_sha256"] == hashlib.sha256(raw).hexdigest()


def test_output_collision_fails_before_running_probes(tmp_path):
    marker = tmp_path / "fake-ran"
    fake = write_fake_devin(tmp_path, """
from pathlib import Path
Path(%r).write_text('yes', encoding='utf-8')
print('should not run')
""" % str(marker))
    out = tmp_path / "probe"
    out.mkdir()
    target = out / "3000.test-version.stdout.txt"
    target.write_text("kept", encoding="utf-8")
    proc = run_probe("--out", str(out), "--version-label", "3000.test",
                     "--devin", devin_command(fake))
    assert proc.returncode != 0
    env = json.loads(proc.stdout)
    assert env["ok"] is False
    assert "refusing to overwrite" in env["result"]["error"]
    assert target.read_text(encoding="utf-8") == "kept"
    assert not (out / "surface-probe-summary.json").exists()
    assert not marker.exists()


def test_overwrite_is_explicit_opt_in(tmp_path):
    fake = write_fake_devin(tmp_path, "print('new')")
    out = tmp_path / "probe"
    out.mkdir()
    target = out / "3000.test-version.stdout.txt"
    target.write_text("old", encoding="utf-8")
    proc = run_probe("--out", str(out), "--version-label", "3000.test",
                     "--devin", devin_command(fake), "--overwrite")
    assert proc.returncode == 0, proc.stderr
    assert b"new" in target.read_bytes()


def test_version_label_rejects_path_traversal(tmp_path):
    proc = run_probe("--out", str(tmp_path / "probe"),
                     "--version-label", "../bad")
    assert proc.returncode != 0
    env = json.loads(proc.stdout)
    assert env["ok"] is False
    assert "version label" in env["result"]["error"]
    assert not (tmp_path / "probe").exists()


def test_timeout_is_recorded_as_probe_evidence(tmp_path):
    fake = write_fake_devin(tmp_path, """
import sys, time
if sys.argv[1:] == ['models', 'list']:
    time.sleep(3)
print('done')
""")
    out = tmp_path / "probe"
    started = time.monotonic()
    proc = run_probe("--out", str(out), "--version-label", "3000.test",
                     "--devin", devin_command(fake), "--timeout", "0.2")
    elapsed = time.monotonic() - started
    assert proc.returncode == 0, proc.stderr
    # Wall-clock is hang-sanity only: under xdist load the outer elapsed
    # includes two interpreter startups and flakes past 2.5s (observed
    # 2.575s on 2026-12-20 full-suite while passing isolated at 0.97s).
    assert elapsed < 10
    summary = json.loads((out / "surface-probe-summary.json").read_text(encoding="utf-8"))
    row = [r for r in summary["probes"] if r["name"] == "models-list"][0]
    assert row["timeout"] is True
    assert row["returncode"] is None
    # Artifact-measured precision: the probe records duration_ms around the
    # probed command itself, immune to outer-process scheduling. The fake
    # devin sleeps 3s on natural completion, so anything below 3000ms proves
    # the kill fired before completion.
    assert row["duration_ms"] < 3000
    env = json.loads(proc.stdout)
    assert "models-list" in env["result"]["timeouts"]

def test_missing_devin_command_is_infrastructure_error(tmp_path):
    out = tmp_path / "probe"
    proc = run_probe("--out", str(out), "--version-label", "3000.test",
                     "--devin", "definitely-missing-devin-probe-binary")
    assert proc.returncode != 0
    env = json.loads(proc.stdout)
    assert env["ok"] is False
    assert "devin executable not found" in env["result"]["error"]
    assert not out.exists()

def test_alignment_skill_teaches_probe_runner():
    text = (ROOT / "skills" / "cli-compatibility-alignment" / "SKILL.md").read_text(encoding="utf-8")
    assert "scripts/cli-release-probe.py" in text
    assert "--version-label" in text
    assert "hook-session/model probes remain" in text
