"""Focused mining contracts for extensions/devin-memory/distill.py."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from test_distill import _make_db, _run  # noqa: E402


def test_mine_classifies_tool_failure_evidence(tmp_path):
    hook = '''Tool rejected: {"decision": "block", "reason": "redirect/verb target basename contains x - on Windows this is an NTFS alternate data stream"}

Exit code: 1'''
    validation = '''Tool 'get_output' validation failed: Failed to parse input

Exit code: 1'''
    trace = '''Output from command in shell abc123:
Traceback (most recent call last):

Exit code: 1'''
    tests = '''Output from command in shell def456:
===== FAILURES =====

Exit code: 1'''
    empty = '''Exited with code 1 and no output

Exit code: 1'''
    browser = '''Output from command in shell ghi789:
{"ok": false, "error": "browser_unavailable"}

Exit code: 1'''
    db = _make_db(tmp_path, [
        (1100, "tool", hook),
        (1110, "tool", validation),
        (1120, "tool", trace),
        (1130, "tool", tests),
        (1140, "tool", empty),
        (1150, "tool", browser),
        (1160, "tool", browser.replace("ghi789", "xyz000")),
    ])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    classes = {c["failure_class"] for c in result["candidates"]}
    assert {"hook_ntfs_ads", "tool_validation_error", "python_traceback",
            "test_failure", "empty_exit", "browser_unavailable"} <= classes
    browser_group = next(c for c in result["candidates"] if c["failure_class"] == "browser_unavailable")
    assert browser_group["occurrence_count"] == 2
    assert result["stats"]["tool_failure_class_counts"]["browser_unavailable"] == 2
    assert result["stats"]["tool_failure_class_counts"]["hook_ntfs_ads"] == 1

def test_mine_classifies_full_output_before_quote_truncation(tmp_path):
    filler = "diagnostic filler " * 20
    newline = chr(10)
    text = ("Output from command in shell abc123:" + newline + filler + newline +
            "===== FAILURES =====" + newline + "1 failed" + newline + newline +
            "Exit code: 1")
    db = _make_db(tmp_path, [(1100, "tool", text)])
    proc = _run(["mine", "--db", db, "--session", "s1", "--quote-chars", "80"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    assert "FAILURES" not in candidate["evidence_quote"]
    assert candidate["failure_class"] == "test_failure"

def test_mine_prioritizes_repeated_tool_failures_at_equal_rank(tmp_path):
    newline = chr(10)
    singleton = "unique early shell path failure" + newline + newline + "Exit code: 1"

    def repeated(shell_id):
        return ("Output from command in shell " + shell_id + ":" + newline +
                "repeated marker failure" + newline + newline + "Exit code: 1")

    db = _make_db(tmp_path, [
        (1100, "tool", singleton),
        (1110, "tool", repeated("aaa111")),
        (1120, "tool", repeated("bbb222")),
        (1130, "tool", repeated("ccc333")),
    ])
    proc = _run(["mine", "--db", db, "--session", "s1", "--max-candidates", "1"])
    assert proc.returncode == 0, proc.stderr
    candidates = json.loads(proc.stdout)["result"]["candidates"]
    assert len(candidates) == 1
    assert candidates[0]["occurrence_count"] == 3
    assert "repeated marker failure" in candidates[0]["evidence_quote"]

def test_mine_subclasses_deterministic_shell_failures(tmp_path):
    newline = chr(10)

    def shell(body, code=1, shell_id="abc123"):
        return ("Output from command in shell " + shell_id + ":" + newline +
                body + newline + newline + "Exit code: " + str(code))

    empty = "Output from command in shell empty1:" + newline + newline + newline + "Exit code: 1"
    ignored = shell("The following paths are ignored by one of your .gitignore files:" + newline + ".devin")
    syntax = shell("/usr/bin/bash: -c: line 1: unexpected EOF while looking for matching ``'", 2)
    missing = shell("/usr/bin/bash: line 1: jq: command not found", 127)
    py_syntax = shell('  File "<stdin>", line 7' + newline + '    print(broken' + newline + '          ^' + newline + 'SyntaxError: unterminated string literal')
    db = _make_db(tmp_path, [
        (1100, "tool", empty),
        (1110, "tool", ignored),
        (1120, "tool", syntax),
        (1130, "tool", missing),
        (1140, "tool", py_syntax),
    ])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    classes = {c["failure_class"] for c in json.loads(proc.stdout)["result"]["candidates"]}
    assert {"empty_exit", "git_ignored_path", "shell_syntax_error",
            "command_not_found", "python_syntax_error"} <= classes

def test_mine_classifies_redacted_pytest_output_as_test_failure(tmp_path):
    newline = chr(10)
    text = ("Output from command in shell abc123:" + newline +
            "============================= test session starts =============================" + newline +
            "[redacted] FAILURES [redacted]" + newline +
            "1 failed" + newline + newline + "Exit code: 1")
    db = _make_db(tmp_path, [(1100, "tool", text)])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    assert candidate["failure_class"] == "test_failure"

def test_mine_fingerprint_uses_full_output_not_truncated_quote(tmp_path):
    newline = chr(10)
    filler = "shared prefix " * 20

    def output(shell_id, suffix):
        return ("Output from command in shell " + shell_id + ":" + newline +
                filler + suffix + newline + newline + "Exit code: 1")

    db = _make_db(tmp_path, [
        (1100, "tool", output("aaa111", "suffix alpha")),
        (1110, "tool", output("bbb222", "suffix beta")),
    ])
    proc = _run(["mine", "--db", db, "--session", "s1", "--quote-chars", "120"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["stats"]["total_candidates"] == 2
    assert result["stats"]["grouped_candidates"] == 2
    assert len(result["candidates"]) == 2
    assert all(c["occurrence_count"] == 1 for c in result["candidates"])
