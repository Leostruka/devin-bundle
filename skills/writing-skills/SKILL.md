---
name: writing-skills
description: Use when creating, editing, or verifying skills before deployment, or agent-read rules, instructions, and pointer-driven docs.
triggers: [user, model]
---

# Writing Skills

**Writing skills IS TDD applied to process documentation.** Write test cases
(pressure scenarios with subagents), watch them fail (baseline), write the
skill, watch agents comply, refactor (close loopholes). If you didn't watch
an agent fail without the skill, you don't know it teaches the right thing.

Full creation workflow: `modes/creation.md`. Agent-facing doc principles:
`reference/writing-for-agents.md`. Frontmatter/invocation mechanics:
`reference/SKILL-MECHANICS.md`. Subagent pressure-testing:
`reference/testing-skills-with-subagents.md`. Persuasion:
`reference/persuasion-principles.md`. Graphviz conventions + renderer:
`reference/graphviz-conventions.dot`, `reference/render-graphs.js`.
Examples: `reference/examples/`.

## Essentials

- Personal skills: `~/.config/devin/skills/<name>/` (`%APPDATA%\devin\skills\`
  on Windows). Project skills: `.devin/skills/<name>/`. `.agents/skills/` is
  the cross-runtime standard.
- A skill is a **reference guide for proven techniques** — not a narrative of
  how you solved a problem once.
- Frontmatter: `name` + `description` written as discovery triggers
  ("Use when…"), not workflow summaries. Optional: `allowed-tools`,
  `subagent`, `agent`, `model` (free variants only), `permissions`,
  `triggers`, `preflight` (operational cost/disclosure block).
- Keep SKILL.md small (~<10KB); push detail behind pointers
  (`reference/*.md`) — progressive disclosure protects the hierarchy.

## Context pointers (the triggering layer)

A pointer's *wording* decides when material gets reached. Front-load the
leading word; one trigger per branch (synonyms = one branch twice); cut
identity the body carries. Always-loaded pointer text spends context every
turn — prune harder than the body.

When compressing a description for token cost, migrate load-bearing
retrieval vocabulary into `trigger_phrases` metadata *before* cutting it.
Measured 2026-12-17: stripping CDP from phi-browser silenced hints on the
user's primary browser vocabulary, invisible to the 22-case fixture. Validate
compression with corpus before/after diffing (real prompt hit changes), not
fixture selection-identity alone.

## The two loads

- **Context load** — always-loaded material costs tokens/attention every turn.
- **Cognitive load** — the human index of which docs exist. Spend where human
  judgement matters; remove elsewhere.

## Information hierarchy

1. In-file steps (primary) → 2. in-file reference → 3. disclosed reference
   (separate file behind a pointer). Inline what every branch needs; disclose
   what only some branches reach.

## Rehearsal gate (visual artifacts)

Skills that produce visual output (animations, mockups, UI stills)
verify by artifact, not only by tests. Declare before building:

- a deterministic fault checklist the deliverable must pass
  (per-frame contact sheet, loop seam, target widths, contrast rules);
- a mandatory handover artifact naming the source example copied,
  what changed, and what was NOT checked;
- a fresh-eye review pass before declaring done.

Prior art: `stageshow` in benjitaylor/skills (external install via
`npx skills add`; unvendored - no license). Issue #428.

## Maturity lifecycle

Manifest maturity vocabulary: `core`, `standard`, `experimental`,
`deprecated`. Missing metadata means unrated; consumers treat it as
`standard` until the controller seeds a classification.

Promotion is evidence-gated, never vibes:

- `experimental` → `standard`: cite reproducible tests or validation
  evidence covering the trigger contract and main path; name either a
  maintenance owner or an inspection cadence in the promotion record.
- `standard` → `core`: cite sustained cross-project use plus regression
  or held-out evidence that the skill improves outcomes; the maintenance
  owner or inspection cadence remains mandatory.
- Demotion uses the same evidence standard. Contradicting validation
  evidence, an absent owner, or a missed inspection cadence blocks
  promotion and is grounds for demotion.

Deprecation semantics: `deprecated` means not for new use. Discovery may
suppress it, but explicit user invocation is never blocked. A deprecated
entry should name its successor or removal condition in the skill doc or
tracking issue. Deprecation is a discovery state, not deletion.

## Quality checklist (before commit)

- `name`/`description` per spec; discovery keywords in description.
- Operational `preflight` disclosed when any platform, dependency, cache,
  network, token-cost, or scope constraint applies; omit only for zero-cost
  pure-prompt skills (`reference/SKILL-MECHANICS.md`).
- Devin-native tools and paths only; no non-Devin platform leakage.
- Subagent profiles per Rule 20 (`researcher`, never `subagent_explore`).
- Python for cross-platform helper scripts.
- Visual-output skills declare their artifact gate (fault checklist +
  handover doc + fresh-eye pass).
- No AI signatures.
- Pressure-tested with subagents where compliance matters.
