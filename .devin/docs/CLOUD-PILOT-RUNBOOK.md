# Cloud pilot runbook

validated_by: tests/test_cloud_automation_assets.py

## Status: superseded

The one-shot daily cloud pilot is retired. It mixed discovery, implementation,
review, and delivery in one context. Do not enable
`.devin/cloud/daily-self-improvement.automation.json`; the payload is disabled
and intentionally inert.

Use `.devin/docs/AGENT-PIPELINE-RUNBOOK.md` for the Oracle-hosted multi-agent
lane. The reusable cloud pieces are `.devin/blueprint.yaml` and
`scripts/github_webflow_commit.py`. Devin Cloud remains optional fallback or
control-plane infrastructure, not the default executor.

If the legacy payload is accidentally enabled, its prompt instructs the session
to skip without implementing, reviewing, merging, pushing, mutating labels, or
using credentials.
