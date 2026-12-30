---
name: cloud-self-improvement
description: Use only to recognize that the legacy one-shot daily cloud self-improvement procedure is superseded by the Oracle-hosted multi-agent lane; never use it for new implementation work.
triggers: ["user"]
---

# Superseded cloud self-improvement procedure

This legacy one-shot daily procedure is retired. It mixed discovery,
implementation, review, and delivery in one context. The replacement is the
multi-agent lane defined in `.devin/cloud/agent-policy.json` and ADR 013.

If invoked with `MODE: superseded-do-not-run`, do not implement, review,
merge, push, mutate labels, use credentials, or inspect secrets. Report:

```text
STATUS: SKIP
NEXT_ACTION: use lane-radar, lane-implementer, lane-reviewer, or lane-merger through the Oracle lane control plane
```

Reusable infrastructure from the retired design remains in
`.devin/blueprint.yaml` and `scripts/github_webflow_commit.py`. Operational
procedures now live in `.agents/skills/lane-*/SKILL.md`.
