"""Structural contract for scripts/staged-artifact-guard.py."""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "scripts", "staged-artifact-guard.py")
PRE_EXEC = os.path.join(ROOT, "scripts", "pre-exec-guard.py")


def test_guard_is_registered_between_signature_and_push_green():
    src = open(PRE_EXEC, encoding="utf-8").read()
    sig = src.index("'check-ai-signature.py'")
    guard = src.index("'staged-artifact-guard.py'")
    push = src.index("'check-push-green.py'")
    assert sig < guard < push


def test_guard_has_no_network_or_shell_execution_surface():
    src = open(SCRIPT, encoding="utf-8").read()
    forbidden = (
        "socket", "requests", "urllib", "http.client", "shell=True",
        "os.system", "subprocess.Popen", "pty", "paramiko",
    )
    assert not [word for word in forbidden if word in src]


def test_git_calls_centralize_timeout_and_capture():
    src = open(SCRIPT, encoding="utf-8").read()
    assert "GIT_TIMEOUT_SECONDS = 2" in src
    assert re.search(r"timeout=GIT_TIMEOUT_SECONDS", src)
    assert "capture_output=True" in src
    assert len(re.findall(r"subprocess\.run\(", src)) == 1


def test_block_output_is_single_utf8_json_envelope(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.com"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"],
                   check=True, capture_output=True)
    blob = repo / "proof.mp4"
    blob.write_bytes(b"\0" * (300 * 1024))
    subprocess.run(["git", "-C", str(repo), "add", "proof.mp4"], check=True,
                   capture_output=True)
    payload = {
        "hook_event_name": "PreToolUse", "tool_name": "exec",
        "tool_input": {"command": "git commit -m x", "workdir": str(repo)},
    }
    proc = subprocess.run(
        [sys.executable, SCRIPT], input=json.dumps(payload),
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 2
    assert proc.stderr == ""
    obj = json.loads(proc.stdout)
    assert obj["decision"] == "block"
    assert obj["reason"].startswith("staged-artifact-guard: commit blocked")
    assert "corrective: git restore --staged --" in obj["reason"]


def test_consolidated_metrics_include_guard_script(tmp_path):
    (tmp_path / ".devin").mkdir()
    payload = {
        "hook_event_name": "PreToolUse", "tool_name": "exec",
        "tool_input": {"command": "git status", "workdir": str(ROOT)},
    }
    env = os.environ.copy()
    env["DEVIN_PROJECT_DIR"] = str(tmp_path)
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "pre-exec-guard.py")],
        input=json.dumps(payload), capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=ROOT, env=env, timeout=60)
    assert proc.returncode == 0
    metrics = tmp_path / ".devin" / "ledgers" / "metrics.jsonl"
    assert metrics.exists()
    rows = [json.loads(line) for line in metrics.read_text(
        encoding="utf-8").splitlines() if line.strip()]
    assert rows
    assert "staged-artifact-guard.py" in rows[-1]["timings_ms"]
    assert "staged-artifact-guard.py" in rows[-1]["script_stats"]


def test_consolidated_write_to_process_submission_reaches_guard(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.com"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"],
                   check=True, capture_output=True)
    (repo / "proof.mp4").write_bytes(b"\0" * (300 * 1024))
    subprocess.run(["git", "-C", str(repo), "add", "proof.mp4"], check=True,
                   capture_output=True)
    payload = {
        "hook_event_name": "PreToolUse", "session_id": "sag-wtp-test",
        "tool_name": "write_to_process",
        "tool_input": {"shell_id": "shell-a", "text_input": "git commit -m x\r"},
    }
    env = os.environ.copy()
    env["DEVIN_PROJECT_DIR"] = str(tmp_path)
    env["DEVIN_STATE_DIR"] = str(tmp_path / "state")
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "pre-exec-guard.py")],
        input=json.dumps(payload), capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=repo, env=env, timeout=60)
    assert proc.returncode == 2
    obj = json.loads(proc.stdout)
    assert obj["decision"] == "block"
    assert "staged-artifact-guard" in obj["reason"]
    assert "proof.mp4" in obj["reason"]


def test_consolidated_write_to_process_split_submit_reaches_guard(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.com"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"],
                   check=True, capture_output=True)
    (repo / "proof.mp4").write_bytes(b"\0" * (300 * 1024))
    subprocess.run(["git", "-C", str(repo), "add", "proof.mp4"], check=True,
                   capture_output=True)
    env = os.environ.copy()
    env["DEVIN_PROJECT_DIR"] = str(tmp_path)
    env["DEVIN_STATE_DIR"] = str(tmp_path / "state")
    script = os.path.join(ROOT, "scripts", "pre-exec-guard.py")

    def run_part(tool_input):
        payload = {
            "hook_event_name": "PreToolUse", "session_id": "sag-wtp-split",
            "tool_name": "write_to_process", "tool_input": tool_input,
        }
        return subprocess.run(
            [sys.executable, script], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=repo, env=env, timeout=60)

    partial = run_part({"shell_id": "shell-split", "text_input": "git commit -m x"})
    assert partial.returncode == 0
    submit = run_part({"shell_id": "shell-split", "bytes_input": "<CR>"})
    assert submit.returncode == 2
    obj = json.loads(submit.stdout)
    assert obj["decision"] == "block"
    assert "staged-artifact-guard" in obj["reason"]


def test_consolidated_write_to_process_prior_cd_scopes_commit_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.com"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"],
                   check=True, capture_output=True)
    (repo / "proof.mp4").write_bytes(b"\0" * (300 * 1024))
    subprocess.run(["git", "-C", str(repo), "add", "proof.mp4"], check=True,
                   capture_output=True)
    env = os.environ.copy()
    env["DEVIN_PROJECT_DIR"] = str(tmp_path)
    env["DEVIN_STATE_DIR"] = str(tmp_path / "state")
    script = os.path.join(ROOT, "scripts", "pre-exec-guard.py")

    def run_text(text):
        payload = {
            "hook_event_name": "PreToolUse", "session_id": "sag-wtp-cd",
            "tool_name": "write_to_process",
            "tool_input": {"shell_id": "shell-cd", "text_input": text},
        }
        return subprocess.run(
            [sys.executable, script], input=json.dumps(payload),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=tmp_path, env=env, timeout=60)

    cd = run_text('cd "' + repo.as_posix() + '"\r')
    assert cd.returncode == 0
    submit = run_text("git commit -m x\r")
    assert submit.returncode == 2
    obj = json.loads(submit.stdout)
    assert obj["decision"] == "block"
    assert "proof.mp4" in obj["reason"]
