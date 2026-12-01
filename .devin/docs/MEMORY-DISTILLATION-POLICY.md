# Memory distillation policy (defined 2026-12-01 per user delegation)

validated_by: none (prose-only - decisional document; pipeline mechanics covered by tests/test_distill.py)

Evidence base: spike precision 18/18, batch recall 11/12 measured against
ground truth, dedupe noise 2/7 -> 0/6, 50 raw candidates per 3.5h window
(~30 after semantic merge), annotation reduces review to items with explicit
codification status. Extraction cost ~7min per 80k-char chunk, free-tier.

## Cadence

Weekly batch extraction, on-demand trigger. Rationale: one morning of work
generates ~30 reviewable items; per-session extraction would produce an
unreviewable flood (evidence: 50 candidates in one morning), monthly loses
the correction-recency that makes lessons valuable. The operator (agent or
user) triggers extraction at week end or before a compaction-heavy period;
review happens on the annotated surface, not raw proposals.

## Precision bar and kill criterion

- Extraction prompts request high-confidence marking; review prioritizes
  recurrence-marked items first (strongest cross-chunk evidence).
- KILL CRITERION: if fewer than 50% of reviewed proposals are approved
  across the first 20 reviews, extraction stops and the pipeline is
  re-evaluated - noise is worse than absence (memory-hygiene evidence:
  stale/bloated memory degrades output).
- Approval tracking: review outcomes logged in the extraction batch notes
  so the ratio is measurable, not vibes.

## Scope

This repo's sessions initially. Rationale: proposals are project-scoped in
the store; cross-project lessons (tooling friction, heredoc escaping) are
real but belong in user/global scope, which needs a deliberate promotion
step - manual promotion by the reviewer when a lesson is clearly
project-independent. Expansion to all projects in sessions.db requires
evidence that cross-project extraction does not import foreign noise.

## Boundaries (unchanged)

- Pending-only always: nothing activates without human review approval.
- Extraction is agent-driven, never automatic SessionEnd automation.
- Sanitization (control/zero-width stripping, length caps) is mandatory
  on every ingested item - shipped in c8c2ff7.
