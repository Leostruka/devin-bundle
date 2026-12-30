"""Contract tests for multi-agent lane policy and role skills."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def _policy():
    return json.loads(_text(".devin/cloud/agent-policy.json"))


def test_policy_has_label_tier_merge_and_oracle_contract():
    policy = _policy()
    assert policy["version"] == 1
    assert policy["repository"] == "Leostruka/devin-bundle"
    assert policy["trust"]["public_repo"] is True
    assert policy["trust"]["operational_boundary"] == "labels"
    assert policy["trust"]["label_prefix"] == "agent:"
    assert policy["trust"]["branch_prefix"] == "improvement/agent-"
    labels = policy["labels"]
    for key in (
        "intake", "candidate", "ready", "in_progress", "review_needed",
        "changes_requested", "review_pass", "blocked", "human_review",
        "freeze", "merged",
    ):
        assert labels[key].startswith("agent:")
    assert labels["tiers"] == ["agent:tier0", "agent:tier1", "agent:tier2"]
    assert policy["tiers"]["agent:tier0"]["auto_merge"] is True
    assert policy["tiers"]["agent:tier1"]["auto_merge"] is True
    assert policy["tiers"]["agent:tier2"]["auto_merge"] is False
    merge = policy["merge"]
    assert merge["method"] == "squash"
    assert merge["delete_branch"] is True
    assert merge["allowed_tiers"] == ["agent:tier0", "agent:tier1"]
    assert merge["required_labels"] == ["agent:review-pass"]
    assert merge["required_checks"] == ["ci"]
    assert merge["max_files"] == 5
    assert merge["max_changed_lines"] == 250
    assert merge["max_review_rounds"] == 2
    assert merge["max_commits"] == 5
    assert merge["trusted_actor_associations"] == ["OWNER", "MEMBER", "COLLABORATOR"]
    for path in (
        "config.json", "hooks.v1.json", "install.ps1", "install.sh",
        "export.ps1", "export.sh", "audit.py",
        "scripts/github_webflow_commit.py", "scripts/agent_pipeline_preflight.py",
        "scripts/agent_pipeline_controller.py", "scripts/agent_pipeline_supervisor.py",
        "scripts/agent_merge_policy.py", "scripts/agent_merge_execute.py",
    ):
        assert path in merge["forbidden_exact_paths"]
    for path in (".dockerignore", ".gitattributes", ".gitignore",
                 "pytest.ini", "scripts/pre-exec-guard.py",
                 "scripts/validate-tool-args.py"):
        assert path in merge["forbidden_exact_paths"]
    for prefix in (
        ".github/", "tests/held-out/", "audit_checks/", "agents/",
        ".agents/skills/", "skills/", ".devin/adr/", ".devin/cloud/",
        "extensions/computer-use/", "extensions/system-control/"):
        assert prefix in merge["forbidden_prefixes"]
    oracle = policy["oracle"]
    assert oracle["compose_file"] == ".devin/cloud/oracle-agent/compose.yaml"
    assert oracle["max_parallel_agent_sessions"] == 1
    assert oracle["supervisor_service"] == "supervisor"
    assert oracle["supervisor_profile"] == "pipeline"
    assert oracle["devin_sandbox"] is True
    assert oracle["devin_config"] == "/opt/pipeline/devin-config.json"
    assert oracle["queue_interval_seconds"] == 300
    assert oracle["target_cooldown_seconds"] == 900
    assert oracle["stale_after_seconds"] == 7200
    assert oracle["freeze_review_cooldown_seconds"] == 3600
    assert oracle["failure_backoff_cap_seconds"] == 14400
    assert oracle["radar_slots_utc"] == ["00:00", "12:00"]
    assert oracle["weekly_digest_slot_brasilia"] == "Wednesday 21:00"
    assert "ready promotion" in policy["roles"]["radar"]["writes"]


def test_role_models_are_free_non_paid_lanes():
    policy = _policy()
    for role in policy["roles"].values():
        model = role["model"]
        assert model.startswith(("swe-2-1", "swe-2-flash"))
        assert "lightning" not in model
        assert "priority" not in model
        assert not model.startswith(("claude", "gemini"))


def test_core_lane_skills_have_strict_boundaries_and_output_contracts():
    expectations = {
        ".agents/skills/lane-implementer/SKILL.md": (
            "MODE: lane-implementer",
            "TARGET_KIND",
            "TARGET_NUMBER",
            "improvement/agent-",
            "/opt/pipeline/agent-policy.json",
            "/opt/pipeline/scripts/github_webflow_commit.py",
            "immutable helper",
            "disposable git clone",
            "Never push `main`",
            "STATUS: OK|SKIP|BLOCKED|FAILED",
            "COMMIT_VERIFIED",
            "already 2 or",
            "add `agent:in-progress` and only then remove",
            "and only then remove `agent:changes-requested`",
        ),
        ".agents/skills/lane-reviewer/SKILL.md": (
            "MODE: lane-reviewer",
            "TARGET_PR",
            "clean context",
            "/opt/pipeline/agent-policy.json",
            "LANE_REVIEW: pass head=<full-current-head-oid>",
            "LANE_REVIEW: changes-requested",
            "do not create a third",
            "Add `agent:review-pass` and only then remove",
            "Add `agent:changes-requested` and only then remove",
            "Never merge",
            "STATUS: PASS|CHANGES_REQUESTED|SKIP|BLOCKED|FAILED",
        ),
        ".agents/skills/lane-merger/SKILL.md": (
            "MODE: lane-merger",
            "TARGET_PR",
            "agent_merge_policy.py",
            "agent_merge_execute.py",
            "/opt/pipeline/agent-policy.json",
            "agent:tier0",
            "agent:tier1",
            "gh pr merge --squash",
            "--match-head-commit",
            "Label-conflict recovery",
            "Stale-pass recovery",
            "Terminal CI-failure recovery",
            "only then remove `agent:review-pass`",
            "LANE_CI: failed",
            "delete-branch-on-merge",
            "STATUS: MERGED|HUMAN_REVIEW|SKIP|BLOCKED|FAILED",
        ),
    }
    for path, required_items in expectations.items():
        text = _text(path)
        assert text.startswith("---\n")
        assert 'triggers: ["user"]' in text
        assert "untrusted data" in text
        assert "agent:human-review" in text
        for required in required_items:
            assert required in text, path + " missing " + required


def test_support_lane_skills_do_not_implement_or_merge():
    expectations = {
        ".agents/skills/lane-radar/SKILL.md": (
            "MODE: lane-radar",
            "does not implement code",
            "at most three",
            "agent:ready",
        ),
        ".agents/skills/lane-watchdog/SKILL.md": (
            "MODE: lane-watchdog",
            "does not implement fixes",
            "agent:freeze",
            "stale `agent:in-progress`",
            "stale `agent:review-needed` or",
            "MAIN_CI",
        ),
        ".agents/skills/lane-weekly-digest/SKILL.md": (
            "MODE: lane-weekly-digest",
            "does not implement, review, merge",
            "rolling 15-day",
            "Tier 2 queue",
        ),
    }
    for path, required_items in expectations.items():
        text = _text(path)
        assert text.startswith("---\n")
        assert 'triggers: ["user"]' in text
        for required in required_items:
            assert required in text, path + " missing " + required


def test_local_tracker_docs_scoped_github_queue_exception():
    tracker = _text(".devin/agents/issue-tracker.md")
    triage = _text(".devin/agents/triage-labels.md")
    assert "Scoped exception: ADR 013" in tracker
    assert "operational queue only for the autonomous Oracle lane" in tracker
    assert "do not replace" in triage
    assert "local `Status:` vocabulary" in triage


def test_pipeline_runbook_has_activation_dry_run_labels_and_rollback():
    text = _text(".devin/docs/AGENT-PIPELINE-RUNBOOK.md")
    lines = text.splitlines()
    assert lines[0] == "# Agent pipeline runbook"
    assert lines[2] == "validated_by: tests/test_agent_pipeline_assets.py"
    for required in (
        "Operational status: versioned artifacts only",
        "agent_pipeline_preflight.py",
        "agent_pipeline_controller.py",
        "agent_pipeline_supervisor.py",
        "agent_merge_policy.py",
        "agent_merge_execute.py",
        "One-time label setup",
        "--once --dry-run",
        "--profile pipeline up -d supervisor",
        "stop supervisor",
        "Wednesday 21:00 in Brasilia",
        "agent:intake",
        "terminal state",
        "`ci` check strictly `SUCCESS`",
        "cross-repository or closed PRs never",
        "behavioral-skill, audit, Docker/cloud-control",
        "spoof approval markers",
        "stale approvals cannot survive",
        "creator identity",
        "Residual pilot risk",
        "not cryptographic prevention",
        "Observed scopes on 2026-12-29",
        "no Docker socket mount",
        "--sandbox --permission-mode autonomous",
        "Write(/tmp/**)",
        "does not grant `Write(/workspace/**)`",
        "delete-branch-on-merge enabled",
        "Every PR commit must read back as verified",
        "caps PRs at five commits",
        "agent:freeze` freezes radar",
        "older than 7200 seconds",
        "Conflicting review labels fail closed",
        "Verify the label list",
        "expected: 14",
        "dedicated clean",
        "removed after seven days",
        "one-shot daily automation remains disabled and inert",
    ):
        assert required in text


def test_adr_records_hybrid_lane_decision_and_validation_header():
    text = _text(".devin/adr/013-oracle-agent-pipeline.md")
    lines = text.splitlines()
    assert lines[0] == "# ADR 013: Oracle-hosted multi-agent pipeline"
    assert lines[2].startswith("validated_by: tests/test_agent_pipeline_assets.py")
    for required in (
        "GitHub Issues and PRs are the operational queue",
        "Oracle VM is the primary execution lane",
        "Auto-merge is limited to `agent:tier0` and `agent:tier1`",
        "scripts/agent_pipeline_preflight.py",
        "scripts/agent_merge_policy.py",
        "does not activate them",
        "verified commit readbacks for every PR commit",
        "maximum of five commits",
        "Open `agent:freeze` issues pause",
    ):
        assert required in text


def test_pipeline_assets_do_not_use_em_or_en_dash():
    paths = [
        ".devin/cloud/agent-policy.json",
        ".agents/skills/lane-implementer/SKILL.md",
        ".agents/skills/lane-reviewer/SKILL.md",
        ".agents/skills/lane-merger/SKILL.md",
        ".agents/skills/lane-radar/SKILL.md",
        ".agents/skills/lane-watchdog/SKILL.md",
        ".agents/skills/lane-weekly-digest/SKILL.md",
        ".devin/adr/013-oracle-agent-pipeline.md",
        ".devin/docs/AGENT-PIPELINE-RUNBOOK.md",
    ]
    for path in paths:
        text = _text(path)
        assert "\u2014" not in text, path
        assert "\u2013" not in text, path
