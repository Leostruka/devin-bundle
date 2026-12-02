"""Subprocess contract tests for scripts/run-ledger.py."""
import importlib.util
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run-ledger.py"
PY = sys.executable


def _run_cli(cwd, *args):
    return subprocess.run(
        [PY, str(SCRIPT), *[str(arg) for arg in args]],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20)


def _payload(proc):
    assert proc.stdout, proc.stderr
    return json.loads(proc.stdout)


def _load_run_ledger_module():
    spec = importlib.util.spec_from_file_location("run_ledger_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _blocker(ref="issue-06"):
    return {
        "lane": "media3",
        "writer": "worker-a",
        "kind": "blocker",
        "state": "open",
        "refs": [ref],
        "detail": "waiting on the shared ledger board",
    }


def _resolution(ref="issue-06"):
    return {
        "lane": "media3",
        "writer": "worker-b",
        "kind": "resolution",
        "state": "resolved",
        "refs": [ref],
    }


def _append(cwd, ledger, event):
    return _run_cli(
        cwd, "append", "--ledger", ledger,
        "--event", json.dumps(event, ensure_ascii=False))


def _open_blockers(cwd, ledger):
    return _run_cli(cwd, "--ledger", ledger, "--open-blockers", "--json")


def test_appended_blocker_is_returned_exactly_once(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    event = _blocker()

    append = _append(tmp_path, ledger, event)
    assert append.returncode == 0, append.stderr
    append_obj = _payload(append)
    assert append_obj["ok"] is True
    assert append_obj["api_version"] == 2
    assert append_obj["meta"]["answered_by"]["wrapper"] == "run-ledger"

    query = _open_blockers(tmp_path, ledger)
    assert query.returncode == 0, query.stderr
    obj = _payload(query)
    assert obj["ok"] is True
    assert obj["count"] == 1
    assert obj["blockers"] == [event]
    assert obj["blockers"].count(event) == 1


def test_later_resolution_removes_blocker_from_open_blockers(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    assert _append(tmp_path, ledger, _blocker()).returncode == 0
    assert _append(tmp_path, ledger, _resolution()).returncode == 0

    query = _open_blockers(tmp_path, ledger)

    assert query.returncode == 0, query.stderr
    obj = _payload(query)
    assert obj["ok"] is True
    assert obj["count"] == 0
    assert obj["blockers"] == []


def test_resolution_before_blocker_does_not_resolve_it(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    assert _append(tmp_path, ledger, _resolution()).returncode == 0
    assert _append(tmp_path, ledger, _blocker()).returncode == 0

    query = _open_blockers(tmp_path, ledger)

    assert query.returncode == 0, query.stderr
    assert _payload(query)["blockers"] == [_blocker()]


def test_resolution_removes_only_blockers_sharing_a_ref(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    resolved = _blocker("issue-a")
    still_open = _blocker("issue-b")
    assert _append(tmp_path, ledger, resolved).returncode == 0
    assert _append(tmp_path, ledger, still_open).returncode == 0
    assert _append(tmp_path, ledger, _resolution("issue-a")).returncode == 0

    query = _open_blockers(tmp_path, ledger)

    assert query.returncode == 0, query.stderr
    assert _payload(query)["blockers"] == [still_open]


def test_append_writes_one_utf8_jsonl_record(tmp_path):
    ledger = tmp_path / "nested" / "run-ledger.jsonl"
    event = _blocker("issue-ümlaut")
    event["detail"] = "non-ASCII blocker: coordination nécessaire"

    proc = _append(tmp_path, ledger, event)

    assert proc.returncode == 0, proc.stderr
    raw = ledger.read_text(encoding="utf-8")
    assert len(raw.splitlines()) == 1
    assert json.loads(raw) == event
    assert "coordination nécessaire" in raw
    assert b"\r" not in ledger.read_bytes()


def test_malformed_event_json_is_rejected_without_append(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"

    proc = _run_cli(tmp_path, "append", "--ledger", ledger, "--event", "{not-json")

    assert proc.returncode != 0
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["status"] == "rejected"
    assert not ledger.exists()


@pytest.mark.parametrize("event,needle", [
    ({**_blocker(), "command": "do something"}, "control fields"),
    ({**_blocker(), "instructions": "do something"}, "control fields"),
    ({**_blocker(), "extra": True}, "unknown fields"),
    ({**_blocker(), "lane": ""}, "lane"),
    ({**_blocker(), "writer": "   "}, "writer"),
    ({**_blocker(), "kind": "message"}, "kind"),
    ({**_blocker(), "state": "half-open"}, "state"),
    ({**_blocker(), "state": "resolved"}, "state"),
    ({**_blocker(), "refs": []}, "refs"),
    ({**_blocker(), "refs": "issue-06"}, "refs"),
    ({**_blocker(), "refs": ["issue-06", "issue-06"]}, "duplicate"),
    ({**_blocker(), "refs": ["issue-06", 7]}, "refs"),
    ({**_blocker(), "detail": 3}, "detail"),
])
def test_schema_validation_rejects_bad_events(tmp_path, event, needle):
    proc = _run_cli(
        tmp_path, "validate",
        "--event", json.dumps(event, ensure_ascii=False))

    assert proc.returncode != 0
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["valid"] is False
    assert any(needle in error for error in obj["errors"])


@pytest.mark.parametrize("missing", ["lane", "writer", "kind", "state", "refs"])
def test_schema_requires_all_core_fields(tmp_path, missing):
    event = _blocker()
    event.pop(missing)

    proc = _run_cli(tmp_path, "validate", "--event", json.dumps(event))

    assert proc.returncode != 0
    obj = _payload(proc)
    assert obj["valid"] is False
    assert any(missing in error for error in obj["errors"])


def test_validate_accepts_valid_event_without_writing(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    event = _blocker()

    proc = _run_cli(
        tmp_path, "validate", "--ledger", ledger,
        "--event", json.dumps(event))

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["valid"] is True
    assert not ledger.exists()


def test_validate_ledger_reports_malformed_jsonl(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    ledger.write_text(
        json.dumps(_blocker(), ensure_ascii=False) + "\n"
        + "{bad json\n",
        encoding="utf-8")

    proc = _run_cli(tmp_path, "validate", "--ledger", ledger)

    assert proc.returncode != 0
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["valid"] is False
    assert obj["events"] == 1
    assert any("line 2" in error for error in obj["errors"])


def test_query_rejects_invalid_existing_ledger(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"
    bad = _blocker()
    bad.pop("writer")
    ledger.write_text(json.dumps(bad) + "\n", encoding="utf-8")

    proc = _open_blockers(tmp_path, ledger)

    assert proc.returncode != 0
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["status"] == "error"
    assert any("writer" in error for error in obj["errors"])


def test_append_accepts_field_flags(tmp_path):
    ledger = tmp_path / "run-ledger.jsonl"

    proc = _run_cli(
        tmp_path, "append", "--ledger", ledger,
        "--lane", "media3", "--writer", "worker-a",
        "--kind", "blocker", "--state", "open",
        "--refs", "issue-06,pr-1", "--detail", "flag input")

    assert proc.returncode == 0, proc.stderr
    event = json.loads(ledger.read_text(encoding="utf-8"))
    assert event["refs"] == ["issue-06", "pr-1"]
    assert event["detail"] == "flag input"


def test_missing_ledger_validates_as_empty(tmp_path):
    ledger = tmp_path / "missing.jsonl"

    proc = _run_cli(tmp_path, "validate", "--ledger", ledger)

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["valid"] is True
    assert obj["events"] == 0
    assert obj["exists"] is False


def test_default_storage_path_stays_under_cwd(tmp_path):
    event = _blocker()

    append = _run_cli(
        tmp_path, "append", "--event", json.dumps(event, ensure_ascii=False))

    assert append.returncode == 0, append.stderr
    ledger = tmp_path / ".devin" / "scratch" / "run-ledger.jsonl"
    assert ledger.is_file()
    query = _run_cli(tmp_path, "--open-blockers", "--json")
    assert query.returncode == 0, query.stderr
    assert _payload(query)["blockers"] == [event]


def test_concurrent_large_appends_do_not_interleave(tmp_path):
    module = _load_run_ledger_module()
    ledger = tmp_path / "concurrent.jsonl"
    events = []
    for index in range(24):
        event = _blocker("issue-{:02d}".format(index))
        event["writer"] = "worker-{:02d}".format(index)
        event["detail"] = "detail-{:02d}-".format(index) + ("x" * 8192)
        events.append(event)

    with ThreadPoolExecutor(max_workers=12) as pool:
        errors = list(pool.map(
            lambda event: module._append_event(ledger, event), events))

    assert errors == [""] * len(events)
    lines = ledger.read_bytes().splitlines()
    assert len(lines) == len(events)
    assert all(len(line) > 8192 for line in lines)
    parsed = [json.loads(line.decode("utf-8")) for line in lines]
    assert sorted(event["refs"][0] for event in parsed) == sorted(
        event["refs"][0] for event in events)


@pytest.mark.parametrize("position", ["before", "after"])
def test_ledger_option_position_is_honored(tmp_path, position):
    ledger = tmp_path / "positioned.jsonl"
    event = _blocker()
    event_json = json.dumps(event, ensure_ascii=False)
    if position == "before":
        args = ("--ledger", ledger, "append", "--event", event_json)
    else:
        args = ("append", "--ledger", ledger, "--event", event_json)

    proc = _run_cli(tmp_path, *args)

    assert proc.returncode == 0, proc.stderr
    assert json.loads(ledger.read_text(encoding="utf-8")) == event


def test_conflicting_ledger_options_are_rejected(tmp_path):
    first = tmp_path / "first.jsonl"
    second = tmp_path / "second.jsonl"

    proc = _run_cli(
        tmp_path, "--ledger", first, "append", "--ledger", second,
        "--event", json.dumps(_blocker()))

    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is False
    assert "conflicting" in obj["error"]
    assert not first.exists()
    assert not second.exists()


@pytest.mark.parametrize("field,value", [
    ("kind", []),
    ("state", {}),
])
def test_unhashable_schema_values_are_envelope_errors(tmp_path, field, value):
    event = _blocker()
    event[field] = value

    proc = _run_cli(tmp_path, "validate", "--event", json.dumps(event))

    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["valid"] is False
    assert any(field in error for error in obj["errors"])
