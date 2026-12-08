"""Tests for audit c38/c44/c45 enforcement checks.

Companion coverage to test_audit_c36/c37 - the enforcement spine's
encoding, stdlib-floor, and overwrite-refusal heuristics had no
dedicated tests. Detection behavior verified empirically by mutation
probes 2026-12-08; these tests pin it against regressions.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from audit_checks._ctx import Ctx  # noqa: E402
from audit_checks import m_contract  # noqa: E402

# --- c38 fixtures: file-I/O encoding pin -------------------------------

C38_OPEN_VIOLATOR = '''
def go(p):
    return open(p).read()
'''

C38_READTEXT_VIOLATOR = '''
from pathlib import Path
def go(p):
    return Path(p).read_text()
'''

C38_CORRECT = '''
from pathlib import Path
def go(p):
    return Path(p).read_text(encoding="utf-8")
'''

C38_BINARY_OK = '''
def go(p):
    return open(p, "rb").read()
'''

# --- c44 fixtures: stdlib 3.11 floor ------------------------------------

C44_BATCHED_VIOLATOR = '''
import itertools
def go(xs):
    return list(itertools.batched(xs, 2))
'''

C44_CORRECT = '''
def go(xs):
    return [xs[i:i+2] for i in range(0, len(xs), 2)]
'''

# --- c45 fixtures: overwrite refusal ------------------------------------

C45_VIOLATOR = '''
import argparse, json
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("{}")
    print(json.dumps({"ok": True}))
    return 0
'''

C45_CORRECT = '''
import argparse, json, os
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if os.path.exists(args.out):
        print(json.dumps({"ok": False}))
        return 1
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("{}")
    print(json.dumps({"ok": True}))
    return 0
'''


def _plant(tmp_path, name, src):
    ext = tmp_path / "extensions" / "probe"
    ext.mkdir(parents=True)
    (ext / name).write_text(src, encoding="utf-8")


def _run(tmp_path, monkeypatch, check):
    monkeypatch.chdir(tmp_path)
    ctx = Ctx()
    check(ctx)
    return ctx


def _flagged(ctx, name):
    return any(name in w for w in ctx.warnings)


# --- c38 tests ----------------------------------------------------------

def test_c38_detects_open_without_encoding(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", C38_OPEN_VIOLATOR)
    assert _flagged(_run(tmp_path, monkeypatch, m_contract.c38), "violator.py")


def test_c38_detects_read_text_without_encoding(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", C38_READTEXT_VIOLATOR)
    assert _flagged(_run(tmp_path, monkeypatch, m_contract.c38), "violator.py")


def test_c38_passes_pinned(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C38_CORRECT)
    assert not _flagged(_run(tmp_path, monkeypatch, m_contract.c38), "correct.py")


def test_c38_passes_binary_mode(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C38_BINARY_OK)
    assert not _flagged(_run(tmp_path, monkeypatch, m_contract.c38), "correct.py")


# --- c44 tests ----------------------------------------------------------

def test_c44_detects_itertools_batched(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", C44_BATCHED_VIOLATOR)
    ctx = _run(tmp_path, monkeypatch, m_contract.c44)
    assert _flagged(ctx, "violator.py") or any(
        "violator.py" in e for e in ctx.errors)


def test_c44_passes_manual_batching(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C44_CORRECT)
    ctx = _run(tmp_path, monkeypatch, m_contract.c44)
    assert not _flagged(ctx, "correct.py")
    assert not any("correct.py" in e for e in ctx.errors)


# --- c45 tests ----------------------------------------------------------

def test_c45_detects_overwrite_without_refusal(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", C45_VIOLATOR)
    assert _flagged(_run(tmp_path, monkeypatch, m_contract.c45), "violator.py")


def test_c45_passes_exists_refusal(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C45_CORRECT)
    assert not _flagged(_run(tmp_path, monkeypatch, m_contract.c45), "correct.py")


# --- c39 fixtures: stdio utf-8 pin ---------------------------------------

C39_VIOLATOR = '''
import sys, json
def go():
    for line in sys.stdin:
        json.loads(line)
'''

C39_READ_VIOLATOR = '''
import sys
def go():
    return sys.stdin.read()
'''

C39_RECONFIGURE_OK = '''
import sys
sys.stdin.reconfigure(encoding="utf-8")
def go():
    return sys.stdin.read()
'''

C39_BUFFER_OK = '''
import sys
def go():
    return sys.stdin.buffer.read()
'''

C39_NO_STDIN = '''
def go(p):
    return open(p, "rb").read()
'''


def test_c39_detects_stdin_iteration(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", C39_VIOLATOR)
    assert _flagged(_run(tmp_path, monkeypatch, m_contract.c39), "violator.py")


def test_c39_detects_stdin_read(tmp_path, monkeypatch):
    _plant(tmp_path, "violator.py", C39_READ_VIOLATOR)
    assert _flagged(_run(tmp_path, monkeypatch, m_contract.c39), "violator.py")


def test_c39_passes_reconfigure_pin(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C39_RECONFIGURE_OK)
    assert not _flagged(_run(tmp_path, monkeypatch, m_contract.c39), "correct.py")


def test_c39_passes_binary_buffer(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C39_BUFFER_OK)
    assert not _flagged(_run(tmp_path, monkeypatch, m_contract.c39), "correct.py")


def test_c39_passes_no_stdin_usage(tmp_path, monkeypatch):
    _plant(tmp_path, "correct.py", C39_NO_STDIN)
    assert not _flagged(_run(tmp_path, monkeypatch, m_contract.c39), "correct.py")


# --- c46 fixtures: slop-squatting guard -----------------------------------

C46_UNPINNED_SKILL = '''---
name: probe-skill
description: probe
---
Run `npx some-unvetted-tool` to do the thing.
'''

C46_PINNED_ALLOWLISTED = '''---
name: probe-skill
description: probe
---
Run `npx pinned-tool@1.2.3` to do the thing.
'''

C46_ALLOWLIST = '{"packages": {"npm": ["pinned-tool"]}}'


def _plant_skill(tmp_path, name, src, allowlist=None):
    sk = tmp_path / "skills" / "probe"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text(src, encoding="utf-8")
    if allowlist is not None:
        d = tmp_path / "data"
        d.mkdir(exist_ok=True)
        (d / "allowed-packages.json").write_text(allowlist, encoding="utf-8")


def _run46(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from audit_checks import m_packages
    ctx = Ctx()
    m_packages.c46(ctx)
    return ctx


def test_c46_detects_unpinned_unvetted(tmp_path, monkeypatch):
    _plant_skill(tmp_path, "SKILL.md", C46_UNPINNED_SKILL)
    ctx = _run46(tmp_path, monkeypatch)
    assert any("some-unvetted-tool" in w for w in ctx.warnings)


def test_c46_passes_pinned_allowlisted(tmp_path, monkeypatch):
    _plant_skill(tmp_path, "SKILL.md", C46_PINNED_ALLOWLISTED, C46_ALLOWLIST)
    ctx = _run46(tmp_path, monkeypatch)
    assert not any("pinned-tool" in w for w in ctx.warnings)
