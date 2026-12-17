"""Always-loaded subagent description budget and routing constraints."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_TOTAL_CHARS = 3900


def _descriptions():
    rows = {}
    for path in sorted((ROOT / "agents").glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
        if match:
            rows[path.stem] = match.group(1).strip()
    return rows


def test_subagent_description_corpus_stays_compact():
    descriptions = _descriptions()
    assert len(descriptions) == 22
    total = sum(len(desc) for desc in descriptions.values())
    assert total <= MAX_TOTAL_CHARS


def test_subagent_descriptions_keep_selection_constraints():
    descriptions = _descriptions()
    assert all(desc.startswith("Use ") for desc in descriptions.values())
    assert all(": " not in desc for desc in descriptions.values())
    red_team = descriptions["red-team-lead"]
    for required in ("authorized", "declared targets",
                     "target/window/ROE", "evidence"):
        assert required in red_team
    for name in ("architect", "researcher", "ux-researcher", "sentinel",
                 "reviewer"):
        assert "Read-only" in descriptions[name]
    for name in ("qa-ci", "scrum-master", "chief-of-staff"):
        assert "Never edits" in descriptions[name]
