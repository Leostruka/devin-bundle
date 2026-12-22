"""Behavioral tests for scripts/silent-error-review.py.

Covers strong-error detection, source-display precision (grep/sed/cat
output is data, not runtime failure), markdown/ledger history masking,
meta-finding recursion guards, and overflow_path scanning. Migrated out
of test_edge_y_gate_fixes.py when that file crossed the 800-line guard.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")


def run_hook(script, payload, env_extra=None, timeout=20):
    env = os.environ.copy()
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script)],
        input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def test_silent_error_failed_plus_warning_flagged(tmp_path):
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "pytest"},
        "tool_response": {"success": True,
                          "output": "==== 1 failed, 1 warning in 2.0s ====",
                          "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout
    # finding recorded in the metrics sink (issues 67/68)
    metrics = tmp_path / ".devin" / "ledgers" / "metrics.jsonl"
    assert metrics.exists()
    rec = json.loads(metrics.read_text(encoding="utf-8").splitlines()[-1])
    assert rec["event"] == "silent-error-review"


def test_silent_error_clean_output_silent(tmp_path):
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "ls"},
        "tool_response": {"success": True, "output": "ok", "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_source_literals_not_flagged(tmp_path):
    # Displayed Python source/test code contains error vocabulary as data;
    # it must not be mistaken for runtime command failure output.
    output = '''import re
# exit code 1 is documented here
ERROR = re.compile(r"exit code 1")
def test_x():
    "output": "==== 1 failed, 1 warning in 2.0s ===="
    "ValueError: boom\\n", encoding="utf-8")
+# diff lines are source-shaped data too
+ERROR = re.compile(r"exit code 1")
+    "output": "==== 1 failed, 1 warning in 2.0s ===="
+        }, exit_code=2),
+++        }, exit_code=3),
+        traceback.print_exc(file=sys.stderr)
+        rc = 2 if blocked is not None or final_code == 2 else 0
+        a real error (e.g. "Warning: EACCES permission denied", "npm warn: npm ERR!").
'''
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "sed -n '1,80p' x.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_markdown_history_not_flagged(tmp_path):
    # Ledger/Markdown excerpts quote historical failures as evidence; the
    # quoted examples are not failures in the command just executed.
    output = ("- Evidence: experimental full suite `1 failed, 4189 passed`; restored.\n"
              "| C41 | silent-error | cmd \"not recognized\", \"Access is denied\" | MELHOROU |\n"
              ".devin/ledgers/RESUME-STATE.md:211:CI: original 2 failures FIXED by abc123 (confirmed gone).\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "tail ledger.md"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_tdd_red_proof_history_not_flagged(tmp_path):
    output = ("metric: initial red proof 7 failed and 44 passed; precision "
              "hardening red proof 3 failed; final focused suite 53 passed "
              "in 6.32s\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "tail ledger.md"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_traceback_labels_and_references_not_flagged(tmp_path):
    output = ("metric: benign-dense 1301.82ms and traceback-tail 852.18ms; "
              "0 failed, 69 passed\n"
              "scripts/silent-error-review.py:92:    literal hint. "
              "Plain-error indicators require a colon, a raise/traceback\n"
              "+        traceback.print_exc(file=sys.stderr)\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg traceback scripts tests"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_traceback_prose_not_flagged(tmp_path):
    output = ("metric: malformed input moved from traceback to explicit "
              "JSON error; 0 failed, 9 passed\n"
              "change: tightened traceback token boundaries for displayed "
              "source precision\n"
              "metric: traceback labels failed red before precision routing; "
              "final suite passed\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "tail ledger.md"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_grep_path_prefixed_python_source_not_flagged(tmp_path):
    output = ("scripts/x.py:8:import traceback\n"
              "scripts/x.py:20:def render():\n"
              "scripts/x.py:42:    traceback.print_exc(file=sys.stderr)\n"
              "scripts/x.py:92:    literal hint. Plain-error indicators "
              "require a colon, a raise/traceback\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg traceback scripts"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_single_grep_annotated_error_variable_not_flagged(tmp_path):
    output = "scripts/x.py:42:    error: str = \"x\"\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg 'error:' scripts/x.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_annotated_shape_from_build_still_flagged(tmp_path):
    output = "scripts/x.py:42: error: str = \"x\" is not assignable\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python build.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_path_prefixed_compiler_error_still_flagged(tmp_path):
    output = ("scripts/x.py:8:import traceback\n"
              "scripts/x.py:20:def render():\n"
              "scripts/x.py:42: error: type mismatch in render\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python build.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_grep_source_literals_not_flagged(tmp_path):
    # ripgrep output prefixes displayed source with path:line:. Quoted error
    # vocabulary in that source remains evidence/data, not runtime output.
    output = ("tests/test_x.py:48:  code, out = run_silent_check(\"Process exited with code 255\")\n"
              "tests/test_x.py:54:  code, out = run_silent_check(\"PermissionError: [Errno 13] EACCES\")\n"
              "tests/test_x.py:78:  code, out = run_silent_check(\"npm ERR! code ELIFECYCLE\")\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg silent tests"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_grep_path_prefixed_data_lines_not_flagged(tmp_path):
    output = ("tests/test_distill_mine.py:14:Exit code: 1\n"
              ".devin/docs/DEVIN-CLI-COMPATIBILITY.md:58:- Probe artifact root: "
              "surface summary records rc=1\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg \"Exit code|rc=1\" tests .devin"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_git_diff_patch_data_not_flagged(tmp_path):
    output = ("diff --git a/x.md b/x.md\n"
              "index 1111111..2222222 100644\n"
              "--- a/x.md\n"
              "+++ b/x.md\n"
              "@@ -1,1 +1,1 @@\n"
              "+- Probe artifact root: surface summary records rc=1\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "git diff -- x.md"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_git_fatal_still_flagged(tmp_path):
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "git diff -- x.md"},
        "tool_response": {"success": True,
                          "output": "fatal: bad revision 'HEAD'\n",
                          "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_git_diff_composite_compiler_still_flagged(tmp_path):
    output = "scripts/x.py:42: error: type mismatch in render\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "git diff -- x.md ; python build.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_pure_inspection_prose_data_not_flagged(tmp_path):
    output = "  exit code 2 propagates to the CLI.\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "sed -n \"80,90p\" docs/HOOKS-PIPELINE.md"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_cat_log_content_is_displayed_data_not_flagged(tmp_path):
    output = "worker reported rc=1\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "cat error.log"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_cat_fatal_log_content_is_displayed_data_not_flagged(tmp_path):
    output = "fatal: worker daemon exited\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "cat error.log"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_wc_sed_tail_data_not_flagged(tmp_path):
    output = "fatal: worker daemon exited\nworker reported rc=1\n"
    command = "wc -l ledger.md; sed -n \"1,20p\" ledger.md | tail -5"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": command},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_wc_operational_error_still_flagged(tmp_path):
    output = "wc: missing-file: No such file or directory\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "wc missing-file"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_wc_composite_compiler_still_flagged(tmp_path):
    output = "scripts/x.py:42: error: type mismatch in render\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "wc -l scripts/x.py ; python build.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_inspection_operational_error_still_flagged(tmp_path):
    output = "rg: missing-dir: No such file or directory (os error 2)\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg pattern missing-dir"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_inline_markdown_reference_does_not_hide_runtime_rc(tmp_path):
    output = "worker reported rc=1; see .devin/docs/x.md:12: for details\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python worker.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_composite_search_command_does_not_hide_compiler_error(tmp_path):
    output = "scripts/x.py:42: error: type mismatch in render\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg traceback scripts/x.py ; python build.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_prior_review_findings_not_recursive(tmp_path):
    """Quoted silent-error findings are telemetry/meta evidence, not a new
    runtime failure; otherwise every investigation of hook noise re-triggers
    the hook and amplifies the noise being measured."""
    output = '''10:16:28 exec reported success but the output contains error indicators: re.compile(r"exit code 1")
Silent-error review flagged this tool result:
- exec reported success but the output contains error indicators: ==== 1 failed ====
'''
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python analyze_metrics.py"},
        "tool_response": {"success": True, "output": output, "error": None},
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_def_default_rc_in_displayed_source_not_flagged(tmp_path):
    # Reproduced live 2026-12-17: `sed -n` on store.py flagged
    # `def _fail(message, rc=2, **extra):` because the default argument
    # rc=2 shape-matches the non-zero exit-code indicator. A def line is
    # unambiguous source, never runtime error output.
    output = (
        "import json\n"
        "\n"
        "def _fail(message, rc=2, **extra):\n"
        "    result = {\"error\": message}\n"
        "\n"
        "\n"
        "class X:\n"
        "    pass\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "sed -n '1,80p' extensions/output-evidence/store.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_async_def_default_exit_code_not_flagged(tmp_path):
    output = (
        "import asyncio\n"
        "\n"
        "async def fetch(rc=2, retries=3):\n"
        "    return rc\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "cat server.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_runtime_rc_line_still_flagged(tmp_path):
    # Positive control: a genuine runtime line carrying a non-zero rc is
    # not source-shaped and must still fire.
    output = "worker finished\nprocess rc=2 after crash\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "./run-worker"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_traceback_with_def_frame_still_flagged(tmp_path):
    # Positive control: filtering the def source line inside a traceback
    # frame must never hide the canonical traceback/exception signal.
    output = (
        "Traceback (most recent call last):\n"
        "  File \"x.py\", line 3, in <module>\n"
        "    def f(x=1/0):\n"
        "ZeroDivisionError: division by zero\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python x.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_bare_exit_annotation_not_flagged(tmp_path):
    # The runtime appends `Exit code: N` to every nonzero exit; it is always
    # visible in the tool envelope, so it is never silent evidence. Reproduced
    # live 2026-12-17: `python -c exit(3)` produced empty output yet the hook
    # flagged the runtime's own annotation line.
    output = "some normal output\n\nExit code: 3\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python -c x"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_annotation_only_output_not_flagged(tmp_path):
    output = "\n\nExit code: 1\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "rg no-match-pattern"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_program_exit_line_mid_output_still_flagged(tmp_path):
    # Positive control: a program's own exit-code line inside the output is
    # wrapper-silent-failure evidence; only the trailing runtime annotation
    # is stripped.
    output = "worker died\nExit code: 2\ncleanup complete\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "./wrapper.sh"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_error_before_annotation_still_flagged(tmp_path):
    # Positive control: stripping the annotation never hides independent
    # error evidence that precedes it.
    output = (
        "Traceback (most recent call last):\n"
        "ValueError: boom\n"
        "\n"
        "Exit code: 1\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python x.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_pytest_count_with_nonzero_exit_annotation_not_flagged(tmp_path):
    output = (
        "==================== 1 failed, 11 passed in 0.63s ====================\n"
        "\n"
        "Exit code: 1\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python -m pytest tests/x.py -q"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_pytest_count_with_zero_exit_annotation_still_flagged(tmp_path):
    output = (
        "==================== 1 failed, 11 passed in 0.63s ====================\n"
        "\n"
        "Exit code: 0\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python -m pytest tests/x.py -q"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_pytest_assertion_rc_with_nonzero_exit_not_flagged(tmp_path):
    output = (
        "E   assert '{\"hookSpecificOutput\": \"worker rc=1\"}' == ''\n"
        "FAILED tests/test_x.py::test_probe\n"
        "==================== 1 failed, 11 passed in 0.63s ====================\n"
        "\n"
        "Exit code: 1\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python -m pytest tests/x.py -q"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_silent_error_pytest_assertion_rc_with_zero_exit_still_flagged(tmp_path):
    output = (
        "E   assert '{\"hookSpecificOutput\": \"worker rc=1\"}' == ''\n"
        "FAILED tests/test_x.py::test_probe\n"
        "==================== 1 failed, 11 passed in 0.63s ====================\n"
        "\n"
        "Exit code: 0\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python -m pytest tests/x.py -q"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_pytest_composite_compiler_with_nonzero_exit_still_flagged(tmp_path):
    output = (
        "E   assert '{\"hookSpecificOutput\": \"worker rc=1\"}' == ''\n"
        "==================== 1 failed, 11 passed in 0.63s ====================\n"
        "scripts/x.py:42: error: type mismatch in render\n"
        "\n"
        "Exit code: 1\n")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python -m pytest tests/x.py -q ; python build.py"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_mimicked_annotation_line_still_flagged(tmp_path):
    # Only ONE trailing annotation is stripped. A program echoing the same
    # shape leaves its own line as evidence once the runtime appends its own.
    output = "Exit code: 2\n\nExit code: 2\n"
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "./mimic"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_runtime_failure_still_flagged(tmp_path):
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "pytest"},
        "tool_response": {"success": True,
                          "output": "==== 1 failed, 1 warning in 2.0s ====",
                          "error": None},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout


def test_silent_error_overflow_path_scanned(tmp_path):
    # Truncated results carry overflow_path to the complete output (12.17+);
    # the hook must scan that file so errors at the cut-off tail are caught.
    overflow = tmp_path / "full.txt"
    overflow.write_text(
        "X" * 30000 + "\nTraceback (most recent call last):\n"
        "ValueError: boom\n", encoding="utf-8")
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "big"},
        "tool_response": {"success": True,
                          "output": "X" * 20440,
                          "error": None,
                          "overflow_path": str(overflow)},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout
    assert "ValueError" in r.stdout


def test_silent_error_missing_overflow_fails_soft(tmp_path):
    r = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "ls"},
        "tool_response": {"success": True, "output": "ok", "error": None,
                          "overflow_path": str(tmp_path / "absent.txt")},
        "session_id": "s",
    }, env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def _red_phase_payload(output):
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "pytest -q"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "s",
    }


def test_repeat_identical_failure_is_throttled(tmp_path):
    # Measured noise 2026-12-17: 20 injections in one ~6h session, mostly
    # intentional TDD red-phase iterations carrying zero new information.
    env = {"DEVIN_PROJECT_DIR": str(tmp_path)}
    payload = _red_phase_payload("==== 3 failed, 40 passed in 2.10s ====")
    first = run_hook("silent-error-review.py", payload, env_extra=env)
    assert "additionalContext" in first.stdout
    second = run_hook("silent-error-review.py", payload, env_extra=env)
    assert second.returncode == 0
    assert second.stdout.strip() == ""


def test_throttle_ignores_digit_drift_in_iteration(tmp_path):
    # Red-green iterations renumber counts and timings; the fingerprint must
    # stabilize across digit drift or throttling would never engage.
    env = {"DEVIN_PROJECT_DIR": str(tmp_path)}
    first = run_hook("silent-error-review.py", _red_phase_payload(
        "==== 3 failed, 40 passed in 2.10s ===="), env_extra=env)
    assert "additionalContext" in first.stdout
    second = run_hook("silent-error-review.py", _red_phase_payload(
        "==== 1 failed, 44 passed in 4.71s ===="), env_extra=env)
    assert second.stdout.strip() == ""


def test_distinct_failure_content_still_fires(tmp_path):
    env = {"DEVIN_PROJECT_DIR": str(tmp_path)}
    first = run_hook("silent-error-review.py", _red_phase_payload(
        "==== 3 failed, 40 passed in 2.10s ===="), env_extra=env)
    assert "additionalContext" in first.stdout
    other = run_hook("silent-error-review.py", {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "python app.py"},
        "tool_response": {"success": True,
                          "output": "Traceback (most recent call last):\n"
                                    "ValueError: production exploded",
                          "error": None},
        "session_id": "s",
    }, env_extra=env)
    assert "additionalContext" in other.stdout


def test_throttle_expires_after_cooldown(tmp_path):
    env = {"DEVIN_PROJECT_DIR": str(tmp_path)}
    payload = _red_phase_payload("==== 3 failed, 40 passed in 2.10s ====")
    first = run_hook("silent-error-review.py", payload, env_extra=env)
    assert "additionalContext" in first.stdout
    state_path = tmp_path / ".devin" / "memory" / ".silent-error-review.json"
    assert state_path.exists()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["fires"] = {key: 0.0 for key in state["fires"]}
    state_path.write_text(json.dumps(state), encoding="utf-8")
    third = run_hook("silent-error-review.py", payload, env_extra=env)
    assert "additionalContext" in third.stdout


def test_corrupt_throttle_state_fails_open(tmp_path):
    memory = tmp_path / ".devin" / "memory"
    memory.mkdir(parents=True)
    (memory / ".silent-error-review.json").write_text(
        "{not json", encoding="utf-8")
    r = run_hook("silent-error-review.py", _red_phase_payload(
        "==== 3 failed, 40 passed in 2.10s ===="),
        env_extra={"DEVIN_PROJECT_DIR": str(tmp_path)})
    assert r.returncode == 0
    assert "additionalContext" in r.stdout
