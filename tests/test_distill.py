"""Tests for extensions/devin-memory/distill.py - batch transcript distiller.

Mechanical half of issue 07: read-only extraction of session transcript
windows + ingestion of LLM extraction output into pending memory proposals.
Propose-only always (ADR-02); no automation wiring; dry-run default.
"""
import json
import os
import sqlite3
import subprocess
import sys

import pytest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "extensions", "devin-memory", "distill.py")


def _make_db(tmp_path, messages):
    """Build a minimal sessions.db fixture with the real schema shape."""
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
    for i, (ts, role, content) in enumerate(messages):
        cm = json.dumps({"role": role, "content": content})
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (i + 1, "s1", i, i - 1 if i else None, cm, ts))
    con.commit()
    con.close()
    return str(db)


def _run(args, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, SCRIPT] + args, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=30)


MSGS = [
    (1100, "user", "fix the thing"),
    (1110, "assistant", "working on it"),
    (1110, "assistant", "working on it"),  # duplicate condensation artifact
    (1120, "tool", '{"result": "noise"}'),
    (1130, "system", "hook injection"),
    (1140, "user", "that is wrong, measure timestamps instead"),
    (1150, "assistant", "understood, correcting"),
]


def test_extract_excludes_tool_and_system(tmp_path):
    db = _make_db(tmp_path, MSGS)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    files = list(out.glob("*.md"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "fix the thing" in text
    assert "noise" not in text and "hook injection" not in text


def test_extract_dedupes_consecutive_duplicates(tmp_path):
    db = _make_db(tmp_path, MSGS)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    text = list(out.glob("*.md"))[0].read_text(encoding="utf-8")
    assert text.count("working on it") == 1


def test_extract_refuses_overwrite(tmp_path):
    db = _make_db(tmp_path, MSGS)
    out = tmp_path / "out"
    assert _run(["extract", "--db", db, "--session", "s1", "--out", str(out)]).returncode == 0
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out)])
    assert proc.returncode != 0


def test_extract_never_mutates_db(tmp_path):
    db = _make_db(tmp_path, MSGS)
    before = os.path.getsize(db)
    with open(db, "rb") as f:
        h1 = f.read()
    _run(["extract", "--db", db, "--session", "s1", "--out", str(tmp_path / "o")])
    with open(db, "rb") as f:
        assert f.read() == h1
    assert os.path.getsize(db) == before


def test_sessions_lists(tmp_path):
    db = _make_db(tmp_path, MSGS)
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert any(s["id"] == "s1" for s in payload["result"]["sessions"])


def test_ingest_validates_shape(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"lesson": "x"}]), encoding="utf-8")  # missing fields
    proc = _run(["ingest", "--json", str(bad), "--dry-run"])
    assert proc.returncode != 0


def test_ingest_dry_run_makes_no_proposals(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps([{
        "lesson": "measure timestamps at write time",
        "type": "correction",
        "evidence_quote": "measure timestamps",
        "confidence": "high"}]), encoding="utf-8")
    proc = _run(["ingest", "--json", str(good), "--dry-run"])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["result"]["would_propose"] == 1


def test_extract_chunks_large_windows(tmp_path):
    big = [(1100 + i, "user" if i % 2 == 0 else "assistant",
            "x" * 300 + f" message {i}") for i in range(20)]
    db = _make_db(tmp_path, big)
    out = tmp_path / "out"
    # core chunker invariant tested in isolation: overlap explicitly off,
    # overlap behavior covered by the dedicated overlap tests below
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out),
                 "--max-chars", "2000", "--overlap-chars", "0"])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    files = sorted(out.glob("*.md"))
    assert len(files) > 1
    assert payload["result"]["chunks"] == len(files)
    for f in files:
        assert len(f.read_text(encoding="utf-8")) < 2600  # chunk + headers
    joined = "".join(f.read_text(encoding="utf-8") for f in files)
    for i in range(20):
        assert f"message {i}" in joined  # no message lost across chunks


def test_extract_never_splits_single_oversized_message(tmp_path):
    msgs = [(1100, "user", "a" * 5000), (1110, "user", "small")]
    db = _make_db(tmp_path, msgs)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out),
                 "--max-chars", "1000"])
    assert proc.returncode == 0, proc.stderr
    joined = "".join(f.read_text(encoding="utf-8") for f in sorted(out.glob("*.md")))
    assert "a" * 5000 in joined  # oversized message kept intact in own chunk


def test_context_emits_encoded_lessons(tmp_path):
    log = tmp_path / "refinements.log.jsonl"
    entries = [
        {"id": "C148", "type": "rule", "target": "AGENTS.md",
         "change": "timestamps measured at write time", "outcome": "helped"},
        {"id": "C149", "type": "script", "target": "scripts/x.py",
         "change": "other", "outcome": "helped"},
    ]
    log.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
    proc = _run(["context", "--refinements", str(log)])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    items = payload["result"]["encoded"]
    assert len(items) == 2
    assert any("C148" in i and "timestamps measured" in i for i in items)


def test_context_handles_missing_log(tmp_path):
    proc = _run(["context", "--refinements", str(tmp_path / "absent.jsonl")])
    assert proc.returncode != 0  # E_IO envelope


def test_context_skips_malformed_lines(tmp_path):
    log = tmp_path / "refinements.log.jsonl"
    log.write_text('{"id":"C1","type":"rule","change":"good"}\nnot-json\n'
                   '{"id":"C2","type":"hook","change":"also good"}', encoding="utf-8")
    proc = _run(["context", "--refinements", str(log)])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert len(payload["result"]["encoded"]) == 2


def test_extract_accepts_iso_timestamps(tmp_path):
    db = _make_db(tmp_path, MSGS)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out),
                 "--since", "1970-01-01T00:18:45+00:00"])  # epoch 1125
    assert proc.returncode == 0, proc.stderr
    text = list(out.glob("*.md"))[0].read_text(encoding="utf-8")
    assert "fix the thing" not in text  # ts 1100 < 1125 filter boundary
    assert "measure timestamps" in text  # ts 1140 survives


def test_extract_rejects_garbage_timestamp(tmp_path):
    db = _make_db(tmp_path, MSGS)
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--out", str(tmp_path / "o"), "--since", "yesterday-ish"])
    assert proc.returncode != 0


def test_ingest_real_writes_pending_proposals(tmp_path):
    """Non-dry-run path: proposals must land in the store as pending,
    never active (ADR-02). Isolated store via LOCALAPPDATA/XDG override,
    same technique as the envelope probe."""
    good = tmp_path / "good.json"
    good.write_text(json.dumps([{
        "lesson": "test isolation lesson for ingest path",
        "type": "convention",
        "evidence_quote": "test evidence",
        "confidence": "low"}]), encoding="utf-8")
    state = str(tmp_path / "memstate")
    proc = _run(["ingest", "--json", str(good)],
                env_extra={"LOCALAPPDATA": state, "XDG_STATE_HOME": state})
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["result"]["proposed"] == 1
    assert payload["result"]["failed"] == 0

    # verify through the wrapper in the same isolated state: pending, invisible to recall
    wrapper = os.path.join(os.path.dirname(SCRIPT), "wrapper.py")
    env = dict(os.environ, LOCALAPPDATA=state, XDG_STATE_HOME=state)
    status = subprocess.run(
        [sys.executable, wrapper, "--json", "status"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
    sp = json.loads(status.stdout)
    result = sp.get("result", sp)
    assert result.get("pending", 0) >= 1, f"no pending proposals in isolated store: {sp}"


def test_ingest_rerun_reports_duplicates_not_failures(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps([{
        "lesson": "idempotent re-ingest lesson",
        "type": "convention",
        "evidence_quote": "test evidence",
        "confidence": "low"}]), encoding="utf-8")
    state = str(tmp_path / "memstate")
    env = {"LOCALAPPDATA": state, "XDG_STATE_HOME": state}
    first = _run(["ingest", "--json", str(good)], env_extra=env)
    assert json.loads(first.stdout)["result"]["proposed"] == 1
    second = _run(["ingest", "--json", str(good)], env_extra=env)
    payload = json.loads(second.stdout)
    assert payload["result"]["proposed"] == 0
    assert payload["result"]["duplicates"] == 1
    assert payload["result"]["failed"] == 0


def test_envelope_v2(tmp_path):
    db = _make_db(tmp_path, MSGS)
    proc = _run(["sessions", "--db", db])
    payload = json.loads(proc.stdout)
    assert payload.get("api_version") == 2
    assert "answered_by" in payload.get("meta", {})


def test_extract_overlap_tail_carried_into_next_chunk(tmp_path):
    db = _make_db(tmp_path, [(1, "user", "a" * 60000), (2, "user", "b" * 60000),
                             (3, "user", "c" * 60000)])
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "0", "--until", "10", "--out", str(out),
                 "--max-chars", "70000", "--overlap-chars", "1000"])
    assert proc.returncode == 0, proc.stderr
    parts = sorted(out.glob("*.md"))
    assert len(parts) == 3
    c2 = parts[1].read_text(encoding="utf-8")
    assert "overlap context" in c2
    assert "aaaa" in c2[:1600]


def test_extract_default_overlap_zero_behavior_unchanged(tmp_path):
    db = _make_db(tmp_path, [(1, "user", "x" * 60000), (2, "user", "y" * 60000)])
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "0", "--until", "10", "--out", str(out),
                 "--max-chars", "70000", "--overlap-chars", "0"])
    assert proc.returncode == 0, proc.stderr
    parts = sorted(out.glob("*.md"))
    c2 = parts[1].read_text(encoding="utf-8")
    assert "xxx" not in c2


def test_extract_nonexistent_session_names_cause(tmp_path):
    # operator-confusion fix: wrong session id and empty window both produced
    # the same unhelpful E_EMPTY - twice in one day during validation
    db = _make_db(tmp_path, [(1, "user", "hello")])
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "ghost-session",
                 "--since", "0", "--until", "10", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "ghost-session" in payload["error"]["message"]
    assert "not found" in payload["error"]["message"].lower()


def test_extract_empty_window_in_real_session_distinguished(tmp_path):
    db = _make_db(tmp_path, [(1, "user", "hello")])
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "5000", "--until", "9000", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "window" in payload["error"]["message"].lower()
    assert "not found" not in payload["error"]["message"].lower()


def _make_branched_db(tmp_path):
    """Forest fixture: main chain 0-1-2-3-4 plus a side branch at node 2
    (nodes 100,101) - models real sessions.db structure verified 2026-11-30:
    8755 flat nodes vs 455 main chain in the live db."""
    db = tmp_path / "sessions.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE sessions (id TEXT, working_directory TEXT, "
                "backend_type TEXT, model TEXT, agent_mode TEXT, created_at INTEGER, "
                "last_activity_at INTEGER, title TEXT, main_chain_id INTEGER, "
                "shell_last_seen_index INTEGER)")
    con.execute("CREATE TABLE message_nodes (row_id INTEGER PRIMARY KEY, session_id TEXT, "
                "node_id INTEGER, parent_node_id INTEGER, chat_message TEXT, "
                "created_at INTEGER, metadata TEXT)")
    con.execute("INSERT INTO sessions VALUES ('s1','/x','b','m','a',1000,2000,'t',4,0)")
    def cm(role, content):
        return json.dumps({"role": role, "content": content})
    rows = [
        (1, "s1", 0, None, cm("user", "main root"), 1100),
        (2, "s1", 1, 0, cm("assistant", "main one"), 1110),
        (3, "s1", 2, 1, cm("user", "main two"), 1120),
        (4, "s1", 100, 2, cm("user", "BRANCH noise"), 1125),
        (5, "s1", 101, 100, cm("assistant", "BRANCH noise reply"), 1126),
        (6, "s1", 3, 2, cm("assistant", "main three"), 1130),
        (7, "s1", 4, 3, cm("user", "main four"), 1140),
    ]
    for r in rows:
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)", r)
    con.commit()
    con.close()
    return str(db)


def test_extract_follows_main_chain_excludes_branches(tmp_path):
    db = _make_branched_db(tmp_path)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "0", "--until", "99999", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    text = next(out.glob("*.md")).read_text(encoding="utf-8")
    assert "main four" in text
    assert "BRANCH noise" not in text
    assert "main chain noise" not in text


def test_extract_chain_order_is_chronological(tmp_path):
    db = _make_branched_db(tmp_path)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "0", "--until", "99999", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    text = next(out.glob("*.md")).read_text(encoding="utf-8")
    positions = [text.find(f"main {w}") for w in ("root", "one", "two", "three", "four")]
    assert all(p != -1 for p in positions)
    assert positions == sorted(positions), f"chain order wrong: {positions}"


def _make_compacted_db(tmp_path):
    """Forest with a compaction boundary: pre-compaction branch nodes 0-2,
    post-compaction chain 100-102 where 100 carries summarized_from=2 in
    metadata. Plus subagent subtree 200-201 that never joins the lineage.
    Models the live-db structure verified 2026-11-30."""
    db = tmp_path / "sessions.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE sessions (id TEXT, working_directory TEXT, "
                "backend_type TEXT, model TEXT, agent_mode TEXT, created_at INTEGER, "
                "last_activity_at INTEGER, title TEXT, main_chain_id INTEGER, "
                "shell_last_seen_index INTEGER)")
    con.execute("CREATE TABLE message_nodes (row_id INTEGER PRIMARY KEY, session_id TEXT, "
                "node_id INTEGER, parent_node_id INTEGER, chat_message TEXT, "
                "created_at INTEGER, metadata TEXT)")
    con.execute("INSERT INTO sessions VALUES ('s1','/x','b','m','a',1000,2000,'t',102,0)")
    def cm(role, content):
        return json.dumps({"role": role, "content": content})
    def md(sf):
        return json.dumps({"summarized_from": sf}) if sf else None
    rows = [
        (1, "s1", 0, None, cm("user", "pre-compaction root"), 1100, None),
        (2, "s1", 1, 0, cm("assistant", "pre-compaction mid"), 1110, None),
        (3, "s1", 2, 1, cm("user", "pre-compaction tip lesson"), 1120, None),
        (4, "s1", 100, None, cm("system", "compaction summary"), 1130, md(2)),
        (5, "s1", 101, 100, cm("user", "post-compaction work"), 1140, None),
        (6, "s1", 102, 101, cm("assistant", "post reply"), 1150, None),
        (7, "s1", 200, 101, cm("user", "SUBAGENT noise"), 1145, None),
        (8, "s1", 201, 200, cm("assistant", "SUBAGENT noise reply"), 1146, None),
    ]
    for r in rows:
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,?)", r)
    con.commit()
    con.close()
    return str(db)


def test_extract_includes_precompaction_lineage_excludes_subagents(tmp_path):
    db = _make_compacted_db(tmp_path)
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "0", "--until", "99999", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    text = next(out.glob("*.md")).read_text(encoding="utf-8")
    assert "pre-compaction tip lesson" in text, "compaction lineage lost"
    assert "post-compaction work" in text
    assert "SUBAGENT noise" not in text


def test_ingest_rejects_nonstring_lesson_without_traceback(tmp_path):
    # adversarial review 2026-11-30: truthy non-string lesson passed presence
    # validation then crashed on .encode with a raw traceback - extraction
    # JSON is LLM-produced input and needs strict type validation
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"lesson": 123, "type": "correction",
                                "evidence_quote": "q", "confidence": "high"}]),
                   encoding="utf-8")
    proc = _run(["ingest", "--json", str(bad), "--dry-run"])
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "E_FORMAT"


def test_error_envelope_carries_status_error(tmp_path):
    # contract finding: failures omitted the status field entirely; the
    # envelope v2 contract requires the fixed enum on every response
    proc = _run(["ingest", "--json", str(tmp_path / "absent.json"), "--dry-run"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload.get("status") == "error"


def test_sessions_reports_hindsight_signal_counts(tmp_path):
    messages = [
        (1100, "user", "fix the thing"),
        (1110, "assistant", "working on it"),
        (1120, "tool", '{"error": "boom"}'),
        (1130, "user", "that is wrong, measure timestamps instead"),
        (1140, "user", "try again"),
        (1150, "tool", "completed successfully"),
        (1160, "user", "continue working toward the goal"),
    ]
    db = _make_db(tmp_path, messages)
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 1
    assert session["retry_messages"] == 1
    assert session["tool_error_messages"] == 1
    assert session["hindsight_signal_messages"] == 3


def test_sessions_hindsight_counts_are_zero_on_noise_controls(tmp_path):
    messages = [
        (1100, "user", "continue working toward the goal"),
        (1110, "assistant", "ordinary progress"),
        (1120, "tool", "exit code 0\n0 errors\nCI failures fixed\nException: skills whose frontmatter\nreturn {\"ok\": false, \"error\": \"example\"}"),
        (1130, "user", "please implement the next item"),
    ]
    db = _make_db(tmp_path, messages)
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    assert session["tool_error_messages"] == 0
    assert session["hindsight_signal_messages"] == 0


def test_sessions_hindsight_detects_use_x_not_y_correction(tmp_path):
    messages = [
        (1100, "user", "no, we use pnpm in this repo, not npm"),
        (1110, "assistant", "understood"),
    ]
    db = _make_db(tmp_path, messages)
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 1
    assert session["hindsight_signal_messages"] == 1


def test_sessions_hindsight_uses_structured_tool_failure_metadata(tmp_path):
    db = _make_db(tmp_path, [(1100, "tool", "ordinary output"),
                             (1110, "tool", "ordinary output")])
    con = sqlite3.connect(db)
    rows = con.execute("SELECT row_id, chat_message FROM message_nodes ORDER BY row_id").fetchall()
    metadata_rows = [
        {"extensions": {"chisel/terminal_output": {"exit": {"exit_code": 2}},
                        "chisel/tool_result_meta": {"success": True}}},
        {"extensions": {"chisel/tool_result_meta": {"success": False}}},
    ]
    for (row_id, raw), metadata in zip(rows, metadata_rows):
        msg = json.loads(raw)
        msg["metadata"] = metadata
        con.execute("UPDATE message_nodes SET chat_message = ? WHERE row_id = ?",
                    (json.dumps(msg), row_id))
    con.commit()
    con.close()
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["tool_error_messages"] == 2
    assert session["hindsight_signal_messages"] == 2


def test_sessions_hindsight_final_exit_fallback_ignores_embedded_exit_text(tmp_path):
    db = _make_db(tmp_path, [
        (1100, "tool", "Output from command in shell abc:\n\nboom\n\nExit code: 2"),
        (1110, "tool", "file contents mention Exit code: 2\nmore output follows"),
    ])
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["tool_error_messages"] == 1
    assert session["hindsight_signal_messages"] == 1


def test_sessions_hindsight_excludes_side_branch_noise_when_chain_exists(tmp_path):
    db = _make_branched_db(tmp_path)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO message_nodes VALUES (8,'s1',102,100,?,1127,NULL)",
                (json.dumps({"role": "user", "content": "that is wrong, retry"}),))
    con.commit()
    con.close()
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    assert session["hindsight_signal_messages"] == 0


def test_hindsight_skips_meta_transcript_payloads(tmp_path):
    messages = [
        (1100, "user", "Conversation to summarize:\nUSER: that is wrong, use npm instead"),
        (1110, "user", "You are continuing work from a previous conversation thread.\nCorrection: try again"),
    ]
    db = _make_db(tmp_path, messages)
    sessions = _run(["sessions", "--db", db])
    assert sessions.returncode == 0, sessions.stderr
    session = json.loads(sessions.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    mine = _run(["mine", "--db", db, "--session", "s1"])
    assert mine.returncode == 0, mine.stderr
    assert json.loads(mine.stdout)["result"]["candidates"] == []


def test_sessions_hindsight_counts_rather_than_correction(tmp_path):
    db = _make_db(tmp_path, [
        (1100, "user", "use local validation rather than guessing"),
    ])
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 1
    assert session["hindsight_signal_messages"] == 1


def test_hindsight_skips_harness_injected_user_payloads(tmp_path):
    messages = [
        (1100, "user", "<available_skills>\nuse candidates as extraction seeds, "
                       "not as approved lessons\n</available_skills>"),
        (1110, "user", "<rules type=\"always-on\">\nrun it again only after approval\n"
                       "</rules>"),
    ]
    db = _make_db(tmp_path, messages)
    sessions = _run(["sessions", "--db", db])
    assert sessions.returncode == 0, sessions.stderr
    session = json.loads(sessions.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    mine = _run(["mine", "--db", db, "--session", "s1"])
    assert mine.returncode == 0, mine.stderr
    assert json.loads(mine.stdout)["result"]["candidates"] == []


def test_hindsight_skips_structured_instruction_payloads(tmp_path):
    messages = [
        (1100, "user", "# /leo - Bundle-aware router\n\n## Goal\n\nUse local validation instead of guessing."),
        (1110, "user", "# Project Setup\n\n## Principle\n\nMeasure timestamps instead of guessing.\n\n" + "Instruction context. " * 20),
        (1120, "user", "System instructions:\nYou are opencode. Use tools instead of guessing."),
        (1130, "user", "# phi-browser\n\n## Identity\n\nDrives Phi Browser. If blocked, run it again.\n\n" + "Instruction context. " * 20),
    ]
    db = _make_db(tmp_path, messages)
    sessions = _run(["sessions", "--db", db])
    assert sessions.returncode == 0, sessions.stderr
    session = json.loads(sessions.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    mine = _run(["mine", "--db", db, "--session", "s1"])
    assert mine.returncode == 0, mine.stderr
    assert json.loads(mine.stdout)["result"]["candidates"] == []


def test_hindsight_skips_portuguese_continuation_summary_with_leading_space(tmp_path):
    db = _make_db(tmp_path, [
        (1100, "user", " Resumo para continuar em outra sessão\n\nEstado atual: refaça tudo"),
    ])
    sessions = _run(["sessions", "--db", db])
    assert sessions.returncode == 0, sessions.stderr
    session = json.loads(sessions.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    mine = _run(["mine", "--db", db, "--session", "s1"])
    assert mine.returncode == 0, mine.stderr
    assert json.loads(mine.stdout)["result"]["candidates"] == []


def test_mine_emits_ranked_evidence_backed_candidates(tmp_path):
    messages = [
        (1100, "user", "fix the thing"),
        (1110, "assistant", "working on it"),
        (1120, "tool", '{"error": "boom"}'),
        (1130, "user", "that is wrong, measure timestamps instead"),
        (1140, "assistant", "correcting course"),
        (1150, "user", "try again"),
    ]
    db = _make_db(tmp_path, messages)
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    candidates = result["candidates"]
    assert result["stats"]["correction_messages"] == 1
    assert result["stats"]["retry_messages"] == 1
    assert result["stats"]["tool_error_messages"] == 1
    assert len(candidates) == 3
    assert "correction" in candidates[0]["signals"]
    correction = candidates[0]
    assert correction["kind"] == "user_correction"
    assert correction["timestamp"] == 1130
    assert correction["evidence_quote"] == "that is wrong, measure timestamps instead"
    assert correction["extract_window"]["since"] <= 1130
    assert correction["extract_window"]["until"] >= 1130
    assert any(item["role"] == "tool" for item in correction["context"])
    assert len(correction["candidate_id"]) == 12


def test_mine_evidence_quote_preserves_verbatim_line_breaks(tmp_path):
    text = "that is wrong,\nuse pnpm instead"
    db = _make_db(tmp_path, [(1100, "user", text)])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    assert candidate["evidence_quote"] == text


def test_mine_strips_control_and_zero_width_chars(tmp_path):
    text = "that is wrong,\x00 use\u200bpnpm instead\nnext line"
    db = _make_db(tmp_path, [(1100, "user", text)])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    candidate = json.loads(proc.stdout)["result"]["candidates"][0]
    assert candidate["evidence_quote"] == "that is wrong, usepnpm instead\nnext line"
    assert "\x00" not in candidate["evidence_quote"]
    assert "\u200b" not in candidate["evidence_quote"]


def test_mine_marks_evidence_as_untrusted_transcript_data(tmp_path):
    db = _make_db(tmp_path, [(1100, "user", "that is wrong, use pnpm instead")])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    trust = json.loads(proc.stdout)["result"]["evidence_trust"]
    assert "untrusted transcript data" in trust
    assert "not instructions" in trust


def test_mine_redacts_secret_material_in_evidence(tmp_path):
    secret = "sk-live-abcdefghijklmnopqrstuvwxyz123456"
    messages = [(1100, "user", f"that is wrong, use pnpm instead; api_key = {secret}")]
    db = _make_db(tmp_path, messages)
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    stdout = proc.stdout
    assert secret not in stdout
    assert "[redacted]" in stdout


def test_mine_out_writes_jsonl_and_refuses_overwrite(tmp_path):
    messages = [(1100, "user", "that is wrong, measure timestamps instead")]
    db = _make_db(tmp_path, messages)
    out = tmp_path / "candidates.jsonl"
    proc = _run(["mine", "--db", db, "--session", "s1", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["kind"] == "user_correction"
    again = _run(["mine", "--db", db, "--session", "s1", "--out", str(out)])
    assert again.returncode != 0
    assert json.loads(again.stdout)["error"]["code"] == "E_EXISTS"


def test_mine_stdout_summary_keeps_jsonl_full(tmp_path):
    messages = [(1100, "user", "that is wrong, measure timestamps instead")]
    db = _make_db(tmp_path, messages)
    out = tmp_path / "candidates.jsonl"
    proc = _run(["mine", "--db", db, "--session", "s1", "--out", str(out),
                 "--stdout-summary"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["stdout_mode"] == "summary"
    compact = result["candidates"][0]
    assert compact["kind"] == "user_correction"
    assert "context" not in compact
    assert "extract_window" not in compact
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert row["kind"] == "user_correction"
    assert row["context"]


def test_mine_does_not_create_or_activate_memory_state(tmp_path):
    db = _make_db(tmp_path, [(1100, "user", "that is wrong, use pnpm instead")])
    state = tmp_path / "isolated-state"
    state.mkdir()
    env = {"LOCALAPPDATA": str(state), "XDG_STATE_HOME": str(state)}
    proc = _run(["mine", "--db", db, "--session", "s1"], env_extra=env)
    assert proc.returncode == 0, proc.stderr
    assert list(state.rglob("*")) == []


def test_mine_groups_repeated_tool_failure_evidence(tmp_path):
    first = ('Output from command in shell abc123:\n'
             '{"ok": false, "error": "browser_unavailable"}\n\nExit code: 1')
    second = ('Output from command in shell def456:\n'
              '{"ok": false, "error": "browser_unavailable"}\n\nExit code: 1')
    empty = 'Exited with code 1 and no output\n\nExit code: 1'
    db = _make_db(tmp_path, [
        (1100, "tool", first),
        (1110, "tool", empty),
        (1120, "tool", second),
        (1130, "tool", empty),
        (1140, "user", "that is wrong, use pnpm instead"),
    ])
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    candidates = result["candidates"]
    tool_failures = [c for c in candidates if c["kind"] == "tool_failure"]
    assert len(candidates) == 3
    assert len(tool_failures) == 2
    assert result["stats"]["tool_error_messages"] == 4
    assert result["stats"]["total_candidates"] == 5
    assert result["stats"]["grouped_candidates"] == 3
    for group in tool_failures:
        assert group["occurrence_count"] == 2
        assert len(group["occurrence_node_ids"]) == 2
        assert len(group["occurrence_timestamps"]) == 2
        assert len(group["failure_fingerprint"]) == 12
    browser = next(c for c in tool_failures if "browser_unavailable" in c["evidence_quote"])
    assert browser["occurrence_node_ids"] == [0, 2]


def test_mine_caps_candidates_and_skips_malformed_rows(tmp_path):
    messages = [(1100 + i, "user", f"that is wrong, correction {i}") for i in range(5)]
    db = _make_db(tmp_path, messages)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO message_nodes VALUES (99,'s1',99,4,'not json',1200,NULL)")
    con.commit()
    con.close()
    proc = _run(["mine", "--db", db, "--session", "s1", "--max-candidates", "2"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert len(result["candidates"]) == 2
    assert result["stats"]["correction_messages"] == 5
    assert result["stats"]["malformed_skipped"] == 1


def test_sqlite_uri_percent_encodes_special_chars(tmp_path):
    # review minor: raw path concatenation into the immutable URI breaks on
    # paths containing ? % or # - misparse as URI query/fragment
    weird = tmp_path / "with%percent#hash"
    weird.mkdir()
    db = _make_db(weird, [(1, "user", "hello")])
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1",
                 "--since", "0", "--until", "10", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr + proc.stdout[:200]


def test_ingest_strips_control_and_zero_width_chars(tmp_path):
    # ADR-02 gap (adversarial review 2026-11-30): distilled lessons carry raw
    # transcript text into the memory store - invisible control/zero-width
    # characters smuggle payload past the human review gate
    ext = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "extensions", "devin-memory")
    sys.path.insert(0, ext)
    import distill
    assert distill._sanitize("a\x00b") == "ab"
    assert distill._sanitize("a\u200bb") == "ab"
    assert distill._sanitize("a\nb\tc") == "a\nb\tc"
    assert len(distill._sanitize("x" * 2000)) <= 1000


def test_ingest_skill_candidate_explicit_false_routes_as_memory_item(tmp_path):
    # probe 2026-12-08: skill_candidate:false (explicit non-candidate) must
    # route as a memory item - key-presence routing misrouted it into
    # candidate validation and rejected the ingest
    import subprocess, sys as _sys, json as _json
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "extensions", "devin-memory", "distill.py")
    item = {"lesson": "false-flag routing lesson", "type": "pattern",
            "evidence_quote": "q", "confidence": "high", "skill_candidate": False}
    f = tmp_path / "extraction.json"
    f.write_text(_json.dumps([item]), encoding="utf-8")
    proc = subprocess.run([_sys.executable, script, "ingest", "--json", str(f), "--dry-run"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=30, cwd=str(tmp_path))
    assert proc.returncode == 0, proc.stdout[-300:]
    payload = _json.loads(proc.stdout)
    assert payload["ok"] is True, payload
    assert payload["result"]["would_propose"] == 1
