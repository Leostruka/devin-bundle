# Cloud autonomy workflow design

validated_by: tests/test_cloud_automation_assets.py

## Status: superseded

This document originally described a one-shot daily cloud session. That design
is retired because it mixed discovery, implementation, review, and delivery in
one context and made human review a daily bottleneck.

The current architecture is ADR 013 plus `.devin/cloud/agent-policy.json`:
separate radar, implementer, reviewer, merger, watchdog, and weekly digest
roles running primarily on the Oracle lane. GitHub labels are the operational
boundary. Auto-merge is limited to Tier 0 and Tier 1 after independent review,
green CI, and deterministic merge-policy verification.

Reusable cloud pieces:

- `.devin/blueprint.yaml` for cloud environment construction;
- `scripts/github_webflow_commit.py` for server-signed `createCommitOnBranch`
  delivery after empirical verification;
- wrong-repository, secret-scanning, dry-run-first, and contract-test patterns.

The legacy payload `.devin/cloud/daily-self-improvement.automation.json` is
disabled and intentionally inert. Do not use this document as an operational
runbook. Use `.devin/docs/AGENT-PIPELINE-RUNBOOK.md`.
