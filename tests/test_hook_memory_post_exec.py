"""memory-post-exec hook -- unreadable note must not kill retrieval."""
import importlib.util
import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "memory-post-exec.py"
spec = importlib.util.spec_from_file_location("memory_post_exec", SCRIPT)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

PAYLOAD = {"hookEventName": "PostToolUse", "tool_name": "exec",
           "tool_input": {"command": "echo hi"},
           "tool_response": {"output": "hi"}}


def _run(tmp_path, monkeypatch, files):
    mem = tmp_path / "mem"
    mem.mkdir()
    for name, data in files.items():
        if isinstance(data, bytes):
            (mem / name).write_bytes(data)
        else:
            (mem / name).write_text(data, encoding="utf-8")
    monkeypatch.setattr(hook, "BASE", str(mem))
    out = io.StringIO()
    with patch.object(sys, "stdin", io.StringIO(json.dumps(PAYLOAD))), \
         patch.object(sys, "stdout", out), pytest.raises(SystemExit) as e:
        hook.main()
    return e.value.code, out.getvalue()


def test_unreadable_note_skipped(tmp_path, monkeypatch):
    code, _ = _run(tmp_path, monkeypatch,
                   {"bad.md": b"\x96\x97\x98 latin1 \x80",
                    "good.md": "---\ntitle: t\nstatus: active\n---\nbody"})
    assert code == 0


def test_valid_note_still_scores(tmp_path, monkeypatch):
    note = ("---\ntitle: \"t\"\nstatus: active\ncues:\n"
            "  - keyword: \"hi\"\n---\nmatched body")
    code, out = _run(tmp_path, monkeypatch,
                     {"bad.md": b"\x96\x97",
                      "good.md": note})
    assert code == 0
    assert "additionalContext" in out


def test_no_match_silent(tmp_path, monkeypatch):
    code, out = _run(tmp_path, monkeypatch,
                     {"good.md": "---\nstatus: active\n---\nnothing"})
    assert code == 0
    assert out == ""


def test_empty_cue_value_never_scores(tmp_path, monkeypatch):
    # C43: cues: [{keyword: ""}] made `'' in text` True on every exec
    note = ("---\ntitle: \"t\"\nstatus: active\ncues:\n"
            "  - keyword: \"\"\n---\nbody")
    code, out = _run(tmp_path, monkeypatch, {"n.md": note})
    assert code == 0 and out == ""


def test_nested_note_still_scores(tmp_path, monkeypatch):
    mem = tmp_path / "mem"
    nested = mem / "areas" / "hooks"
    nested.mkdir(parents=True)
    note = ("---\ntitle: \"nested\"\nstatus: active\ncues:\n"
            "  - keyword: \"hi\"\n---\nnested body")
    (nested / "note.md").write_text(note, encoding="utf-8")
    monkeypatch.setattr(hook, "BASE", str(mem))
    out = io.StringIO()
    with patch.object(sys, "stdin", io.StringIO(json.dumps(PAYLOAD))), \
         patch.object(sys, "stdout", out), pytest.raises(SystemExit) as e:
        hook.main()
    assert e.value.code == 0
    assert "nested body" in out.getvalue()


def test_empty_memory_does_not_import_glob(tmp_path):
    # Empty memory is the common path on a fresh machine. The old glob scan
    # paid ~5ms importing glob/fnmatch even when there was nothing to scan.
    script = """
import importlib.util, io, json, os, sys
path = sys.argv[1]
sys.path.insert(0, os.path.dirname(path))
spec = importlib.util.spec_from_file_location('memory_probe', path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
payload = {"hookEventName": "PostToolUse", "tool_name": "exec",
           "tool_input": {"command": "echo hi"},
           "tool_response": {"output": "hi"}}
old_stdin = sys.stdin
sys.stdin = io.StringIO(json.dumps(payload))
try:
    mod.main()
except SystemExit:
    pass
finally:
    sys.stdin = old_stdin
print(json.dumps({'glob': 'glob' in sys.modules, 'fnmatch': 'fnmatch' in sys.modules}))
"""
    import subprocess
    env = dict(os.environ)
    env["BUNDLE_MEMORY_DIR"] = str(tmp_path / "empty")
    (tmp_path / "empty").mkdir()
    proc = subprocess.run(
        [sys.executable, "-c", script, str(SCRIPT)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=15)
    assert proc.returncode == 0, proc.stderr
    loaded = json.loads(proc.stdout.strip().splitlines()[-1])
    assert loaded == {"glob": False, "fnmatch": False}


def test_iter_markdown_paths_matches_glob_order(tmp_path):
    # Tie order affects which equally scored notes enter TOP_K. Keep the
    # stdlib glob traversal contract without paying glob/fnmatch import cost.
    import glob
    for rel in ["z.md", "a/aa.md", "a/nest/n.md", "b.md/x", "c/c.md"]:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    expected = glob.glob(os.path.join(str(tmp_path), "**", "*.md"), recursive=True)
    assert list(hook.iter_markdown_paths(str(tmp_path))) == expected
