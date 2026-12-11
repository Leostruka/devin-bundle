"""Validation tests for audit check c31c (free-only live pricing drift).

User decision 2026-12-09: free-only policy with earliest-possible drift
notification. c31c reads the offline probe state written by
scripts/probe-model-pricing.py and must error on drift, warn on stale or
incomplete evidence, and skip cleanly when no probe ever ran.
"""
import datetime
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from audit_checks import m_lifecycle  # noqa: E402


class FakeCtx:
    def __init__(self):
        self.errors = []
        self.warnings = []


def _write_state(tmp_path, state):
    state_dir = tmp_path / ".devin" / "scratch"
    state_dir.mkdir(parents=True)
    (state_dir / "model-pricing-probe.json").write_text(
        json.dumps(state), encoding="utf-8")


def _fresh_ts(days=0):
    stamp = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    return stamp.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_c31c_skips_when_no_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert ctx.errors == []
    assert ctx.warnings == []


def test_c31c_clean_when_fresh_and_free(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_state(tmp_path, {
        "generated_at": _fresh_ts(),
        "verification": "complete",
        "drift": [],
        "pins": {"swe-2-1-max": {"live_status": "free", "drift": False}},
    })
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert ctx.errors == []
    assert ctx.warnings == []


def test_c31c_errors_on_drift(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_state(tmp_path, {
        "generated_at": _fresh_ts(),
        "verification": "complete",
        "drift": ["swe-2-1-max"],
        "pins": {"swe-2-1-max": {"live_status": "paid", "drift": True,
                                 "detail": "262K context, $2 / 1M Input"}},
    })
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert len(ctx.errors) == 1
    assert "swe-2-1-max" in ctx.errors[0]
    assert "free-only policy violated" in ctx.errors[0]
    assert "paid" in ctx.errors[0]


def test_c31c_errors_on_missing_pin_drift(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_state(tmp_path, {
        "generated_at": _fresh_ts(),
        "verification": "complete",
        "drift": ["swe-2-flash-medium"],
        "pins": {"swe-2-flash-medium": {"live_status": "missing", "drift": True}},
    })
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert len(ctx.errors) == 1
    assert "missing" in ctx.errors[0]


def test_c31c_warns_when_stale(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_state(tmp_path, {
        "generated_at": _fresh_ts(days=10),
        "verification": "complete",
        "drift": [],
        "pins": {"swe-2-1-max": {"live_status": "free", "drift": False}},
    })
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert ctx.errors == []
    assert len(ctx.warnings) == 1
    assert "stale" in ctx.warnings[0] or "old" in ctx.warnings[0]


def test_c31c_no_warning_at_five_days(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_state(tmp_path, {
        "generated_at": _fresh_ts(days=5),
        "verification": "complete",
        "drift": [],
        "pins": {"swe-2-1-max": {"live_status": "free", "drift": False}},
    })
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert ctx.errors == []
    assert ctx.warnings == []


def test_c31c_warns_when_incomplete(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write_state(tmp_path, {
        "generated_at": _fresh_ts(),
        "verification": "incomplete",
        "drift": [],
        "pins": {},
    })
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert ctx.errors == []
    assert len(ctx.warnings) == 1
    assert "incomplete" in ctx.warnings[0]


def test_c31c_warns_on_corrupt_state(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    state_dir = tmp_path / ".devin" / "scratch"
    state_dir.mkdir(parents=True)
    (state_dir / "model-pricing-probe.json").write_text("{not json", encoding="utf-8")
    ctx = FakeCtx()
    m_lifecycle.c31c(ctx)
    assert ctx.errors == []
    assert len(ctx.warnings) == 1


def test_registry_records_free_only_user_decision():
    registry = json.loads(
        (ROOT / "data" / "bundle-models.json").read_text(encoding="utf-8-sig"))
    policy = registry.get("cost_policy", {})
    assert policy.get("policy") == "free_only"
    assert policy.get("decided_by") == "user"
    assert policy.get("decided_at") == "2026-12-09"
    assert "probe-model-pricing" in policy.get("early_warning", "")
    assert "never silently continue" in policy.get("on_drift", "")


def test_audit_check_is_wired_into_audit_py():
    src = (ROOT / "audit.py").read_text(encoding="utf-8")
    assert "m_lifecycle.c31c(ctx)" in src
