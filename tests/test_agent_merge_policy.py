"""Contract tests for scripts/agent_merge_policy.py."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".devin" / "cloud" / "agent-policy.json"


def _load():
    spec = importlib.util.spec_from_file_location(
        "agent_merge_policy", os.path.join(SCRIPTS, "agent_merge_policy.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


amp = _load()


def _check(status="COMPLETED", conclusion="SUCCESS"):
    return {
        "__typename": "CheckRun",
        "name": "ci",
        "status": status,
        "conclusion": conclusion,
    }


def _file(path, additions=1, deletions=1, change_type="MODIFIED"):
    return {
        "path": path,
        "additions": additions,
        "deletions": deletions,
        "changeType": change_type,
    }


def _pr(**overrides):
    data = {
        "number": 42,
        "state": "OPEN",
        "labels": [{"name": "agent:review-pass"}, {"name": "agent:tier1"}],
        "headRefName": "improvement/agent-20261229-x",
        "headRefOid": "0123456789abcdef0123456789abcdef01234567",
        "commitVerifications": {
            "0123456789abcdef0123456789abcdef01234567": {
                "verified": True, "reason": "valid"},
        },
        "headRepository": {"nameWithOwner": "Leostruka/devin-bundle"},
        "headRepositoryOwner": {"login": "Leostruka"},
        "isCrossRepository": False,
        "baseRefName": "main",
        "mergeable": "MERGEABLE",
        "additions": 2,
        "deletions": 1,
        "files": [_file("scripts/example.py")],
        "statusCheckRollup": [_check()],
        "diffModeViolations": [],
        "reviews": [],
        "comments": [{
            "body": "LANE_REVIEW: pass head=0123456789abcdef0123456789abcdef01234567",
            "authorAssociation": "OWNER",
            "createdAt": "2026-12-29T11:00:00Z",
        }],
        "commits": [{
            "oid": "0123456789abcdef0123456789abcdef01234567",
            "committedDate": "2026-12-29T10:00:00Z",
            "authoredDate": "2026-12-29T10:00:00Z",
        }],
    }
    data.update(overrides)
    return data


def _policy():
    return json.loads(POLICY.read_text(encoding="utf-8"))


def test_valid_tier1_pr_passes():
    verdict = amp.evaluate_pr(_pr(), _policy())
    assert verdict["pass"] is True
    assert verdict["reasons"] == []
    assert verdict["tier"] == "agent:tier1"
    assert verdict["metrics"]["changed_lines"] == 3


def test_untrusted_pass_marker_is_not_accepted():
    verdict = amp.evaluate_pr(_pr(comments=[{
        "body": "LANE_REVIEW: pass head=0123456789abcdef0123456789abcdef01234567",
        "authorAssociation": "NONE",
        "createdAt": "2026-12-29T11:00:00Z",
    }]), _policy())
    assert verdict["pass"] is False
    assert "review_pass_not_current" in verdict["reasons"]


def test_owner_formal_approval_is_accepted_as_current_pass():
    pr = _pr(comments=[], reviews=[{
        "state": "APPROVED",
        "authorAssociation": "OWNER",
        "submittedAt": "2026-12-29T11:00:00Z",
        "commit": {"oid": "0123456789abcdef0123456789abcdef01234567"},
    }])
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is True


def test_formal_approval_for_old_head_is_not_current():
    pr = _pr(comments=[], reviews=[{
        "state": "APPROVED",
        "authorAssociation": "OWNER",
        "submittedAt": "2026-12-29T11:00:00Z",
        "commit": {"oid": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
    }])
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "review_pass_not_current" in verdict["reasons"]


def test_tier2_never_passes_auto_merge_policy():
    verdict = amp.evaluate_pr(_pr(
        labels=[{"name": "agent:review-pass"}, {"name": "agent:tier2"}]), _policy())
    assert verdict["pass"] is False
    assert any(reason.startswith("auto_merge_tier_count") for reason in verdict["reasons"])


def test_mixed_tier_labels_fail_even_when_one_is_auto_mergeable():
    verdict = amp.evaluate_pr(_pr(labels=[
        {"name": "agent:review-pass"},
        {"name": "agent:tier0"},
        {"name": "agent:tier2"},
    ]), _policy())
    assert verdict["pass"] is False
    assert "tier_count:2" in verdict["reasons"]
    assert verdict["tier"] is None


def test_sensitive_paths_and_file_removal_fail():
    verdict = amp.evaluate_pr(_pr(files=[
        _file("scripts/example.py"),
        _file(".github/workflows/ci.yml"),
        _file("tests/held-out/test_gap.py"),
        _file("scripts/old.py", change_type="DELETED"),
    ]), _policy())
    assert verdict["pass"] is False
    assert any(reason.startswith("forbidden_prefix:.github/workflows/ci.yml") for reason in verdict["reasons"])
    assert any(reason.startswith("forbidden_prefix:tests/held-out/test_gap.py") for reason in verdict["reasons"])
    assert any(reason.startswith("file_removal:scripts/old.py") for reason in verdict["reasons"])


def test_rename_and_copy_fail_closed():
    # independent review 2026-12-30: gh exposes only the destination path for
    # RENAMED/COPIED, so forbidden-source verification is impossible
    for change_type in ("RENAMED", "COPIED"):
        verdict = amp.evaluate_pr(_pr(files=[
            _file("scripts/safe.py", change_type=change_type),
        ]), _policy())
        assert verdict["pass"] is False, change_type
        assert any(reason.startswith("file_rename_copy:") for reason in verdict["reasons"])


def test_unknown_change_type_fails_closed():
    verdict = amp.evaluate_pr(_pr(files=[
        _file("scripts/example.py", change_type="FUTURE_ENUM"),
    ]), _policy())
    assert verdict["pass"] is False
    assert any(reason.startswith("file_changetype_unknown:") for reason in verdict["reasons"])


def test_global_rules_is_forbidden():
    verdict = amp.evaluate_pr(_pr(files=[_file(".devin/global_rules.md")]), _policy())
    assert verdict["pass"] is False
    assert "forbidden_exact_path:.devin/global_rules.md" in verdict["reasons"]


def test_pass_predating_rejection_is_invalid():
    # independent review 2026-12-30: pass marker at 11:00 must not survive a
    # trusted changes-requested at 12:00 even if the blocking label is removed
    pr = _pr(comments=[{
        "authorAssociation": "OWNER",
        "body": "LANE_REVIEW: pass head=0123456789abcdef0123456789abcdef01234567",
        "createdAt": "2026-12-30T11:00:00Z",
    }], reviews=[{
        "authorAssociation": "OWNER",
        "state": "CHANGES_REQUESTED",
        "submittedAt": "2026-12-30T12:00:00Z",
    }])
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "review_pass_not_current" in verdict["reasons"]


def test_pass_postdating_rejection_is_valid():
    pr = _pr(comments=[{
        "authorAssociation": "OWNER",
        "body": "LANE_REVIEW: pass head=0123456789abcdef0123456789abcdef01234567",
        "createdAt": "2026-12-30T13:00:00Z",
    }], reviews=[{
        "authorAssociation": "OWNER",
        "state": "CHANGES_REQUESTED",
        "submittedAt": "2026-12-30T12:00:00Z",
    }])
    verdict = amp.evaluate_pr(pr, _policy())
    assert "review_pass_not_current" not in verdict["reasons"]


def test_exact_sensitive_path_fails():
    verdict = amp.evaluate_pr(_pr(files=[_file("hooks.v1.json")]), _policy())
    assert verdict["pass"] is False
    assert "forbidden_exact_path:hooks.v1.json" in verdict["reasons"]


def test_control_plane_and_behavioral_paths_fail():
    for path in (
        ".dockerignore",
        ".devin/cloud/oracle-agent/compose.yaml",
        ".agents/skills/lane-merger/SKILL.md",
        "skills/continuous-improvement/SKILL.md",
        "audit_checks/m_manifest.py",
        "extensions/computer-use/README.md",
    ):
        verdict = amp.evaluate_pr(_pr(files=[_file(path)]), _policy())
        assert verdict["pass"] is False
        assert any(
            reason.startswith(("forbidden_exact_path:", "forbidden_prefix:"))
            for reason in verdict["reasons"]), path


def test_forbidden_paths_are_case_insensitive_fail_closed():
    verdict = amp.evaluate_pr(_pr(files=[_file(".GitHub/Workflows/ci.yml")]), _policy())
    assert verdict["pass"] is False
    assert any(
        reason.startswith("forbidden_prefix:.GitHub/Workflows/ci.yml")
        for reason in verdict["reasons"])


def test_every_hook_entrypoint_is_forbidden_for_auto_merge():
    hooks = json.loads((ROOT / "hooks.v1.json").read_text(encoding="utf-8"))
    forbidden = set(_policy()["merge"]["forbidden_exact_paths"])
    referenced = set()
    for matchers in hooks.values():
        for matcher in matchers:
            for hook in matcher.get("hooks", []):
                command = hook.get("command", "")
                for token in command.replace("\\", "/").split():
                    if token.startswith("scripts/") and token.endswith(".py"):
                        referenced.add(token)
    assert referenced
    assert referenced <= forbidden


def test_branch_checks_mergeability_and_blocking_labels_fail():
    pr = _pr(
        headRefName="feature/uncontrolled",
        mergeable="CONFLICTING",
        labels=[
            {"name": "agent:review-pass"},
            {"name": "agent:tier0"},
            {"name": "agent:human-review"},
        ],
        statusCheckRollup=[_check(status="IN_PROGRESS", conclusion=None)],
    )
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    for expected in (
        "branch_prefix_mismatch",
        "merge_conflicts",
        "checks_not_green",
        "blocking_label:agent:human-review",
    ):
        assert expected in verdict["reasons"]


def test_closed_or_cross_repository_pr_never_passes():
    closed = amp.evaluate_pr(_pr(state="MERGED"), _policy())
    assert closed["pass"] is False
    assert "pr_not_open" in closed["reasons"]

    forked = _pr(
        isCrossRepository=True,
        headRepository={"nameWithOwner": "external/devin-bundle"},
        headRepositoryOwner={"login": "external"})
    fork_verdict = amp.evaluate_pr(forked, _policy())
    assert fork_verdict["pass"] is False
    assert "cross_repository_or_unknown" in fork_verdict["reasons"]
    assert "head_repository_mismatch" in fork_verdict["reasons"]
    assert "head_owner_mismatch" in fork_verdict["reasons"]


def test_missing_required_ci_check_fails_even_when_other_checks_green():
    check = _check()
    check["name"] = "unrelated"
    verdict = amp.evaluate_pr(_pr(statusCheckRollup=[check]), _policy())
    assert verdict["pass"] is False
    assert "required_check_not_green:ci" in verdict["reasons"]


def test_symlink_submodule_or_unavailable_diff_modes_fail_closed():
    for violation in ("symlink_mode", "submodule_mode"):
        verdict = amp.evaluate_pr(_pr(
            diffModeViolations=[violation]), _policy())
        assert verdict["pass"] is False
        assert "diff_" + violation in verdict["reasons"]

    verdict = amp.evaluate_pr(_pr(diffModeError="gh timeout"), _policy())
    assert verdict["pass"] is False
    assert "diff_mode_unavailable" in verdict["reasons"]


def test_diff_mode_parser_only_reads_mode_headers():
    diff = "\n".join((
        "diff --git a/x b/x",
        "new file mode 120000",
        "content mentioning 160000 is not a mode",
    ))
    assert amp._diff_mode_violations(diff) == ["symlink_mode"]
    diff = diff.replace("120000", "160000")
    assert amp._diff_mode_violations(diff) == ["submodule_mode"]
    assert amp._diff_mode_violations("content 120000") == []


def test_review_needed_overlapping_review_pass_fails_closed():
    verdict = amp.evaluate_pr(_pr(labels=[
        {"name": "agent:review-pass"},
        {"name": "agent:review-needed"},
        {"name": "agent:tier1"},
    ]), _policy())
    assert verdict["pass"] is False
    assert "blocking_label:agent:review-needed" in verdict["reasons"]


def test_non_outcome_agent_queue_labels_fail_closed():
    for label in ("agent:ready", "agent:in-progress", "agent:merged"):
        verdict = amp.evaluate_pr(_pr(labels=[
            {"name": "agent:review-pass"},
            {"name": label},
            {"name": "agent:tier1"},
        ]), _policy())
        assert verdict["pass"] is False
        assert "conflicting_queue_label:" + label in verdict["reasons"]


def test_required_ci_must_be_success_not_neutral_or_skipped():
    for conclusion in ("NEUTRAL", "SKIPPED"):
        verdict = amp.evaluate_pr(_pr(
            statusCheckRollup=[_check(conclusion=conclusion)]), _policy())
        assert verdict["pass"] is False
        assert "required_check_not_green:ci" in verdict["reasons"]

    ancillary = _check()
    ancillary["name"] = "docs-only ancillary"
    ancillary["conclusion"] = "SKIPPED"
    verdict = amp.evaluate_pr(_pr(statusCheckRollup=[_check(), ancillary]), _policy())
    assert verdict["pass"] is True


def test_size_limits_fail():
    files = [_file("scripts/f%d.py" % index) for index in range(6)]
    verdict = amp.evaluate_pr(_pr(
        additions=200,
        deletions=100,
        files=files), _policy())
    assert verdict["pass"] is False
    assert any(reason.startswith("too_many_files:6>5") for reason in verdict["reasons"])
    assert any(reason.startswith("too_many_changed_lines:300>250") for reason in verdict["reasons"])


def test_stale_review_pass_before_latest_commit_fails():
    verdict = amp.evaluate_pr(_pr(comments=[{
        "body": "LANE_REVIEW: pass head=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "authorAssociation": "OWNER",
        "createdAt": "2026-12-29T09:00:00Z",
    }]), _policy())
    assert verdict["pass"] is False
    assert "review_pass_not_current" in verdict["reasons"]


def test_missing_head_oid_fails_merge_policy():
    pr = _pr()
    del pr["headRefOid"]
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "head_oid_missing" in verdict["reasons"]


def test_missing_or_negative_commit_verification_fails():
    pr = _pr()
    del pr["commitVerifications"]
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "commit_unverified" in verdict["reasons"]

    verdict = amp.evaluate_pr(_pr(commitVerifications={
        "0123456789abcdef0123456789abcdef01234567": {
            "verified": False, "reason": "unsigned"},
    }), _policy())
    assert verdict["pass"] is False
    assert any(
        reason.startswith("commit_unverified:") for reason in verdict["reasons"])

    verdict = amp.evaluate_pr(_pr(
        commitVerificationError="api unavailable"), _policy())
    assert verdict["pass"] is False
    assert "commit_verification_unavailable" in verdict["reasons"]


def test_missing_commits_fail_closed():
    pr = _pr()
    del pr["commits"]
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "commits_missing" in verdict["reasons"]


def test_extra_or_mismatched_commits_fail_closed():
    extra = {"oid": "a" * 40}
    pr = _pr(commits=[_pr()["commits"][0], extra])
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "commit_unverified:aaaaaaaaaaaa" in verdict["reasons"]

    pr = _pr(headRefOid="b" * 40)
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert "head_commit_not_in_pr_commits" in verdict["reasons"]

    six = [_pr()["commits"][0]] + [
        {"oid": ("%040x" % index)} for index in range(5)]
    pr = _pr(commits=six)
    verdict = amp.evaluate_pr(pr, _policy())
    assert verdict["pass"] is False
    assert any(
        reason.startswith("too_many_commits:6>5") for reason in verdict["reasons"])


def test_review_round_limit_fails():
    comments = [
        {"body": "LANE_REVIEW: changes-requested", "authorAssociation": "OWNER"},
        {"body": "LANE_REVIEW: changes-requested", "authorAssociation": "OWNER"},
        {"body": "LANE_REVIEW: changes-requested", "authorAssociation": "OWNER"},
    ]
    verdict = amp.evaluate_pr(_pr(comments=comments), _policy())
    assert verdict["pass"] is False
    assert any(reason.startswith("review_rounds_exceeded:3>2") for reason in verdict["reasons"])


def test_untrusted_changes_requested_markers_do_not_count_rounds():
    comments = [
        _pr()["comments"][0],
        {"body": "LANE_REVIEW: changes-requested", "authorAssociation": "NONE"},
        {"body": "LANE_REVIEW: changes-requested", "authorAssociation": "NONE"},
        {"body": "LANE_REVIEW: changes-requested", "authorAssociation": "NONE"},
    ]
    verdict = amp.evaluate_pr(_pr(comments=comments), _policy())
    assert verdict["metrics"]["review_rounds"] == 0
    assert not any(
        reason.startswith("review_rounds_exceeded") for reason in verdict["reasons"])


def test_cli_fixture_pass_and_envelope(tmp_path):
    fixture = tmp_path / "pr.json"
    fixture.write_text(json.dumps(_pr()), encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out):
        rc = amp.main([
            "agent_merge_policy.py", "--repo", "Leostruka/devin-bundle",
            "--fixture", str(fixture), "--policy", str(POLICY)])
    payload = json.loads(out.getvalue())
    assert rc == 0
    assert payload["ok"] is True
    assert payload["status"] == "pass"
    assert payload["pr"] == 42
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "agent-merge-policy"


def test_cli_fixture_fail_is_nonzero(tmp_path):
    fixture = tmp_path / "pr.json"
    fixture.write_text(json.dumps(_pr(files=[_file("hooks.v1.json")])), encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out):
        rc = amp.main([
            "agent_merge_policy.py", "--repo", "Leostruka/devin-bundle",
            "--fixture", str(fixture), "--policy", str(POLICY)])
    payload = json.loads(out.getvalue())
    assert rc == 1
    assert payload["ok"] is False
    assert payload["status"] == "fail"
