"""Operational preflight metadata contract for skills."""
import importlib.util
import io
import json
import os
import subprocess
import sys
from unittest.mock import patch

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
VALIDATOR_PATH = os.path.join(ROOT, "scripts", "validate-skill-format.py")
PICKER_PATH = os.path.join(ROOT, "scripts", "skill-picker.py")


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validator = _load_module("skill_format_preflight", VALIDATOR_PATH)
picker = _load_module("skill_picker_preflight", PICKER_PATH)


def _write_skill(tmp_path, name, frontmatter_extra=""):
    skill_dir = tmp_path / "skills" / name
    skill_dir.mkdir(parents=True)
    path = skill_dir / "SKILL.md"
    path.write_text(
        "---\n"
        f"name: {name}\n"
        "description: Use when testing operational metadata.\n"
        f"{frontmatter_extra}"
        "---\n\n"
        "# Probe\n\n"
        "This body is intentionally long enough to satisfy the minimum "
        "content check used by the skill format validator.\n",
        encoding="utf-8")
    return path


VALID_PREFLIGHT = """preflight:
  platforms:
    - windows
  runtime_deps:
    - ffmpeg
  cache_mb: 250
  network: API-key-free
  token_cost:
    level: heavy
    why: reads large media transcripts
  scope_limits:
    - credential-free sources only
"""


def test_valid_preflight_block_passes(tmp_path):
    path = _write_skill(tmp_path, "valid-probe", VALID_PREFLIGHT)
    score, issues = validator.validate_skill(str(path))
    assert score == 100
    assert issues == []


@pytest.mark.parametrize("block,expected", [
    ("preflight: true\n", "preflight must be a mapping"),
    ("preflight:\n  network: sometimes\n", "preflight.network"),
    ("preflight:\n  cache_mb: -1\n", "preflight.cache_mb"),
    ("preflight:\n  cache_mb: .nan\n", "preflight.cache_mb must be finite"),
    ("preflight:\n  cache_mb: .inf\n", "preflight.cache_mb must be finite"),
    ("preflight:\n  cache_mb: large\n", "preflight.cache_mb"),
    ("preflight:\n  platforms: windows\n", "preflight.platforms"),
    ("preflight:\n  token_cost:\n    level: heavy\n", "token_cost.why"),
    ("preflight:\n  token_cost: heavy\n", "token_cost must be a mapping"),
    ("preflight:\n  surprise: value\n", "not a supported preflight field"),
])
def test_malformed_preflight_blocks_fail_validation(tmp_path, block, expected):
    path = _write_skill(tmp_path, "bad-probe", block)
    score, issues = validator.validate_skill(str(path))
    assert score < 60
    assert any("preflight" in issue for issue in issues)
    assert any(expected in issue for issue in issues)


def test_absent_preflight_is_warning_not_failure(tmp_path):
    path = _write_skill(tmp_path, "plain-probe")
    score, issues = validator.validate_skill(str(path))
    assert score >= 60
    assert any("warning: no optional 'preflight' block" in issue
               for issue in issues)

    result = subprocess.run(
        [sys.executable, VALIDATOR_PATH, str(tmp_path / "skills")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)
    assert result.returncode == 0
    assert "[WARN] plain-probe" in result.stderr
    assert "Failing: 0" in result.stderr


def test_malformed_preflight_cli_exits_nonzero(tmp_path):
    _write_skill(tmp_path, "bad-cli-probe",
                 "preflight:\n  network: sometimes\n")
    result = subprocess.run(
        [sys.executable, VALIDATOR_PATH, str(tmp_path / "skills")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)
    assert result.returncode == 1
    assert "[FAIL] bad-cli-probe" in result.stderr
    assert "preflight.network" in result.stderr


def test_unknown_top_level_frontmatter_keys_remain_tolerated(tmp_path):
    extra = """version: 1.0
x_probe_key:
  nested: yes
""" + VALID_PREFLIGHT
    path = _write_skill(tmp_path, "tolerant-probe", extra)
    score, issues = validator.validate_skill(str(path))
    assert score == 100
    assert issues == []


def test_backfilled_dependency_bearing_skills_validate_cleanly():
    for name in ("ai3d-gen", "inference-optimisation", "computer-use",
                 "media-osint", "agent-reach"):
        path = os.path.join(ROOT, "skills", name, "SKILL.md")
        score, issues = validator.validate_skill(path)
        assert score == 100, (name, issues)
        assert issues == [], (name, issues)


def test_preflight_spec_is_documented_for_authors():
    mechanics = os.path.join(
        ROOT, "skills", "writing-skills", "reference", "SKILL-MECHANICS.md")
    writing = os.path.join(ROOT, "skills", "writing-skills", "SKILL.md")
    with open(mechanics, encoding="utf-8") as fh:
        mechanics_text = fh.read()
    with open(writing, encoding="utf-8") as fh:
        writing_text = fh.read()
    assert "## Operational preflight metadata" in mechanics_text
    assert "cache_mb >= 100" in mechanics_text
    assert "token_cost.level: heavy" in mechanics_text
    assert "Operational `preflight` disclosed" in writing_text


def test_zero_dependency_preflight_subset_parser_accepts_canonical_block():
    preflight_text = validator._preflight_yaml_text(
        "name: probe\n" + VALID_PREFLIGHT)
    parsed = validator._mini_yaml_load(preflight_text)
    assert parsed["cache_mb"] == 250
    assert parsed["token_cost"] == {
        "level": "heavy", "why": "reads large media transcripts"}
    assert validator.validate_preflight_value(parsed) == []


def test_preflight_tag_parser_covers_cost_and_platform():
    tags = picker.preflight_tags_from_frontmatter(
        "name: probe\n" + VALID_PREFLIGHT)
    assert tags == ["[win-only]", "[heavy-cache]", "[heavy-tokens]"]


def test_preflight_tag_parser_marks_multi_platform_restriction():
    block = VALID_PREFLIGHT.replace(
        "platforms:\n    - windows", "platforms: [linux, macos]")
    tags = picker.preflight_tags_from_frontmatter("name: probe\n" + block)
    assert "[platform-restricted]" in tags


def test_preflight_tag_parser_accepts_flow_and_same_indent_lists():
    flow = """name: probe
preflight: {platforms: [windows], cache_mb: 250, token_cost: {level: heavy, why: large reads}}
"""
    assert picker.preflight_tags_from_frontmatter(flow) == [
        "[win-only]", "[heavy-cache]", "[heavy-tokens]"]
    same_indent = """name: probe
preflight:
  platforms:
  - windows
  cache_mb: 250
"""
    assert picker.preflight_tags_from_frontmatter(same_indent) == [
        "[win-only]", "[heavy-cache]"]


def test_preflight_tag_parser_ignores_light_unrestricted_blocks():
    tags = picker.preflight_tags_from_frontmatter("""name: probe
preflight:
  platforms: [windows, linux, macos]
  cache_mb: 99
  token_cost:
    level: moderate
    why: several medium artifact reads
""")
    assert tags == []


def _write_picker_fixture(tmp_path, name, purpose, preflight):
    skill_dir = tmp_path / "skills" / name
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        f"name: {name}\n"
        f"description: {purpose}\n"
        f"{preflight}"
        "---\n\n# Fixture\n\nEnough fixture body for the picker test.\n",
        encoding="utf-8")
    (tmp_path / "manifest.json").write_text(
        json.dumps({"skills": [{"name": name, "purpose": purpose}]}),
        encoding="utf-8")


def _run_picker(tmp_path, monkeypatch, prompt):
    monkeypatch.setenv("DEVIN_PROJECT_DIR", str(tmp_path))
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: str(tmp_path / "nohome"))
    out = io.StringIO()
    payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt,
               "session_id": "preflight-test"}
    with patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
            patch.object(sys, "stdout", out), \
            pytest.raises(SystemExit) as exc:
        picker.main()
    assert exc.value.code == 0
    return out.getvalue()


def test_skillpicker_hint_includes_preflight_tags(tmp_path, monkeypatch):
    purpose = "Use when extracting media evidence"
    _write_picker_fixture(tmp_path, "media-probe", purpose, VALID_PREFLIGHT)
    out = _run_picker(tmp_path, monkeypatch, "extracting media evidence")
    assert out.strip(), "expected a skill hint payload"
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "media-probe [win-only] [heavy-cache] [heavy-tokens]" in context


def test_skillpicker_hint_omits_tags_without_preflight(tmp_path, monkeypatch):
    purpose = "Use when extracting media evidence"
    _write_picker_fixture(tmp_path, "media-probe", purpose, "")
    out = _run_picker(tmp_path, monkeypatch, "extracting media evidence")
    assert out.strip(), "expected a skill hint payload"
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "media-probe" in context
    assert "[heavy-cache]" not in context
    assert "[platform-restricted]" not in context

def test_fallback_parser_parity_without_pyyaml(tmp_path, monkeypatch):
    """CI runs without PyYAML: the zero-dependency fallback parser must reach
    the same verdicts as the PyYAML path for malformed and valid blocks."""
    import sys as _sys
    monkeypatch.setitem(_sys.modules, "yaml", None)
    nl = chr(10)
    cases = [
        ("preflight: true" + nl, "preflight must be a mapping"),
        ("preflight:" + nl + "  network: sometimes" + nl, "preflight.network"),
        ("preflight:" + nl + "  cache_mb: large" + nl, "preflight.cache_mb"),
        ("preflight:" + nl + "  cache_mb: .nan" + nl,
         "preflight.cache_mb must be finite"),
        ("preflight:" + nl + "  cache_mb: .inf" + nl,
         "preflight.cache_mb must be finite"),
        ("preflight:" + nl + "  surprise: value" + nl,
         "not a supported preflight field"),
    ]
    for idx, (block, expected) in enumerate(cases):
        path = _write_skill(tmp_path, "fb-" + str(idx), block)
        score, issues = validator.validate_skill(str(path))
        assert any(expected in issue for issue in issues), (block, issues)
    good = _write_skill(tmp_path, "fb-valid",
                        "preflight:" + nl + "  network: none" + nl
                        + "  cache_mb: 100" + nl)
    score, issues = validator.validate_skill(str(good))
    assert not any("preflight" in issue and "warning" not in issue
                   for issue in issues), issues

