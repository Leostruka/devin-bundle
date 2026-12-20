"""Documentation/implementation contract for reviewer-required extraction fixes."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "media-osint" / "SKILL.md"
CLI = ROOT / "extensions" / "media-tools" / "media_osint.py"
STAGES = ROOT / "extensions" / "media-tools" / "media_osint_stages.py"


def test_canonical_sequence_has_captions_and_post_reasr_audit():
    text = SKILL.read_text(encoding="utf-8")
    canonical = text.split("### 0. Canonical deterministic CLI", 1)[1]
    sequence = canonical.split("```bash", 1)[1].split("```", 1)[0]
    commands = [line for line in sequence.splitlines() if "media_osint.py" in line]
    names = [line.split("media_osint.py", 1)[1].strip().split()[0] for line in commands]
    assert names == [
        "prepare", "download", "inventory", "captions", "frames", "asr",
        "language-audit", "reasr", "language-audit", "coverage",
    ]


def test_skill_documents_bounded_frames_and_cli_override():
    skill = SKILL.read_text(encoding="utf-8")
    cli = CLI.read_text(encoding="utf-8")
    stages = STAGES.read_text(encoding="utf-8")
    assert "--max-pages" in skill and "40" in skill
    assert "pages_uncapped" in skill and "pages_capped" in skill
    assert '"--max-pages"' in cli and "default=40" in cli
    assert "DEFAULT_MAX_PAGES = 40" in stages


def test_skill_source_scope_matches_supported_parsers():
    skill = SKILL.read_text(encoding="utf-8")
    stages = STAGES.read_text(encoding="utf-8")
    assert "TikTok, podcasts" in skill
    assert "unsupported explicit failures" in skill
    assert "tiktok" not in stages.lower()


def test_skill_documents_captions_no_network_and_original_track_contract():
    skill = SKILL.read_text(encoding="utf-8")
    assert "performs no network access" in skill
    assert "captions-report.json" in skill
    assert "captions: none" in skill
    assert "Original-track preference" in skill
    assert "automatic `-orig` matching that language" in skill
    assert "manual track matching the" in skill


def test_skill_documents_progressive_coverage_detail():
    skill = SKILL.read_text(encoding="utf-8")
    cli = CLI.read_text(encoding="utf-8")
    assert "coverage` stdout defaults to a brief envelope" in skill
    assert "coverage-report.json" in skill
    assert "--detail compact" in skill and "--detail full" in skill
    assert '"--detail"' in cli
    assert 'choices=("brief", "compact", "full")' in cli


def test_skill_documents_raw_id_namespace_residual_gap():
    skill = SKILL.read_text(encoding="utf-8")
    assert "Raw-ID namespace boundary" in skill
    assert "Remaining gap" in skill
    assert "fresh cache" in skill


def test_skill_fanout_requires_write_capable_incremental_persistence():
    """2026-12-20 evidence: completion-notification truncation (~21.5k chars)
    destroyed two card payloads irrecoverably, and rate-limit death wiped
    three agents' unpersisted work. The fan-out contract must require
    write-capable profiles persisting each card before starting the next."""
    skill = SKILL.read_text(encoding="utf-8")
    fanout = skill.split("### 5. Source cards", 1)[1].split("### 6.", 1)[0]
    assert "implementer" in fanout
    assert "write" in fanout and "immediately" in fanout.lower()
    assert "truncat" in fanout.lower()
