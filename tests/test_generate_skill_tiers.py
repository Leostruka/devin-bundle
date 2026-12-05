"""Mechanical SKILL-TIERS escape-hatch generation contract."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate-skill-tiers.py"


def _fixture(tmp_path):
    (tmp_path / ".devin" / "docs").mkdir(parents=True)
    skills = [
        {"name": "frontend-design", "purpose": "Use when building distinctive UI"},
        {"name": "media-osint", "purpose": "Use when extracting media evidence"},
        {"name": "zz-uncurated", "purpose": "Use when testing fallback coverage"},
    ]
    (tmp_path / "manifest.json").write_text(
        json.dumps({"skills": skills, "skill_count": len(skills)}),
        encoding="utf-8")
    doc = tmp_path / ".devin" / "docs" / "SKILL-TIERS.md"
    doc.write_text(
        "# Skill Tiers\n\n"
        "o índice completo das 1 é `manifest.json`\n\n"
        "Curated `frontend-design` row.\n",
        encoding="utf-8")
    return doc


def _run(cwd, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + list(args), cwd=tmp_path_or(cwd),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)


def tmp_path_or(cwd):
    return str(cwd)


def test_write_generates_only_uncurated_escape_hatch_and_updates_count(tmp_path):
    doc = _fixture(tmp_path)
    proc = _run(tmp_path, "--write")
    assert proc.returncode == 0, proc.stderr + proc.stdout
    text = doc.read_text(encoding="utf-8")
    assert "o índice completo das 3 é" in text
    assert "GENERATED-SKILL-ESCAPE-HATCH:START" in text
    assert "`media-osint`" in text
    assert "`zz-uncurated`" in text
    generated = text.split("GENERATED-SKILL-ESCAPE-HATCH:START", 1)[1]
    assert "`frontend-design`" not in generated


def test_check_detects_stale_then_passes_after_write(tmp_path):
    _fixture(tmp_path)
    proc = _run(tmp_path, "--check")
    assert proc.returncode == 1
    proc = _run(tmp_path, "--write")
    assert proc.returncode == 0
    before = (tmp_path / ".devin" / "docs" / "SKILL-TIERS.md").read_text(encoding="utf-8")
    proc = _run(tmp_path, "--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    proc = _run(tmp_path, "--write")
    after = (tmp_path / ".devin" / "docs" / "SKILL-TIERS.md").read_text(encoding="utf-8")
    assert after == before


def test_real_tiers_cover_high_value_omissions_and_generated_index():
    text = (ROOT / ".devin" / "docs" / "SKILL-TIERS.md").read_text(encoding="utf-8")
    for name in (
        "media-osint", "animation-direction", "frontend-design", "unslop",
        "managed-live-sync-reconcile", "scrape-tools", "fact-check",
        "project-orchestrator", "vercel-react-best-practices",
    ):
        assert f"`{name}`" in text
    assert "GENERATED-SKILL-ESCAPE-HATCH:START" in text
    assert "GENERATED-SKILL-ESCAPE-HATCH:END" in text


def test_generator_is_classified_as_manual_run_script(monkeypatch):
    """The tier generator is intentionally manual; audit must not emit
    recurring hook-reference noise for it."""
    from audit_checks import m_manifest
    from audit_checks._ctx import Ctx
    monkeypatch.chdir(ROOT)
    ctx = Ctx()
    ctx.scripts_referenced = set()
    m_manifest.c8(ctx)
    assert "generate-skill-tiers.py not referenced in hooks.v1.json" not in ctx.warnings
