---
name: managed-live-sync-reconcile
description: Use when a devin-bundle edit touches managed or exported files and audits fail with repo-to-live drift, stale export hashes, or count cascades - run the deterministic one-command reconcile instead of hand-sequencing cp, ledger records, sync-manifest, and count edits.
triggers: [model]
---

# managed-live-sync-reconcile

Run one command from the bundle repo root:

```
python scripts/managed-reconcile.py
```

It cascades deterministically: sync-live (drifted managed files repo→live + install-ledger record) → sync-manifest (hash/count repair) → skill-tiers (mechanical SKILL-TIERS escape-hatch regeneration) → counts (anchored README/TOOLS-MAP count rewrites) → settle (re-sync what stages 2-4 mutated) → verify (zero residual drift) → audit (errors must be 0). Exit 0 means the end state is green; non-zero names the failed stage in the JSON envelope.

Useful flags:

- `--dry-run`: report selections and edits, mutate nothing.
- `--no-audit`: skip the final audit stage (fast inner loop; rerun without it before declaring done).
- `files...`: extra repo-relative paths outside the managed trees (e.g. `AGENTS.md`, `hooks.v1.json`) to include in the sync.

Boundaries:

- Ledger-`Modified` live files (local edits) are never auto-overwritten. They are reported in `ledger_modified_untouched` for a human decision.
- New skills/scripts/agents still need their manifest.json entries created by hand; `sync-manifest` repairs hashes and counts but never adds entries.
- Do not hand-copy managed files or hand-edit manifest export hashes anymore. That manual sequencing is the friction this command replaced.
