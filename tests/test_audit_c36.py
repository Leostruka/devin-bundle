"""Tests for audit c36 CLI exit-code-contract detection sensitivity.

Empirical sensitivity mapping 2026-12-08 (issue 11): the check detected
only the canonical historical bug shape (print(json.dumps(call())) +
bare return 0, envelope built outside main). Two blind spots were
proven by planted violators: json.dump(sys.stdout) output idiom, and
inline envelope construction inside main (the "ok" substring of the
envelope literal itself satisfied the ok-awareness heuristic).

These tests pin detection per shape so tightening is measurable and
future regressions in sensitivity are caught. Fixtures are planted in
tmp trees; c36 is invoked in-process with cwd patched, since
_scan_py_files walks relative roots.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from audit_checks._ctx import Ctx  # noqa: E402
from audit_checks import m_lifecycle  # noqa: E402

CANONICAL_VIOLATOR = '''
import sys, json

def run():
    return {"ok": False, "error": {"code": "E_X", "message": "x"}}

def main():
    print(json.dumps(run()))
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''

JSON_DUMP_VIOLATOR = '''
import sys, json

def main():
    json.dump({"ok": False, "error": {"code": "E_X", "message": "x"}}, sys.stdout)
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''

INLINE_ENVELOPE_VIOLATOR = '''
import sys, json

def main():
    result = {"ok": False, "error": {"code": "E_X", "message": "x"}}
    print(json.dumps(result))
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''

CORRECT_OK_AWARE = '''
import sys, json

def main():
    result = {"ok": False, "error": {"code": "E_X", "message": "x"}}
    print(json.dumps(result))
    return 0 if result.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
'''

CORRECT_TRIO_STYLE = '''
import sys, json

def _fail(code, message):
    print(json.dumps({"ok": False, "error": {"code": code, "message": message}}))
    return 2

def main():
    try:
        print(json.dumps({"ok": True, "result": {}}))
        return 0
    except ValueError:
        return _fail("E_X", "x")

if __name__ == "__main__":
    sys.exit(main())
'''


def _plant(tmp_path, name, src):
    ext = tmp_path / "extensions" / "probe"
    ext.mkdir(parents=True)
    (ext / name).write_text(src, encoding="utf-8")


def _run_c36(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = Ctx()
    m_lifecycle.c36(ctx)
    return ctx


def test_c36_detects_canonical_shape(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", CANONICAL_VIOLATOR)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert any("violator.py" in w for w in ctx.warnings), ctx.warnings


def test_c36_detects_json_dump_idiom(tmp_path, monkeypatch):
    # blind spot 1: json.dump(env, sys.stdout) evaded detection pre-fix
    _plant(tmp_path, "violator.py", JSON_DUMP_VIOLATOR)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert any("violator.py" in w for w in ctx.warnings), ctx.warnings


def test_c36_detects_inline_envelope_construction(tmp_path, monkeypatch):
    # blind spot 2: inline-built envelope satisfied ok-awareness pre-fix
    _plant(tmp_path, "violator.py", INLINE_ENVELOPE_VIOLATOR)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert any("violator.py" in w for w in ctx.warnings), ctx.warnings


def test_c36_passes_ok_aware_exit_logic(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", CORRECT_OK_AWARE)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert not any("correct.py" in w for w in ctx.warnings), ctx.warnings


def test_c36_passes_trio_style_emitter(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", CORRECT_TRIO_STYLE)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert not any("correct.py" in w for w in ctx.warnings), ctx.warnings


CALL_RETURN_EXITCAPABLE = '''
import sys, json

def fail(msg):
    print(json.dumps({"ok": False, "error": msg}))
    return 1

def main():
    out = {"ok": True, "results": []}
    if not out["results"]:
        return fail("empty")
    print(json.dumps(out))
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''

LITERAL_OK_TRUE_ONLY = '''
import sys, json

def helper(path):
    try:
        open(path)
    except OSError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        sys.exit(2)
    return []

def main():
    helper("x")
    print(json.dumps({"ok": True, "scanned": 1}, indent=1))
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''


def test_c36_passes_call_return_exit_capable(tmp_path, monkeypatch):
    # false-positive regression: scripts/graph-query.py shape - nonzero
    # exit flows through return fail(...) call, invisible to constant scan
    _plant(tmp_path, "correct.py", CALL_RETURN_EXITCAPABLE)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert not any("correct.py" in w for w in ctx.warnings), ctx.warnings


def test_c36_passes_literal_ok_true_only_emitter(tmp_path, monkeypatch):
    # false-positive regression: scripts/rules-coverage.py shape - main
    # emits only literal ok:True; ok:false lives in a helper that exits
    _plant(tmp_path, "correct.py", LITERAL_OK_TRUE_ONLY)
    ctx = _run_c36(tmp_path, monkeypatch)
    assert not any("correct.py" in w for w in ctx.warnings), ctx.warnings
