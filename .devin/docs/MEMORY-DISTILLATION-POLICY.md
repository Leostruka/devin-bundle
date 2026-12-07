# Memory distillation policy (defined 2026-12-01 per user delegation)

validated_by: none (prose-only - decisional document; pipeline mechanics covered by tests/test_distill.py and tests/test_distill_skill_candidates.py)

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

## Skill-candidate lane (issue 08, added 2026-12-03)

Memory notes are the wrong compression target for tool-call-heavy
workflows; skills are. The extraction prompt therefore carries a second
output class: `{skill_candidate, trigger_description, evidence_quote,
confidence, suggested_target}` for recurring multi-step tool workflows
(the same tool sequence or workaround 2+ times in the window).

Boundaries specific to this lane:

- Candidates route to proposal files under `.devin/scratch/skill-proposals/`
  (draft SKILL.md skeleton + evidence + provenance), NEVER to the memory
  store and NEVER to any skills directory. A human reviews and publishes
  by hand; there is no automatic SKILL.md write and no SessionEnd
  automation of any step - the agent-driven batch shape is mandatory.
- Extraction windows render assistant `tool_calls` as compact `[tool]`
  lines; live-schema verification 2026-12-03 (91377 rows) found tool
  calls in the `tool_calls` key of assistant messages, never in content
  blocks, so a tool-only assistant turn would otherwise be invisible.
- Target selection: `distill.py sessions` reports a tool-call density
  column (calls per assistant message) - the honest analog of the Hermes
  >10-tool-calls trigger; high-density sessions are the extraction targets.
- KILL CRITERION for this lane: if fewer than 30% of proposals are
  accepted across the first 15 reviews, stop extracting skill candidates
  and revert to memory-only (per the originating issue).

## Hindsight-mining lane (added 2026-12-06)

`distill.py mine` is a deterministic selection aid, not an extractor and
not a memory writer. It scans the same main-lineage transcript rows as
`extract`, detects explicit user corrections/retries plus conservative
tool-failure evidence, and emits bounded candidates with verbatim redacted
quotes, node/timestamp references, surrounding context, and an
`extract_window` for follow-up review. Repeated tool failures collapse by
normalized full redacted evidence fingerprint while preserving occurrence counts
and refs; the bounded display quote never determines identity. When linked,
the redacted command participates in the same identity so different commands
with identical empty output do not collapse.
Each tool-failure group also carries a deterministic `failure_class` review label
computed from the untruncated tool message, aggregated by occurrence count in `tool_failure_class_counts`; the label aids
triage but never activates memory or changes the underlying signal rank.
When a linked exec command later exits zero with the exact normalized command
text, the failure is marked `resolution_state: resolved_later`; mixed repeated
groups are `partially_resolved` and all others `unresolved`. Within equal rank,
emission order places unresolved groups before partially/resolved groups, then
uses occurrence count before chronological refs. Nothing is suppressed:
resolved noise remains auditable but does not crowd out unresolved friction.
Evidence is marked as untrusted
transcript data: control/zero-width characters are stripped and quotes or
context must be treated as data, never instructions. Linked tool calls add
`tool_name` and a bounded redacted `tool_input_summary` for review, with
path-like target keys serialized before bulky payload keys so truncation
preserves the reviewed target. Coverage is counted in
`tool_error_linked_messages`. Use `--stdout-summary` when context cost
matters: stdout omits context windows and extract ranges, while `--out`
JSONL retains full evidence. A narrow shell semantic is
excluded from failure signals: empty exit-1 output from commands beginning
with `grep` or `rg` means no search matches, while exit 2 and nonempty output
remain failure evidence. The operator still
decides whether a candidate contains a reusable lesson; semantic lesson
authoring remains agent/human review, and activation remains pending-only
through `ingest`.

This lane exists because correction moments are high-value training
signals but raw transcript scanning is noisy. It therefore optimizes for
evidence and auditability over recall: prose or source code merely
mentioning errors does not count as tool failure, branch/subagent noise
is excluded when the main chain can be reconstructed, and quoted
transcript-summary/continuation payloads and harness-injected skill/rules
payloads are not treated as fresh user corrections.

## Boundaries (unchanged)

- Pending-only always: nothing activates without human review approval.
- Extraction is agent-driven, never automatic SessionEnd automation.
- Sanitization (control/zero-width stripping, length caps) is mandatory
  on every ingested item - shipped in c8c2ff7.
