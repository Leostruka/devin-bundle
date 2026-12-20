"""montador-de-ideias Phase 5 must carry the numeric-claims sweep gate.

Evidence: the 2026-12-20 visual-cited dossier shipped a mis-synthesis
("compressao em janelas de 42k") conflating two video strategies. Path/hash/
placeholder gates all passed; only a manual content-level numeric audit
caught it. The sweep is now a mandatory Phase 5 verification step.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "montador-de-ideias" / "SKILL.md"


def test_phase5_requires_numeric_claims_sweep():
    text = SKILL.read_text(encoding="utf-8", errors="replace")
    assert re.search(r"numeric[- ]claims sweep", text, re.IGNORECASE), (
        "montador-de-ideias SKILL.md lacks the numeric-claims sweep gate"
    )


def test_gate_specifies_per_claim_source_verification():
    text = SKILL.read_text(encoding="utf-8", errors="replace").lower()
    idx = text.find("numeric-claims sweep")
    assert idx != -1
    window = text[idx: idx + 1200]
    assert "verify" in window or "verificar" in window
    assert "source" in window or "fonte" in window


def test_gate_forbids_delivery_with_unverified_numeric_claims():
    text = SKILL.read_text(encoding="utf-8", errors="replace").lower()
    idx = text.find("numeric-claims sweep")
    assert idx != -1
    window = text[idx: idx + 1500]
    assert re.search(r"must not deliver|nao entreg|block|unverified", window), (
        "gate must forbid delivery while numeric claims remain unverified"
    )
