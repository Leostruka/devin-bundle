"""Always-loaded skill description budget.

Descriptions are discovery pointers, not operational manuals. The batch
budget pins the measured compression of the historical high-cost outliers;
the per-skill ceiling keeps new manuals from creeping back into every prompt.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_DESCRIPTION_CHARS = 500
HIGH_COST_BATCH = {
    "phi-browser", "obsidian-workflow", "primeagent-reference",
    "adaptive-agenda-calendar-routine-engine", "inference-optimisation",
    "dma", "learn-mode", "brag-slim", "effort-calibration",
    "media-osint", "self-improvement", "gates", "issue-factory",
    "devin-integrate", "context-hygiene",
}
HIGH_COST_BATCH_MAX_CHARS = 3600
HIGH_COST_BATCH_2 = {
    "security-audit-cf", "agent-eval", "image-forensics", "computer-use",
    "project-orchestrator", "memory-management", "youtube-fetcher",
    "git-github-adaptive-engineering", "social-midia",
    "observability-quality", "operate-blender", "wireless-probe",
    "testing", "humanizer", "memory-hygiene",
}
HIGH_COST_BATCH_2_MAX_CHARS = 3600
HIGH_COST_BATCH_3 = {
    "devin-config", "research", "shorts-factory", "edge-coverage",
    "cu-realtime", "powershell-safe", "creative-engineering",
    "fluid-design", "forensic-debugging", "red-team", "skill-docs",
    "scan", "re-binary", "dead-wire", "binary-triage",
}
HIGH_COST_BATCH_3_MAX_CHARS = 2900
HIGH_COST_BATCH_4 = {
    "phi-browser", "animation-direction", "mcp-governance", "fact-check",
    "project-bootstrap", "montador-de-ideias", "shell-safe", "retro",
    "pre-publish-abuse-review", "playbook", "planning", "deep-mode",
    "data-analyst", "ai-tools", "knowledge-modeling",
}
HIGH_COST_BATCH_4_MAX_CHARS = 2900
HIGH_COST_BATCH_5 = {
    "ask-bundle", "ai3d-gen", "web-probe", "context-window-hygiene",
    "brag", "device-repurpose", "project-memory", "agentic-rag",
    "camera-blocking", "mobile-probe", "vercel-react-best-practices",
    "system-control", "intake", "net-probe", "github-actions",
}
HIGH_COST_BATCH_5_MAX_CHARS = 2900
HIGH_COST_BATCH_6 = {
    "ascii-art", "code-review", "council", "debugging", "e2e-testing",
    "execution", "firmware-probe", "laya-orchestrator",
    "managed-live-sync-reconcile", "mcp-context-audit",
    "mcp-lazy-enablement", "pr", "rag",
    "thermo-nuclear-code-quality-review", "thermo-nuclear-review",
}
HIGH_COST_BATCH_6_MAX_CHARS = 2900

HIGH_COST_BATCH_7 = {
    "memory-hygiene", "security-audit-cf", "testing",
    "obsidian-workflow", "learn-mode", "dma", "humanizer",
    "drift-report", "memory-management", "inference-optimisation",
    "hyperframes", "cli-compatibility-alignment", "context-folding",
    "ai-coding-dictionary", "social-midia",
}
HIGH_COST_BATCH_7_MAX_CHARS = 3200


HIGH_COST_BATCH_8 = {
    "mesh-utils", "roteiro", "autonomous-gates", "security", "ghidra",
    "media-osint", "issue-factory", "webhooks", "architecture",
    "observability-quality", "implement-laya", "lgpd-questionnaire",
    "frontend-design", "self-improvement", "project-orchestrator",
}
HIGH_COST_BATCH_8_MAX_CHARS = 2900


HIGH_COST_BATCH_9 = {
    "montador-de-ideias", "context-hygiene", "agent-reach",
    "skill-discovery", "operate-blender", "tts", "setup-pre-commit",
    "operate-godot", "edge-cases", "writing-skills", "social-midia",
    "api-spec", "image-forensics", "pr-review", "inference-optimisation",
}
HIGH_COST_BATCH_9_MAX_CHARS = 2500


HIGH_COST_BATCH_10 = {
    "learn-mode", "jira", "youtube-fetcher", "career-ops", "devin-config",
    "dma", "gates", "hyperframes", "managed-live-sync-reconcile",
    "saas-replacer", "ai-coding-dictionary", "prompt-compiler", "red-team",
    "testing", "cli-compatibility-alignment",
}
HIGH_COST_BATCH_10_MAX_CHARS = 2500


def _descriptions():
    rows = {}
    for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        match = re.search(
            r"^description:\s*(.+?)(?:\n[a-z]|\n---)", text,
            re.MULTILINE | re.DOTALL)
        if match:
            rows[path.parent.name] = " ".join(match.group(1).split())
    return rows


def test_each_skill_description_fits_discovery_budget():
    oversized = {
        name: len(desc) for name, desc in _descriptions().items()
        if len(desc) > MAX_DESCRIPTION_CHARS}
    assert oversized == {}


def test_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH)
    assert total <= HIGH_COST_BATCH_MAX_CHARS


def test_second_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_2 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_2)
    assert total <= HIGH_COST_BATCH_2_MAX_CHARS


def test_third_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_3 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_3)
    assert total <= HIGH_COST_BATCH_3_MAX_CHARS


def test_fourth_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_4 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_4)
    assert total <= HIGH_COST_BATCH_4_MAX_CHARS


def test_fifth_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_5 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_5)
    assert total <= HIGH_COST_BATCH_5_MAX_CHARS


def test_sixth_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_6 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_6)
    assert total <= HIGH_COST_BATCH_6_MAX_CHARS


def test_seventh_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_7 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_7)
    assert total <= HIGH_COST_BATCH_7_MAX_CHARS


def test_eighth_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_8 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_8)
    assert total <= HIGH_COST_BATCH_8_MAX_CHARS


def test_ninth_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_9 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_9)
    assert total <= HIGH_COST_BATCH_9_MAX_CHARS


def test_tenth_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_10 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_10)
    assert total <= HIGH_COST_BATCH_10_MAX_CHARS


HIGH_COST_BATCH_11 = {
    "humanizer", "shell-safe", "wireless-probe", "computer-use",
    "self-improvement", "planning-pipeline", "issue-factory",
    "review-cadence", "unlazy", "ascii-art", "drift-report",
    "scrape-tools", "dead-wire", "execution", "scan",
}
HIGH_COST_BATCH_11_MAX_CHARS = 2400


def test_eleventh_high_cost_description_batch_stays_compact():
    descriptions = _descriptions()
    missing = sorted(HIGH_COST_BATCH_11 - set(descriptions))
    assert missing == []
    total = sum(len(descriptions[name]) for name in HIGH_COST_BATCH_11)
    assert total <= HIGH_COST_BATCH_11_MAX_CHARS
