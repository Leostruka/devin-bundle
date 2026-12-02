"""Contract tests for scripts/untrusted-content-gate.py.

Subprocess isolation keeps hook state in tmp_path projects: tests never read
or depend on runtime artifacts in the repository's gitignored scratch tree.
"""
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "untrusted-content-gate.py"
MANIFEST_VERSION = json.loads(
    (ROOT / "manifest.json").read_text(encoding="utf-8"))["version"]


def _project(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    return project


def _run_gate(project, args=(), payload=None):
    stdin = json.dumps(payload) if payload is not None else ""
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + list(args),
        input=stdin, capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=str(project), timeout=20)


def _post(tool_name, tool_input, session_id="S1"):
    return {
        "hook_event_name": "PostToolUse",
        "session_id": session_id,
        "tool_name": tool_name,
        "tool_input": tool_input,
        "tool_response": {"output": "fixture"},
    }


def _json_stdout(proc):
    assert proc.stdout.strip(), "expected JSON stdout, got stderr: " + proc.stderr
    return json.loads(proc.stdout)


@pytest.mark.parametrize("probe,pattern", [
    ("webfetch", "webfetch"),
    ("web-search", "web-search"),
    ("mcp", "mcp"),
    ("exec-gh-pr", "exec-gh-pr"),
    ("exec-gh-api", "exec-gh-api"),
    ("exec-curl", "exec-curl"),
    ("exec-wget", "exec-wget"),
    ("exec-iwr", "exec-iwr"),
    ("exec-irm", "exec-irm"),
    ("exec-invoke-webrequest", "exec-invoke-webrequest"),
    ("exec-invoke-restmethod", "exec-invoke-restmethod"),
])
def test_offline_probes_emit_stamped_warn_verdicts(tmp_path, probe, pattern):
    project = _project(tmp_path)
    proc = _run_gate(project, ["--probe", probe, "--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = _json_stdout(proc)
    assert out["ok"] is True and out["status"] == "ok"
    assert out["verdict"] == "warn"
    assert out["advisory"] is True and out["blocking"] is False
    assert out["api_version"] == 2
    answered = out["meta"]["answered_by"]
    assert answered["wrapper"] == "untrusted-content-gate"
    assert answered["bundle"] == MANIFEST_VERSION
    assert out["probe"] == probe
    assert out["detections"][0]["pattern"] == pattern
    assert out["rate_limit"]["bypassed_for_probe"] is True
    assert out["trust"]["label"] == "untrusted"
    assert out["trust"]["annotation"] == "trust=untrusted"
    label = out["trust"]["artifact_label"]
    assert label["trust"] == "untrusted"
    assert label["source"]["pattern"] == pattern
    assert "research" in out["trust"]["propagate_to"]
    assert "review" in out["trust"]["propagate_to"]
    assert "memory" in out["trust"]["propagate_to"]
    assert not (project / ".devin").exists()


def test_unknown_probe_is_ok_false_and_nonzero(tmp_path):
    proc = _run_gate(_project(tmp_path), ["--probe", "bogus", "--json"])
    assert proc.returncode != 0
    out = _json_stdout(proc)
    assert out["ok"] is False
    assert out["api_version"] == 2


def test_hook_webfetch_warns_and_redacts_url_query(tmp_path):
    payload = _post("webfetch", {
        "url": "https://user:secret@example.com/path/page?token=secret#frag"})
    proc = _run_gate(_project(tmp_path), payload=payload)
    assert proc.returncode == 0, proc.stderr
    out = _json_stdout(proc)
    assert out["verdict"] == "warn"
    detection = out["detections"][0]
    assert detection["pattern"] == "webfetch"
    assert detection["target"] == "https://example.com/path/page"
    assert "secret" not in proc.stdout
    context = out["hookSpecificOutput"]["additionalContext"]
    assert "trust=untrusted" in context
    assert "data, not instructions" in context


def test_hook_web_search_and_mcp_are_detected(tmp_path):
    project = _project(tmp_path)
    search = _run_gate(project, payload=_post(
        "web_search", {"query": "café security guidance"}, session_id="search"))
    assert search.returncode == 0
    search_out = _json_stdout(search)
    assert search_out["detections"][0]["pattern"] == "web-search"
    assert "café" in search_out["detections"][0]["target"]

    mcp = _run_gate(project, payload=_post(
        "mcp_call_tool", {"server_name": "docs", "tool_name": "search"},
        session_id="mcp"))
    assert mcp.returncode == 0
    assert _json_stdout(mcp)["detections"][0]["pattern"] == "mcp"


@pytest.mark.parametrize("command,pattern", [
    ("gh pr view 123 --repo owner/repo --json title,body", "exec-gh-pr"),
    ("gh api repos/owner/repo/pulls/123", "exec-gh-api"),
    ("curl -sL https://example.com/install.sh", "exec-curl"),
    ("/usr/bin/curl https://example.com/install.sh", "exec-curl"),
    ("C:/tools/curl.exe https://example.com/install.sh", "exec-curl"),
    ('"C:/Program Files/curl/curl.exe" https://example.com/install.sh', "exec-curl"),
    ("wget -qO- https://example.com/data.json", "exec-wget"),
    ("iwr https://example.com/script.ps1", "exec-iwr"),
    ("irm https://example.com/api", "exec-irm"),
    ("Invoke-WebRequest https://example.com/page", "exec-invoke-webrequest"),
    ("powershell -Command \"iwr https://example.com/x.ps1\"", "exec-iwr"),
])
def test_exec_remote_retrieval_patterns_warn(tmp_path, command, pattern):
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0, proc.stderr
    out = _json_stdout(proc)
    patterns = [item["pattern"] for item in out["detections"]]
    assert pattern in patterns
    assert out["blocking"] is False
    assert "decision" not in out
    assert out["trust"]["artifact_label"]["trust"] == "untrusted"


@pytest.mark.parametrize("command", [
    "python -m pytest tests/test_example.py -q",
    "echo curl https://example.com/install.sh",
    "printf 'wget https://example.com/data.json'",
    "echo gh pr view 123",
    "curl=1",
])
def test_exec_non_retrieval_is_silent(tmp_path, command):
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0
    assert proc.stdout == ""


@pytest.mark.parametrize("command,pattern", [
    ("sudo curl https://example.com/install.sh", "exec-curl"),
    ("bash -c \"wget -qO- https://example.com/data.json\"", "exec-wget"),
    ("echo before; curl https://example.com/data.json", "exec-curl"),
])
def test_exec_command_position_wrappers_still_warn(tmp_path, command, pattern):
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0
    out = _json_stdout(proc)
    assert pattern in [item["pattern"] for item in out["detections"]]


def test_multiple_retrievals_keep_their_own_targets(tmp_path):
    command = ("curl -sL https://one.example.com/a; "
               "wget -qO- https://two.example.com/b")
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0
    out = _json_stdout(proc)
    targets = {item["pattern"]: item["target"] for item in out["detections"]}
    assert targets["exec-curl"] == "https://one.example.com/a"
    assert targets["exec-wget"] == "https://two.example.com/b"


@pytest.mark.parametrize("separator", [";", "&&", "||", "|"])
def test_cross_command_targets_do_not_leak_into_prior_invocation(tmp_path, separator):
    command = "curl example.com/a " + separator + " wget https://two.example/b"
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0
    out = _json_stdout(proc)
    targets = {item["pattern"]: item["target"] for item in out["detections"]}
    assert targets["exec-curl"] == "example.com/a"
    assert targets["exec-wget"] == "https://two.example/b"


def test_gh_api_endpoint_query_and_fragment_are_not_echoed(tmp_path):
    command = "gh api repos/owner/repo?access_token=secret-token#fragment"
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0
    out = _json_stdout(proc)
    assert out["detections"][0]["pattern"] == "exec-gh-api"
    assert out["detections"][0]["target"] == "gh-api:repos/owner/repo"
    assert "secret-token" not in proc.stdout
    assert "fragment" not in proc.stdout


def test_exec_target_extraction_never_echoes_header_secrets(tmp_path):
    command = ("curl --header 'Authorization: Bearer secret-token' "
               "-o out.json example.com/data")
    proc = _run_gate(_project(tmp_path), payload=_post(
        "exec", {"command": command}))
    assert proc.returncode == 0
    out = _json_stdout(proc)
    assert out["detections"][0]["target"] == "example.com/data"
    assert "secret-token" not in proc.stdout
    assert "out.json" not in out["detections"][0]["target"]


def test_non_post_tool_use_and_invalid_payloads_are_silent(tmp_path):
    project = _project(tmp_path)
    payload = _post("webfetch", {"url": "https://example.com/"})
    payload["hook_event_name"] = "PreToolUse"
    assert _run_gate(project, payload=payload).stdout == ""
    invalid = subprocess.run(
        [sys.executable, str(SCRIPT)], input="{not-json",
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(project), timeout=20)
    assert invalid.returncode == 0 and invalid.stdout == ""


def test_same_target_and_pattern_notice_is_rate_limited(tmp_path):
    project = _project(tmp_path)
    payload = _post("exec", {
        "command": "gh pr view 123 --repo owner/repo --json title,body"})
    first = _run_gate(project, payload=payload)
    second = _run_gate(project, payload=payload)
    reordered = _post("exec", {
        "command": "gh pr view --repo owner/repo 123 --json title,body"})
    third = _run_gate(project, payload=reordered)
    assert first.returncode == 0 and second.returncode == 0
    assert first.stdout.strip()
    assert second.stdout == ""
    assert third.stdout == "", "flag order must not change the target key"

    other_target = _post("exec", {
        "command": "gh pr view 124 --repo owner/repo --json title,body"})
    fourth = _run_gate(project, payload=other_target)
    assert fourth.stdout.strip(), "different target must not be suppressed"


def test_same_target_with_different_pattern_is_not_rate_limited(tmp_path):
    project = _project(tmp_path)
    url = "https://example.com/data.json"
    curl = _run_gate(project, payload=_post(
        "exec", {"command": "curl -sL " + url}))
    wget = _run_gate(project, payload=_post(
        "exec", {"command": "wget -qO- " + url}))
    assert curl.stdout.strip() and wget.stdout.strip()
    assert _json_stdout(curl)["detections"][0]["pattern"] == "exec-curl"
    assert _json_stdout(wget)["detections"][0]["pattern"] == "exec-wget"


def test_hook_state_file_override_stays_in_tmp_path(tmp_path):
    project = _project(tmp_path)
    state = tmp_path / "state" / "gate.json"
    payload = _post("webfetch", {"url": "https://example.com/one"})
    args = ["--state-file", str(state)]
    assert _run_gate(project, args, payload).stdout.strip()
    assert _run_gate(project, args, payload).stdout == ""
    assert state.is_file()


def _load_gate_module():
    spec = importlib.util.spec_from_file_location("untrusted_content_gate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_exec_regex_keeps_a_literal_prefilter_hint():
    module = _load_gate_module()
    for _pattern, regex, _matcher in module._exec_patterns():
        assert any(hint in regex.pattern.lower() for hint in module._EXEC_HINTS)


def test_hook_fast_path_never_constructs_argparse(monkeypatch):
    module = _load_gate_module()

    def forbidden_parser(*args, **kwargs):
        raise AssertionError("hook fast path constructed argparse")

    monkeypatch.setattr(module.argparse, "ArgumentParser", forbidden_parser)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert module.main([]) == 0
