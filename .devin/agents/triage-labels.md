---
name: triage-labels
model: swe-2-flash-medium
description: Use when mapping canonical triage roles to local issue status values.
allowed-tools:
  - read
  - grep
  - glob
  - find_file_by_name
---

# Triage labels

| Canonical role | Local status | Meaning |
|---|---|---|
| `needs-triage` | `needs-triage` | Maintainer evaluation required. |
| `needs-info` | `needs-info` | More information required. |
| `ready-for-agent` | `ready-for-agent` | Fully specified for agent execution. |
| `ready-for-human` | `ready-for-human` | Human implementation required. |
| `wontfix` | `wontfix` | Will not be actioned. |

Use the local status in each issue file's `Status:` field.

Autonomous Oracle lane exception: `agent:*` GitHub labels are queue-state
metadata under ADR 013 and `.devin/cloud/agent-policy.json`. They do not replace
the local `Status:` vocabulary for `.devin/scratch/` issues.
