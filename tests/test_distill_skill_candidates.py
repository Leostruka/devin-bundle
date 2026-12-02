"""Tests for the skill-candidate distillation lane (issue 08).

Extraction gain: recurring multi-step tool workflows compress toward
skills, not memory notes. Ingest routes skill candidates to proposal
files under .devin/scratch/skill-proposals/ - pending-only, human
publishes (ADR-02); never the memory store, never a skills directory,
never automatic. Also covers the sessions tool-call density column.
"""
import json
import os
import sqlite3
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "extensions", "devin-memory", "distill.py")


def _run(args, cwd=None, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, SCRIPT] + args, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=30,
        cwd=str(cwd) if cwd else None)


def _candidate(slug, confidence="medium"):
    return {
        "skill_candidate": slug,
        "trigger_description": f"when the {slug} workflow recurs",
        "evidence_quote": "same tool sequence twice in the window",
        "confidence": confidence,
        "suggested_target": f".devin/skills/{slug}/SKILL.md",
    }


def _write(tmp_path, items):
    f = tmp_path / "extraction.json"
    f.write_text(json.dumps(items), encoding="utf-8")
    return str(f)


def _memory_item(lesson="dry-run duplicate regression lesson"):
    return {"lesson": lesson, "type": "pattern",
            "evidence_quote": "repeat ingest evidence", "confidence": "medium"}


# --- schema validation -------------------------------------------------

def test_skill_candidate_valid_accepted_in_dry_run(tmp_path):
    proc = _run(["ingest", "--json", _write(tmp_path, [_candidate("wf-alpha")]),
                 "--dry-run"], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["result"]["would_propose_skill_candidates"] == 1
    assert payload["result"]["skill_candidates"] == ["wf-alpha"]
    assert payload["result"]["would_propose"] == 0


def test_skill_candidate_missing_fields_rejected(tmp_path):
    bad = {"skill_candidate": "wf-alpha", "confidence": "high"}
    proc = _run(["ingest", "--json", _write(tmp_path, [bad]), "--dry-run"],
                cwd=tmp_path)
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["error"]["code"] == "E_FORMAT"
    assert "trigger_description" in payload["error"]["message"]


def test_skill_candidate_bad_confidence_rejected(tmp_path):
    proc = _run(["ingest", "--json",
                 _write(tmp_path, [_candidate("wf-alpha", confidence="sure")]),
                 "--dry-run"], cwd=tmp_path)
    assert proc.returncode != 0
    assert "confidence" in json.loads(proc.stdout)["error"]["message"]


def test_skill_candidate_non_slug_rejected_no_traceback(tmp_path):
    # path-safety boundary: the slug becomes a filename
    for evil in ("../escape", "WF Caps", "a" * 70, "semi;colon"):
        bad = _candidate(evil)
        proc = _run(["ingest", "--json", _write(tmp_path, [bad]), "--dry-run"],
                    cwd=tmp_path)
        assert proc.returncode != 0, f"slug {evil!r} accepted"
        assert "Traceback" not in proc.stderr
        assert "slug" in json.loads(proc.stdout)["error"]["message"]


def test_skill_candidate_newline_suffixed_slug_rejected(tmp_path):
    bad = _candidate("aa\n")
    proc = _run(["ingest", "--json", _write(tmp_path, [bad]), "--dry-run"],
                cwd=tmp_path)
    assert proc.returncode != 0
    assert "slug" in json.loads(proc.stdout)["error"]["message"]


def test_skill_candidate_nonstring_fields_rejected(tmp_path):
    bad = _candidate("wf-alpha")
    bad["evidence_quote"] = 42
    proc = _run(["ingest", "--json", _write(tmp_path, [bad]), "--dry-run"],
                cwd=tmp_path)
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr


def test_mixed_array_routes_both_classes_in_dry_run(tmp_path):
    items = [_candidate("wf-alpha"),
             {"lesson": "a memory lesson", "type": "pattern",
              "evidence_quote": "q", "confidence": "low"}]
    proc = _run(["ingest", "--json", _write(tmp_path, items), "--dry-run"],
                cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["would_propose"] == 1
    assert result["would_propose_skill_candidates"] == 1


# --- routing -------------------------------------------------------------

def test_ingest_writes_proposal_file_not_memory(tmp_path):
    propdir = tmp_path / "props"
    src = _write(tmp_path, [_candidate("wf-route-test")])
    state = str(tmp_path / "memstate")
    proc = _run(["ingest", "--json", src, "--proposals-dir", str(propdir)],
                cwd=tmp_path,
                env_extra={"LOCALAPPDATA": state, "XDG_STATE_HOME": state})
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["skill_proposals"] == ["wf-route-test"]
    assert result["proposed"] == 0  # nothing went to the memory store

    target = propdir / "wf-route-test.md"
    assert target.is_file()
    text = target.read_text(encoding="utf-8")
    assert "status: pending-human-approval" in text
    assert "wf-route-test" in text
    assert "same tool sequence twice" in text  # evidence carried
    assert "provenance" in text
    assert "Draft SKILL.md skeleton" in text
    # never a skills directory write
    assert not (tmp_path / ".devin" / "skills" / "wf-route-test").exists()


def test_proposal_file_never_overwritten_rerun_is_duplicate(tmp_path):
    propdir = tmp_path / "props"
    src = _write(tmp_path, [_candidate("wf-idem")])
    env = {"LOCALAPPDATA": str(tmp_path / "m"), "XDG_STATE_HOME": str(tmp_path / "m")}
    first = _run(["ingest", "--json", src, "--proposals-dir", str(propdir)],
                 cwd=tmp_path, env_extra=env)
    assert json.loads(first.stdout)["result"]["skill_proposals"] == ["wf-idem"]
    original = (propdir / "wf-idem.md").read_text(encoding="utf-8")
    second = _run(["ingest", "--json", src, "--proposals-dir", str(propdir)],
                  cwd=tmp_path, env_extra=env)
    result = json.loads(second.stdout)["result"]
    assert result["skill_proposals"] == []
    assert "wf-idem" in result["skill_duplicates"]
    assert (propdir / "wf-idem.md").read_text(encoding="utf-8") == original


def test_dedupe_against_existing_skill(tmp_path):
    skills = tmp_path / ".devin" / "skills" / "wf-existing"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("---\nname: wf-existing\n---\n", encoding="utf-8")
    src = _write(tmp_path, [_candidate("wf-existing"), _candidate("wf-novel")])
    proc = _run(["ingest", "--json", src, "--proposals-dir", str(tmp_path / "p"),
                 "--dry-run"], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["skill_duplicates"] == ["wf-existing"]
    assert result["skill_candidates"] == ["wf-novel"]


def test_dedupe_against_bare_skills_root(tmp_path):
    # first real-run finding 3: the bundle repo keeps 195 skills in a bare
    # `skills/` root, not `.devin/skills` - without scanning it, every repo
    # skill was invisible to dedupe
    skills = tmp_path / "skills" / "wf-repo-skill"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text(
        "---\nname: wf-repo-skill\n---\n", encoding="utf-8")
    src = _write(tmp_path, [_candidate("wf-repo-skill")])
    proc = _run(["ingest", "--json", src, "--dry-run"], cwd=tmp_path)
    result = json.loads(proc.stdout)["result"]
    assert result["skill_duplicates"] == ["wf-repo-skill"]
    assert result["would_propose_skill_candidates"] == 0


def test_dedupe_by_skill_md_name_field(tmp_path):
    # dir name differs from the published skill name; the name: field
    # inside SKILL.md must also dedupe
    skills = tmp_path / ".devin" / "skills" / "some-dir"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text("---\nname: wf-named\n---\n", encoding="utf-8")
    src = _write(tmp_path, [_candidate("wf-named")])
    proc = _run(["ingest", "--json", src, "--dry-run"], cwd=tmp_path)
    result = json.loads(proc.stdout)["result"]
    assert result["skill_duplicates"] == ["wf-named"]
    assert result["would_propose_skill_candidates"] == 0


def test_dry_run_writes_nothing(tmp_path):
    src = _write(tmp_path, [_candidate("wf-dry")])
    proc = _run(["ingest", "--json", src, "--dry-run"], cwd=tmp_path)
    assert proc.returncode == 0
    assert not (tmp_path / ".devin").exists()


def test_same_batch_duplicate_slug_proposes_once(tmp_path):
    propdir = tmp_path / "props"
    src = _write(tmp_path, [_candidate("wf-twice"), _candidate("wf-twice")])
    env = {"LOCALAPPDATA": str(tmp_path / "m"), "XDG_STATE_HOME": str(tmp_path / "m")}
    proc = _run(["ingest", "--json", src, "--proposals-dir", str(propdir)],
                cwd=tmp_path, env_extra=env)
    result = json.loads(proc.stdout)["result"]
    assert result["skill_proposals"] == ["wf-twice"]
    assert "wf-twice" in result["skill_duplicates"]


def test_same_batch_duplicate_slug_dry_run_reports_real_write_dedupe(tmp_path):
    src = _write(tmp_path, [_candidate("wf-twice"), _candidate("wf-twice")])
    proc = _run(["ingest", "--json", src, "--proposals-dir",
                 str(tmp_path / "props"), "--dry-run"], cwd=tmp_path)
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    assert result["would_propose_skill_candidates"] == 1
    assert result["skill_candidates"] == ["wf-twice"]
    assert result["skill_duplicates"] == ["wf-twice"]


# --- sessions density column -------------------------------------------

def _make_tool_db(tmp_path, assistant_specs, working_directory="/x"):
    """assistant_specs: list of tool_calls lists (or None) per assistant msg."""
    db = tmp_path / "sessions.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE sessions (id TEXT, working_directory TEXT, "
                "backend_type TEXT, model TEXT, agent_mode TEXT, created_at INTEGER, "
                "last_activity_at INTEGER, title TEXT, main_chain_id TEXT, "
                "shell_last_seen_index INTEGER)")
    con.execute("CREATE TABLE message_nodes (row_id INTEGER PRIMARY KEY, session_id TEXT, "
                "node_id INTEGER, parent_node_id INTEGER, chat_message TEXT, "
                "created_at INTEGER, metadata TEXT)")
    con.execute("INSERT INTO sessions VALUES ('s1',?,'b','m','a',1000,2000,'t','c',0)",
                (working_directory,))
    row = 1
    for i, tcs in enumerate(assistant_specs):
        msg = {"role": "assistant", "content": f"reply {i}"}
        if tcs is not None:
            msg["tool_calls"] = [
                {"id": f"tc{j}", "name": name, "arguments": {}, "index": j,
                 "kind": "function"} for j, name in enumerate(tcs)]
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (row, "s1", i, i - 1 if i else None, json.dumps(msg), 1100 + i))
        row += 1
    con.commit()
    con.close()
    return str(db)


def test_sessions_density_counts_tool_calls(tmp_path):
    # 4 assistant messages, 3 bearing tool calls, 5 calls total
    db = _make_tool_db(tmp_path, [["exec", "read"], None, ["exec"], ["exec", "exec"]])
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["assistant_messages"] == 4
    assert session["tool_messages"] == 3
    assert session["tool_calls"] == 5
    assert session["tool_density"] == 1.25


def test_sessions_density_zero_without_tool_calls(tmp_path):
    db = _make_tool_db(tmp_path, [None, None])
    proc = _run(["sessions", "--db", db])
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["tool_calls"] == 0
    assert session["tool_density"] == 0.0
    # column present even when nothing countable happened
    assert "tool_messages" in session


# --- extract window shows tool workflows --------------------------------

def test_extract_renders_tool_calls_in_window(tmp_path):
    db = _make_tool_db(tmp_path, [["exec", "read"], ["exec"]])
    out = tmp_path / "out"
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    text = list(out.glob("*.md"))[0].read_text(encoding="utf-8")
    assert "[tool] exec" in text
    assert "[tool] read" in text


def test_extract_keeps_empty_text_tool_only_assistant_messages(tmp_path):
    # the core visibility fix: an assistant turn that only calls tools must
    # not vanish from the window - that is where the workflows live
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
    msg = {"role": "assistant", "content": "",
           "tool_calls": [{"id": "t", "name": "exec",
                           "arguments": {"command": "git status"}, "index": 0,
                           "kind": "function"}]}
    con.execute("INSERT INTO message_nodes VALUES (1,'s1',0,NULL,?,1100,NULL)",
                (json.dumps(msg),))
    con.commit()
    con.close()
    out = tmp_path / "out"
    proc = _run(["extract", "--db", str(db), "--session", "s1", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    text = list(out.glob("*.md"))[0].read_text(encoding="utf-8")
    assert "[tool] exec" in text
    assert "git status" in text  # arguments visible, truncated if huge


# --- project-root safety and memory dry-run parity ----------------------

def _extract_stamped_window(tmp_path, project_root):
    db = _make_tool_db(tmp_path, [["exec"]], working_directory=str(project_root))
    out = tmp_path / "transcripts"
    proc = _run(["extract", "--db", db, "--session", "s1", "--out", str(out)])
    assert proc.returncode == 0, proc.stderr
    return out


def test_foreign_stamped_transcript_refused_without_explicit_allow(tmp_path):
    foreign = tmp_path / "foreign-project"
    target = tmp_path / "target-project"
    foreign.mkdir()
    target.mkdir()
    out = _extract_stamped_window(tmp_path, foreign)
    stamped = next(out.glob("*.md")).read_text(encoding="utf-8")
    assert "# session_project_root:" in stamped
    src = out / "extraction.json"
    src.write_text(json.dumps([_memory_item()]), encoding="utf-8")
    state = str(tmp_path / "memstate")
    env = {"LOCALAPPDATA": state, "XDG_STATE_HOME": state}

    proc = _run(["ingest", "--json", str(src), "--project-root", str(target),
                 "--dry-run"], cwd=target, env_extra=env)
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["error"]["code"] == "E_CROSS_PROJECT"
    assert "allow-cross-project" in payload["error"]["message"]

    real = _run(["ingest", "--json", str(src), "--project-root", str(target)],
                cwd=target, env_extra=env)
    assert real.returncode != 0
    assert json.loads(real.stdout)["error"]["code"] == "E_CROSS_PROJECT"
    assert not (target / ".devin").exists()

    allowed = _run(["ingest", "--json", str(src), "--project-root", str(target),
                    "--allow-cross-project", "--dry-run"], cwd=target, env_extra=env)
    assert allowed.returncode == 0, allowed.stderr + allowed.stdout


def test_same_project_stamped_transcript_ingest_unaffected(tmp_path):
    target = tmp_path / "target-project"
    target.mkdir()
    out = _extract_stamped_window(tmp_path, target)
    src = out / "extraction.json"
    src.write_text(json.dumps([_memory_item("same project lesson remains fresh")]),
                   encoding="utf-8")
    state = str(tmp_path / "memstate")
    proc = _run(["ingest", "--json", str(src), "--project-root", str(target),
                 "--dry-run"], cwd=target,
                env_extra={"LOCALAPPDATA": state, "XDG_STATE_HOME": state})
    assert proc.returncode == 0, proc.stderr + proc.stdout
    result = json.loads(proc.stdout)["result"]
    assert result["would_propose"] == 1
    assert result["duplicates"] == 0


def test_project_root_controls_skill_dedupe_and_default_proposals(tmp_path):
    target = tmp_path / "target-project"
    elsewhere = tmp_path / "elsewhere"
    (target / "skills" / "wf-existing").mkdir(parents=True)
    elsewhere.mkdir()
    src = _write(elsewhere, [_candidate("wf-existing"), _candidate("wf-novel")])
    state = str(tmp_path / "memstate")
    proc = _run(["ingest", "--json", src, "--project-root", str(target)],
                cwd=elsewhere,
                env_extra={"LOCALAPPDATA": state, "XDG_STATE_HOME": state})
    assert proc.returncode == 0, proc.stderr + proc.stdout
    result = json.loads(proc.stdout)["result"]
    assert result["skill_duplicates"] == ["wf-existing"]
    assert result["skill_proposals"] == ["wf-novel"]
    assert (target / ".devin" / "scratch" / "skill-proposals" / "wf-novel.md").is_file()
    assert not (elsewhere / ".devin").exists()


def test_dry_run_reports_existing_memory_lesson_as_duplicate(tmp_path):
    lesson = "dry-run memory duplicate regression lesson"
    src = _write(tmp_path, [_memory_item(lesson)])
    state = str(tmp_path / "memstate")
    env = {"LOCALAPPDATA": state, "XDG_STATE_HOME": state}
    first = _run(["ingest", "--json", src], cwd=tmp_path, env_extra=env)
    assert first.returncode == 0, first.stderr + first.stdout
    assert json.loads(first.stdout)["result"]["proposed"] == 1

    wrapper = os.path.join(os.path.dirname(SCRIPT), "wrapper.py")
    status_before = subprocess.run(
        [sys.executable, wrapper, "--json", "status"], capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=dict(os.environ, **env), timeout=30)
    revision_before = json.loads(status_before.stdout)["result"]["revision"]

    dry = _run(["ingest", "--json", src, "--dry-run"], cwd=tmp_path, env_extra=env)
    assert dry.returncode == 0, dry.stderr + dry.stdout
    result = json.loads(dry.stdout)["result"]
    assert result["would_propose"] == 0
    assert result["lessons"] == []
    assert result["duplicates"] == 1
    assert result["duplicate_lessons"] == [lesson]

    status_after = subprocess.run(
        [sys.executable, wrapper, "--json", "status"], capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env=dict(os.environ, **env), timeout=30)
    assert json.loads(status_after.stdout)["result"]["revision"] == revision_before
