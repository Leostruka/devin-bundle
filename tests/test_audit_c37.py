"""Tests for audit c37 subprocess-encoding detection sensitivity.

Mutation probe 2026-12-08: canonical subprocess.run(text=True) without
encoding= is detected, but direct-import shape (from subprocess import
run) evades - the check only matched attribute access on the
`subprocess` module name. Same violation class, different import style.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from audit_checks._ctx import Ctx  # noqa: E402
from audit_checks import m_contract  # noqa: E402

CANONICAL_VIOLATOR = '''
import subprocess
def go():
    return subprocess.run(["ls"], capture_output=True, text=True)
'''

DIRECT_IMPORT_VIOLATOR = '''
from subprocess import run
def go():
    return run(["ls"], capture_output=True, text=True)
'''

DIRECT_IMPORT_ALIASED = '''
from subprocess import run as sprun
def go():
    return sprun(["ls"], capture_output=True, text=True)
'''

CORRECT_PINNED = '''
import subprocess
def go():
    return subprocess.run(["ls"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
'''

CORRECT_DIRECT_PINNED = '''
from subprocess import run
def go():
    return run(["ls"], capture_output=True, text=True, encoding="utf-8")
'''

UNRELATED_RUN = '''
def run(cmd, text=True):
    return cmd

def go():
    return run(["ls"], capture_output=True, text=True)
'''


def _plant(tmp_path, name, src):
    ext = tmp_path / "extensions" / "probe"
    ext.mkdir(parents=True)
    (ext / name).write_text(src, encoding="utf-8")


def _run_c37(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = Ctx()
    m_contract.c37(ctx)
    return ctx


def _flagged(ctx, name):
    return any(name in w for w in ctx.warnings)


def test_c37_detects_canonical_shape(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", CANONICAL_VIOLATOR)
    assert _flagged(_run_c37(tmp_path, monkeypatch), "violator.py")


def test_c37_detects_direct_import_shape(tmp_path, monkeypatch):
    # blind spot: from subprocess import run evaded pre-fix
    _plant(tmp_path, "violator.py", DIRECT_IMPORT_VIOLATOR)
    assert _flagged(_run_c37(tmp_path, monkeypatch), "violator.py")


def test_c37_detects_aliased_direct_import(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", DIRECT_IMPORT_ALIASED)
    assert _flagged(_run_c37(tmp_path, monkeypatch), "violator.py")


def test_c37_passes_pinned_canonical(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", CORRECT_PINNED)
    assert not _flagged(_run_c37(tmp_path, monkeypatch), "correct.py")


def test_c37_passes_pinned_direct_import(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", CORRECT_DIRECT_PINNED)
    assert not _flagged(_run_c37(tmp_path, monkeypatch), "correct.py")


def test_c37_passes_unrelated_local_run(tmp_path, monkeypatch):
    # a user-defined run() must not false-positive: no subprocess import
    _plant(tmp_path, "correct.py", UNRELATED_RUN)
    assert not _flagged(_run_c37(tmp_path, monkeypatch), "correct.py")
