"""fluid-design thin composition-layer contract."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills" / "fluid-design" / "SKILL.md"


def test_fluid_design_exists_and_stays_thin():
    text = SKILL.read_text(encoding="utf-8")
    assert "name: fluid-design" in text
    assert len(text.encode("utf-8")) < 9000


def test_fluid_design_defines_three_normative_contracts():
    text = SKILL.read_text(encoding="utf-8").lower()
    for needle in (
        "motion semantics", "cosmetic-async", "narrative",
        "constancy, not constant motion", "prefers-reduced-motion",
        "never simulate success", "frontend-design", "impeccable",
    ):
        assert needle in text


def test_fluid_design_has_async_flow_schema_and_user_decision_gate():
    text = SKILL.read_text(encoding="utf-8")
    assert "| flow | logical truth | cosmetic async" in text
    assert "user chooses" in text.lower()
    assert "approval" in text.lower()
