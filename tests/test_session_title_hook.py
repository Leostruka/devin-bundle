"""SessionTitle hook tests (issue #764 follow-up: title-prefix marking).

Ownership model: automation entry points export DEVIN_BUNDLE_SESSION_MARK
when spawning ephemeral CLI sessions. The hook prefixes the generated title
with [devin-{workspace}] only when the mark is present, so interactive user
sessions are never retitled. Hook output contract: sessionTitle via
hookSpecificOutput, silence leaves the generated title unchanged.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SCRIPT = ROOT / "scripts" / "session-title.py"

from audit_checks._ctx import Ctx  # noqa: E402
from audit_checks import m_lifecycle  # noqa: E402


def run_hook(payload, env_mark=None, project_dir="D:/x/devin-bundle"):
    import os
    env = dict(os.environ)
    env.pop("DEVIN_BUNDLE_SESSION_MARK", None)
    if env_mark is not None:
        env["DEVIN_BUNDLE_SESSION_MARK"] = env_mark
    if project_dir is not None:
        env["DEVIN_PROJECT_DIR"] = project_dir
    else:
        env.pop("DEVIN_PROJECT_DIR", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload), capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=ROOT, timeout=10, env=env)


def title_payload(title="Fix empty summary", prompt="fix ticket 59281"):
    return {"hook_event_name": "SessionTitle", "title": title,
            "prompt": prompt, "session_id": "s-1", "prompt_id": "p-1"}


def test_unmarked_session_is_never_retitled():
    result = run_hook(title_payload(), env_mark=None)
    assert result.returncode == 0
    assert result.stdout.strip() == "", "user sessions must keep the generated title"


def test_marked_session_gets_workspace_prefix():
    result = run_hook(title_payload(), env_mark="behavioral-eval")
    assert result.returncode == 0
    out = json.loads(result.stdout)
    new_title = out["hookSpecificOutput"]["sessionTitle"]
    assert new_title.startswith("[devin-devin-bundle] "), new_title
    assert "Fix empty summary" in new_title
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionTitle"


def test_already_prefixed_title_is_idempotent():
    result = run_hook(title_payload(title="[devin-devin-bundle] probe run"),
                    env_mark="probe")
    assert result.returncode == 0
    assert result.stdout.strip() == "", "double-prefixing corrupts titles"


def test_title_is_capped_at_80_chars():
    long_title = "x" * 120
    result = run_hook(title_payload(title=long_title), env_mark="eval")
    out = json.loads(result.stdout)
    assert len(out["hookSpecificOutput"]["sessionTitle"]) <= 80


def test_malformed_input_never_breaks_session():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input="not json", capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=ROOT, timeout=10)
    assert result.returncode == 0
    assert result.stdout.strip() == ""


def test_workspace_falls_back_to_cwd_without_project_dir():
    result = run_hook(title_payload(), env_mark="eval", project_dir=None)
    assert result.returncode == 0
    out = json.loads(result.stdout)
    assert out["hookSpecificOutput"]["sessionTitle"].startswith("[devin-")


def test_session_title_hook_is_registered():
    hooks = json.loads((ROOT / "hooks.v1.json").read_text(encoding="utf-8-sig"))
    assert "SessionTitle" in hooks, "SessionTitle event not wired"
    entries = hooks["SessionTitle"][0]["hooks"]
    assert any("session-title.py" in hook["command"] for hook in entries)


def test_audit_c30_recognizes_session_title_hook_surface():
    ctx = Ctx()
    m_lifecycle.c30(ctx)
    assert not any("unknown events" in warning for warning in ctx.warnings), ctx.warnings
    assert not any("missing Devin CLI events" in error for error in ctx.errors), ctx.errors
