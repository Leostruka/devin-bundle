"""Model pins cited in dispatching-parallel-agents must match agents/ frontmatter.

Drift evidence: the 2026-11-25 SWE-2.1 migration (bbcdaeca) moved
implementer/debugger to swe-2-1-high in agents/*.md but the routing tables in
skills/dispatching-parallel-agents/SKILL.md kept swe-2-flash-high, misleading
cost/latency routing decisions for weeks. Mechanical parity guard.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "dispatching-parallel-agents" / "SKILL.md"


def _profile_models():
    pins = {}
    for path in sorted((ROOT / "agents").glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"^model:\s*(\S+)\s*$", text, re.MULTILINE)
        if match:
            pins[path.stem] = match.group(1)
    return pins


def test_skill_doc_model_pins_match_profiles():
    pins = _profile_models()
    assert len(pins) >= 20
    lines = SKILL.read_text(encoding="utf-8", errors="replace").splitlines()
    checked = 0
    for lineno, line in enumerate(lines, start=1):
        for stem, model in pins.items():
            if f"`{stem}`" not in line:
                continue
            cited = re.findall(r"`(swe-2[\w.-]*)`", line)
            for token in cited:
                assert token == model, (
                    f"line {lineno}: doc cites `{stem}` with `{token}` "
                    f"but agents/{stem}.md pins `{model}`"
                )
                checked += 1
    assert checked >= 5, f"guard vacuous: only {checked} pin citations checked"
