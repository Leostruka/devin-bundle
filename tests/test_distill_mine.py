"""Focused mining contracts for extensions/devin-memory/distill.py."""
import json
import os
import sqlite3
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


def _make_linked_exec_db(tmp_path, command, output, exit_code=1,
                         tool_name="exec", arguments=None):
    """Build a fixture linking one assistant tool call to its tool result."""
    db = tmp_path / "sessions.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE sessions (id TEXT, working_directory TEXT, "
                "backend_type TEXT, model TEXT, agent_mode TEXT, created_at INTEGER, "
                "last_activity_at INTEGER, title TEXT, main_chain_id TEXT, "
                "shell_last_seen_index INTEGER)")
    con.execute("CREATE TABLE message_nodes (row_id INTEGER PRIMARY KEY, session_id TEXT, "
                "node_id INTEGER, parent_node_id INTEGER, chat_message TEXT, "
                "created_at INTEGER, metadata TEXT)")
    con.execute("INSERT INTO sessions VALUES ('s1','/x','b','m','a',1000,2000,'t','c',0)")
    if arguments is None:
        arguments = {"command": command}
    tool_call_id = tool_name + ":0#linked"
    assistant = {"role": "assistant", "content": "",
                 "tool_calls": [{"id": tool_call_id, "name": tool_name,
                                 "arguments": arguments,
                                 "index": 0, "kind": "function"}]}
    metadata = {"extensions": {
        "chisel/terminal_output": {
            "text": "", "cwd": "/x",
            "exit": {"terminal_id": "abc123", "exit_code": exit_code}}}}
    tool = {"role": "tool", "content": output,
            "tool_call_id": tool_call_id, "metadata": metadata}
    rows = [(1, 0, None, assistant, 1100), (2, 1, 0, tool, 1110)]
    for row_id, node_id, parent, msg, ts in rows:
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (row_id, "s1", node_id, parent, json.dumps(msg), ts))
    con.commit()
    con.close()
    return str(db)


def _empty_shell_output(exit_code=1):
    return ("Output from command in shell abc123:" + chr(10) + chr(10) +
            chr(10) + "Exit code: " + str(exit_code))


def test_mine_search_no_match_is_not_tool_failure(tmp_path):
    db = _make_linked_exec_db(
        tmp_path, 'rg "needle" tests | head -20', _empty_shell_output(1))
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["candidates"] == []
    assert result["stats"]["total_candidates"] == 0
    assert result["stats"]["tool_error_messages"] == 0

    sessions = _run(["sessions", "--db", db])
    assert sessions.returncode == 0, sessions.stderr
    entry = json.loads(sessions.stdout)["result"]["sessions"][0]
    assert entry["tool_error_messages"] == 0


def test_mine_search_exit2_remains_tool_failure(tmp_path):
    db = _make_linked_exec_db(
        tmp_path, 'grep "needle" tests', _empty_shell_output(2), exit_code=2)
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["stats"]["tool_error_messages"] == 1
    assert result["candidates"][0]["failure_class"] == "empty_exit"


def test_mine_links_tool_failure_to_redacted_command(tmp_path):
    command = "curl -H 'Authorization: Bearer supersecret' https://example.invalid"
    db = _make_linked_exec_db(tmp_path, command, _empty_shell_output(1))
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    candidate = result["candidates"][0]
    assert candidate["tool_name"] == "exec"
    assert "curl" in candidate["tool_input_summary"]
    assert "supersecret" not in candidate["tool_input_summary"]
    assert result["stats"]["tool_error_linked_messages"] == 1


def test_mine_tool_input_summary_prioritizes_target_path(tmp_path):
    output = 'Tool rejected: {"decision": "block", "reason": "blocked"}\n\nExit code: 1'
    arguments = {
        "file_path": "D:/work/project/.devin/docs/target.md",
        "content": "large payload " * 40,
    }
    db = _make_linked_exec_db(
        tmp_path, "", output, tool_name="write", arguments=arguments)
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    summary = candidate["tool_input_summary"]
    assert summary.startswith('{"file_path"')
    assert "target.md" in summary


def test_mine_linked_command_participates_in_failure_fingerprint(tmp_path):
    output = _empty_shell_output(1)
    db = _make_linked_exec_db(tmp_path, "python alpha.py", output)
    con = sqlite3.connect(db)
    tool_call_id = "exec:1#linked"
    assistant = {"role": "assistant", "content": "",
                 "tool_calls": [{"id": tool_call_id, "name": "exec",
                                 "arguments": {"command": "python beta.py"},
                                 "index": 0, "kind": "function"}]}
    metadata = {"extensions": {
        "chisel/terminal_output": {
            "text": "", "cwd": "/x",
            "exit": {"terminal_id": "abc123", "exit_code": 1}}}}
    tool = {"role": "tool", "content": output,
            "tool_call_id": tool_call_id, "metadata": metadata}
    rows = [(3, 2, 1, assistant, 1120), (4, 3, 2, tool, 1130)]
    for row_id, node_id, parent, msg, ts in rows:
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (row_id, "s1", node_id, parent, json.dumps(msg), ts))
    con.commit()
    con.close()

    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["stats"]["total_candidates"] == 2
    assert result["stats"]["grouped_candidates"] == 2
    assert len(result["candidates"]) == 2
    assert len({c["failure_fingerprint"] for c in result["candidates"]}) == 2


def test_mine_review_status_and_activation_criteria_are_explicit(tmp_path):
    db = _make_db(tmp_path, [(1100, "user", "that is wrong, measure first")])
    out = tmp_path / "candidates.jsonl"
    proc = _run(["mine", "--db", db, "--session", "s1", "--out", str(out),
                 "--stdout-summary"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    compact = result["candidates"][0]
    assert compact["review_status"] == "pending-human-review"
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert row["review_status"] == "pending-human-review"
    criteria = result["activation_criteria"]
    assert criteria["automatic"] is False
    assert criteria["memory_activation"] == "manual-only"
    assert criteria["required_steps"] == [
        "human-review-evidence",
        "manual-extract-or-proposal",
        "dry-run-validation",
        "explicit-human-approval",
    ]


def _append_linked_exec_result(db, node_id, command, output, exit_code,
                               timestamp):
    con = sqlite3.connect(db)
    tool_call_id = "exec:{}#linked".format(node_id)
    assistant = {"role": "assistant", "content": "",
                 "tool_calls": [{"id": tool_call_id, "name": "exec",
                                 "arguments": {"command": command},
                                 "index": 0, "kind": "function"}]}
    metadata = {"extensions": {
        "chisel/terminal_output": {
            "text": "", "cwd": "/x",
            "exit": {"terminal_id": "abc123", "exit_code": exit_code}}}}
    tool = {"role": "tool", "content": output,
            "tool_call_id": tool_call_id, "metadata": metadata}
    row_id = node_id * 2 + 10
    rows = [(row_id, node_id * 2, None, assistant, timestamp),
            (row_id + 1, node_id * 2 + 1, node_id * 2, tool, timestamp + 1)]
    for rid, nid, parent, msg, ts in rows:
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (rid, "s1", nid, parent, json.dumps(msg), ts))
    con.commit()
    con.close()


def _shell_output(body, code):
    return ("Output from command in shell abc123:" + chr(10) + body +
            chr(10) + chr(10) + "Exit code: " + str(code))


def test_mine_marks_exact_command_failure_resolved_by_later_success(tmp_path):
    command = "python -m pytest tests/test_example.py -q"
    failing = _shell_output("===== FAILURES =====\n1 failed", 1)
    passing = _shell_output("1 passed", 0)
    db = _make_linked_exec_db(tmp_path, command, failing)
    _append_linked_exec_result(db, 4, command, passing, 0, 1200)

    proc = _run(["mine", "--db", db, "--session", "s1", "--stdout-summary"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    candidate = result["candidates"][0]
    assert candidate["resolution_state"] == "resolved_later"
    assert result["stats"]["tool_failure_resolution_counts"]["resolved_later"] == 1


def test_mine_unresolved_failures_sort_before_resolved_noise(tmp_path):
    resolved_command = "python -m pytest tests/test_example.py -q"
    unresolved_command = "python scripts/failing.py"
    resolved_fail = _shell_output("===== FAILURES =====\n1 failed", 1)
    resolved_pass = _shell_output("1 passed", 0)
    unresolved_fail = _shell_output("persistent failure", 1)
    db = _make_linked_exec_db(tmp_path, resolved_command, resolved_fail)
    _append_linked_exec_result(db, 4, resolved_command, resolved_pass, 0, 1200)
    _append_linked_exec_result(db, 6, unresolved_command, unresolved_fail, 1, 1300)

    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidates = json.loads(proc.stdout)["result"]["candidates"]
    assert candidates[0]["resolution_state"] == "unresolved"
    assert candidates[0]["tool_input_summary"] == unresolved_command
    assert candidates[1]["resolution_state"] == "resolved_later"


def test_mine_different_command_success_does_not_resolve_failure(tmp_path):
    command = "python -m pytest tests/test_example.py -q"
    other_command = "python -m pytest tests/test_other.py -q"
    failing = _shell_output("===== FAILURES =====\n1 failed", 1)
    passing = _shell_output("1 passed", 0)
    db = _make_linked_exec_db(tmp_path, command, failing)
    _append_linked_exec_result(db, 4, other_command, passing, 0, 1200)

    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    assert candidate["resolution_state"] == "unresolved"


def test_mine_success_before_failure_does_not_hide_later_resolution(tmp_path):
    command = "python -m pytest tests/test_example.py -q"
    passing = _shell_output("1 passed", 0)
    failing = _shell_output("===== FAILURES =====\n1 failed", 1)
    db = _make_linked_exec_db(tmp_path, command, passing, exit_code=0)
    _append_linked_exec_result(db, 4, command, failing, 1, 1200)
    _append_linked_exec_result(db, 6, command, passing, 0, 1300)

    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    assert candidate["resolution_state"] == "resolved_later"
