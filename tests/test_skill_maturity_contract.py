"""Skill maturity contract for manifest-driven discovery.

The picker consumes optional manifest ``maturity`` metadata without making
missing metadata a failure mode: absent/invalid values are unrated and rank
like ``standard``. Deprecated skills are discovery artifacts only and are
never suggested for new use.
"""
import importlib.util
import io
import json
import os
import sys
from unittest.mock import patch

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
PICKER_PATH = os.path.join(ROOT, "scripts", "skill-picker.py")


def _load_picker():
    spec = importlib.util.spec_from_file_location("skill_picker_maturity",
                                                  PICKER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


picker = _load_picker()


def _write_manifest(tmp_path, skills):
    (tmp_path / "manifest.json").write_text(
        json.dumps({"skills": skills}), encoding="utf-8")


def _run_picker(tmp_path, monkeypatch, prompt, skills):
    _write_manifest(tmp_path, skills)
    monkeypatch.setenv("DEVIN_PROJECT_DIR", str(tmp_path))
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(os.path, "expanduser",
                        lambda p: str(tmp_path / "nohome"))
    out = io.StringIO()
    payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt,
               "session_id": "maturity-test"}
    with patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
            patch.object(sys, "stdout", out), \
            pytest.raises(SystemExit) as exc:
        picker.main()
    assert exc.value.code == 0
    return out.getvalue()


def _context(out):
    assert out.strip(), "expected a skill hint payload"
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


def _maturity_fixture():
    return [
        {"name": "core-tool", "purpose": "Use when migrating data",
         "maturity": "core"},
        {"name": "standard-tool", "purpose": "Use when migrating data",
         "maturity": "standard"},
        {"name": "experimental-tool", "purpose": "Use when migrating data",
         "maturity": "experimental"},
        {"name": "deprecated-tool", "purpose": "Use when migrating data",
         "maturity": "deprecated"},
    ]


def test_each_maturity_level_scoring_and_legacy_tuple_shape():
    hits = picker.pick_skills("migrating data", _maturity_fixture())
    assert all(isinstance(hit, tuple) and len(hit) == 2 for hit in hits)
    names = [name for name, _score in hits]
    assert "deprecated-tool" not in names
    assert names.index("core-tool") < names.index("experimental-tool")
    assert names.index("standard-tool") < names.index("experimental-tool")


def test_hints_label_declared_non_core_maturity(tmp_path, monkeypatch):
    out = _run_picker(tmp_path, monkeypatch, "migrating data",
                      _maturity_fixture())
    ctx = _context(out)
    assert "core-tool" in ctx
    assert "core-tool [" not in ctx
    assert "standard-tool [standard]" in ctx
    assert "experimental-tool [experimental]" in ctx
    assert "deprecated-tool" not in ctx


def test_equal_score_maintained_outranks_experimental():
    skills = [
        {"name": "aaa-experimental", "purpose": "Use when reviewing code",
         "maturity": "experimental"},
        {"name": "zzz-maintained", "purpose": "Use when reviewing code",
         "maturity": "standard"},
    ]
    names = [name for name, _score in picker.pick_skills("reviewing code",
                                                         skills)]
    assert names == ["zzz-maintained", "aaa-experimental"]


def test_experimental_can_still_outrank_lower_scoring_maintained():
    skills = [
        {"name": "review-helper", "purpose": "Use when reviewing code",
         "maturity": "experimental"},
        {"name": "zzz-other", "purpose": "Use when reviewing",
         "maturity": "core"},
    ]
    names = [name for name, _score in picker.pick_skills("reviewing code",
                                                         skills)]
    assert names[0] == "review-helper"


def test_deprecated_exact_match_is_never_suggested(tmp_path, monkeypatch):
    skills = [
        {"name": "old-deploy", "purpose": "Use when deploying services",
         "maturity": "deprecated"},
    ]
    out = _run_picker(tmp_path, monkeypatch, "deploying services", skills)
    assert out.strip() == ""


def test_missing_maturity_defaults_to_unrated_maintained(tmp_path, monkeypatch):
    skills = [
        {"name": "aaa-experimental", "purpose": "Use when reviewing code",
         "maturity": "experimental"},
        {"name": "zzz-unrated", "purpose": "Use when reviewing code"},
    ]
    hits = picker.pick_skills("reviewing code", skills)
    assert [name for name, _score in hits] == [
        "zzz-unrated", "aaa-experimental"]

    out = _run_picker(tmp_path, monkeypatch, "reviewing code", skills)
    ctx = _context(out)
    assert "zzz-unrated, aaa-experimental [experimental]" in ctx
    assert "zzz-unrated [" not in ctx


def test_invalid_maturity_fails_open_as_unrated_maintained():
    skills = [
        {"name": "aaa-experimental", "purpose": "Use when reviewing code",
         "maturity": "experimental"},
        {"name": "zzz-invalid", "purpose": "Use when reviewing code",
         "maturity": "stable"},
    ]
    names = [name for name, _score in picker.pick_skills("reviewing code",
                                                         skills)]
    assert names == ["zzz-invalid", "aaa-experimental"]


def test_writing_skills_defines_maturity_promotion_rules():
    path = os.path.join(ROOT, "skills", "writing-skills", "SKILL.md")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    assert "## Maturity lifecycle" in text
    assert "`experimental` → `standard`" in text
    assert "`standard` → `core`" in text
    assert "maintenance owner" in text
    assert "inspection cadence" in text
    assert "not for new use" in text
    assert "explicit user invocation is never blocked" in text


def test_seed_proposal_is_machine_readable_and_conservative():
    path = os.path.join(ROOT, ".devin", "scratch",
                        "skill-maturity-seed.json")
    with open(path, encoding="utf-8") as fh:
        seed = json.load(fh)
    assert seed["controller_manifest_change"]["property_schema"]["enum"] == [
        "core", "standard", "experimental", "deprecated"]
    assert seed["seed_policy"]["unseeded_existing_skills"] == "standard"
    assert seed["seed_policy"]["mass_classification"] is False
    assert 5 <= len(seed["seeds"]) <= 12
    assert {"writing-skills", "debugging"} <= set(seed["seeds"])
    assert all(entry["maturity"] == "core"
               for entry in seed["seeds"].values())
    assert all(entry["rationale"] for entry in seed["seeds"].values())
