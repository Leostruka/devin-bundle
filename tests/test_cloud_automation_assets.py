"""Contract tests for the cloud autonomy pilot artifacts."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def _text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_blueprint_uses_documented_sections_and_no_secret_material():
    text = _text(".devin/blueprint.yaml")
    for required in ("runs-on: default", "initialize:", "maintenance:", "knowledge:"):
        assert required in text
    for forbidden in ("system_dependencies:", "setup_commands:", "secrets:"):
        assert forbidden not in text
    assert "github.com/actions/setup-python@v5" in text
    assert "github.com/actions/setup-node@v4" in text
    assert "python -m pytest tests -q -n auto --dist loadfile" in text
    assert "python -m pip install -r extensions/code-graph/requirements.txt" in text
    assert "Stage bundle live home for export validation" in text
    assert "hooks.v1.json" in text
    assert "test -d \"$devin_home/scripts\"" in text
    assert "${XDG_CACHE_HOME:-$HOME/.cache}/devin-bundle-live" in text
    assert "DEVIN_HOME=\"$devin_home\" bash export.sh --dry-run" in text
    assert "python audit.py" in text
    assert "credentials.toml" not in text
    assert not re.search(r"cog_[A-Za-z0-9_-]{8,}|PRIVATE KEY|github_pat_", text)


def test_cloud_skill_has_strict_cloud_bounded_contract():
    text = _text(".agents/skills/cloud-self-improvement/SKILL.md")
    assert text.startswith("---\n")
    assert "name: cloud-self-improvement" in text
    assert "description: Use when running one bounded daily discovery" in text
    assert 'triggers: ["user"]' in text
    assert "MODE: cloud-daily-bounded" in text
    assert "BLOCKED: wrong repository" in text
    assert "SKIP: automation PR already open" in text
    assert "tests/held-out/" in text
    assert "bounded discovery scan" in text
    assert "scripts/github_webflow_commit.py" in text
    assert "gh auth status" in text
    assert "executable file modes" in text
    assert "createCommitOnBranch" in text
    assert "every edited source file plus the session" in text
    assert "STATUS: OK|SKIP|BLOCKED|FAILED" in text
    assert "\u2014" not in text
    assert "\u2013" not in text


def test_continuous_improvement_declares_bounded_cloud_exception():
    text = _text("skills/continuous-improvement/SKILL.md")
    assert "cloud-daily-bounded" in text
    assert ".agents/skills/cloud-self-improvement/SKILL.md" in text
    assert "push direto em `main`, merge e auto-merge" in text


def test_automation_payload_has_cost_limits_repo_token_and_skill_token():
    payload = json.loads(_text(".devin/cloud/daily-self-improvement.automation.json"))
    assert payload["name"] == "devin-bundle daily self-improvement pilot"
    assert payload["enabled"] is False
    assert payload["run_as"] == {"type": "organization"}
    trigger = payload["triggers"][0]
    assert trigger["event_type"] == "schedule:recurring"
    condition = trigger["conditions"]["any"][0]["all"][0]
    assert condition == {
        "field": "rrule",
        "operator": "recurrence",
        "value": "FREQ=DAILY;BYHOUR=12;BYMINUTE=0"}
    action = payload["actions"][0]
    assert action["type"] == "start_session"
    assert set(action) == {"type", "prompt", "session"}
    assert set(action["session"]) == {"tags"}
    assert "@{Leostruka/devin-bundle}" in action["prompt"]
    assert "@skills:cloud-self-improvement" in action["prompt"]
    assert "MODE: cloud-daily-bounded" in action["prompt"]
    assert action["session"]["tags"] == ["cloud-self-improvement", "devin-bundle"]
    assert set(payload) == {
        "name", "run_as", "enabled", "triggers", "actions", "limits",
        "concurrency", "session_settings", "metadata"}
    assert payload["limits"]["max_acu_limit"] == 5
    assert payload["limits"]["invocations"] == {
        "max_per_window": 1, "window_seconds": 86400}
    assert payload["concurrency"] == {
        "max_concurrent_runs": 1, "max_queue_depth": 0}
    assert payload["session_settings"]["devin_mode"] == "normal"
    assert "llm_check" not in payload
    assert payload["metadata"]["pilot"] == "true"
    for channel in (payload.get("notifications") or {}).values():
        assert set(channel.get("events") or ()) <= {
            "start_success", "end_success", "failed"}
    assert "secret" not in json.dumps(payload).lower()
    assert "cog_" not in json.dumps(payload)


def test_cloud_pilot_runbook_has_required_operational_gates():
    text = _text(".devin/docs/CLOUD-PILOT-RUNBOOK.md")
    for required in (
        "Stage 1: blueprint sync and build",
        "Run now",
        "Per-session ACU cap: 5",
        "REPO_VERIFIED: yes",
        "PATCH `{\"enabled\": false}`",
        "Do not print or persist `$DEVIN_API_KEY`",
    ):
        assert required in text


def test_local_cloud_evidence_files_exist_without_secret_shapes():
    for rel in (
        ".devin/research/cloud-autonomy-20261227/cli-drs-probe.json",
        ".devin/research/cloud-autonomy-20261227/drs-blueprint-list.json",
        ".devin/research/cloud-autonomy-20261227/wrong-workspace-gh-probe.json",
    ):
        text = _text(rel)
        assert not re.search(r"cog_[A-Za-z0-9_-]{8,}|PRIVATE KEY|github_pat_", text)


def test_cloud_docs_carry_validation_headers_and_current_drs_truth():
    for path in (
        ".devin/docs/DEVIN-CLOUD-CAPABILITIES.md",
        ".devin/docs/CLOUD-AUTONOMY-WORKFLOW.md",
        ".devin/docs/DRS-BLUEPRINT-SPEC.md",
        ".devin/docs/CLOUD-PILOT-RUNBOOK.md",
    ):
        text = _text(path)
        lines = text.splitlines()
        assert any(line.startswith("validated_by:") for line in lines[:5])
    spec = _text(".devin/docs/DRS-BLUEPRINT-SPEC.md")
    assert "platform-blocked" not in spec
    assert "system_dependencies" not in spec.split("must not be used", 1)[-1]
    assert ".devin/blueprint.yaml" in spec
    workflow = _text(".devin/docs/CLOUD-AUTONOMY-WORKFLOW.md")
    assert "createCommitOnBranch" in workflow or "GitHub API commit creation" in workflow


def test_cloud_assets_do_not_use_em_or_en_dash():
    for path in (
        ".devin/blueprint.yaml",
        ".agents/skills/cloud-self-improvement/SKILL.md",
        ".devin/cloud/daily-self-improvement.automation.json",
        ".devin/docs/DEVIN-CLOUD-CAPABILITIES.md",
        ".devin/docs/CLOUD-AUTONOMY-WORKFLOW.md",
        ".devin/docs/DRS-BLUEPRINT-SPEC.md",
        ".devin/docs/CLOUD-PILOT-RUNBOOK.md",
    ):
        text = _text(path)
        assert "\u2014" not in text, path
        assert "\u2013" not in text, path
