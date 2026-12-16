---
name: issue-factory
description: Use when running a batch of ready implementation issues through one "factory" pipeline - intake and risk tiering, parallel implementer subagents in per-issue worktrees, graded gates, risk-tiered review, one PR per issue - instead of working issues one at a time. Composes afk-loop, dispatching-parallel-agents, git-workflows, and pr-review; for the sequential unattended variant use afk-loop.
triggers: [user, model]
---

# Issue Factory

One command ("factory run") processes every ready issue end to end:
intake -> build -> gate -> review -> PR. An orchestrator (this session)
keeps the board; workers own branches. Adapted from the
issues-to-PRs factory pattern (zazencodes software-factory reel, 2026-11):
our equivalent of that pipeline is this skill plus the existing DAG,
worktree, grading, and review machinery.

## When to use

- 2+ issues are ready-for-agent under `.devin/scratch/<feature>/issues/`
  (or `gh issue list --label ready-for-agent`) AND mostly independent.
- You want parallel lanes, per-issue PRs, and a board you can re-read
  after compaction.
- Sequential or single-issue work: use `/afk-loop` instead.

## Pre-flight

1. Isolation preflight before the first lane dispatch. Choose exactly one
   boundary for the factory run: native `devin --sandbox --permission-mode autonomous`
   (WSL 2 required on Windows), an existing container/devcontainer, or host
   execution only with explicit user approval. Run:

   `python scripts/autonomy-preflight.py --mode <sandbox|container|host> --write-root <worktree-root> --network-posture <none|restricted|full|unknown> --credential-posture <none|nonprod-only|production|unknown> --database-boundary <none|isolated-test|nonprod|production|unknown> --launcher "<exact launch command>" --ledger .devin/ledgers/<feature>-factory-autonomy.jsonl --json`

   Add `--approve-host --host-override-reason "<reason>"` only for explicit
   user-approved host execution. Stop on non-zero output. Link or copy the
   JSON into `.devin/ledgers/<feature>-factory.md` before the first lane dispatch;
   the entry must name write roots, network posture, credential posture,
   database boundary, and any host override reason. High-risk runs must attest:
   no production credentials, no production database, no unscoped home-directory
   write access. Sandbox state is not reliably detectable inside a session, so
   the entry is explicit attestation plus launch-command documentation, not
   enforcement. If the exact launch command is unknown, do not infer sandbox
   mode: restart under a documented boundary or treat the run as host execution
   and obtain the explicit override. Permission rules and hooks are not a security boundary.
2. Baseline green: `python audit.py` + `python -m pytest tests/held-out/ -q`.
   Stop on red.
3. Issue inventory: `glob .devin/scratch/<feature>/issues/*.md` or
   `gh issue list`. Parse `Status:` and `Blocked by:` lines into the DAG.
4. Worktree root ignored: `git check-ignore -q <worktree-root>`; add to
   `.gitignore` and commit if not.
5. Open the board: `.devin/ledgers/<feature>-factory.md` with one row per
   issue: `| issue | lane | risk | status | pr | sha | provenance | notes |`.
   The `provenance` cell carries the key-value payload from
   `.devin/docs/REVIEW-PROVENANCE.md` when the row becomes terminal.
   Every dispatch is also recorded via
   `python scripts/subagent-trace.py record` (see
   dispatching-parallel-agents, dispatch trace contract).

## Intake and risk tier

For each ready issue, write `Risk:` into the issue file:

- **low**: single module, has tests, reversible. Review by `reviewer`
  (cheap tier suffices).
- **high**: cross-module, security/data path, missing tests, or unclear
  spec. Review by `reviewer` with a second `code-review` pass, or route
  the build itself to a stronger model (`subagent_general`).

Ambiguous spec or acceptance criteria: send to `/intake` first, do not
build.

Ticket contract (executor-proof fields, per writing-plans): tickets
generated from a plan/spec SHOULD carry `Planned at: <sha8>`, `Verify:`
gate commands + expected output, `STOP if:` conditions, and expect the
executor report shape (`STATUS` / per-step results / `FILES CHANGED` /
`NOTES`) in `## Answer`. The board's `sha` column records the Planned-at
SHA. On drift (`git rev-parse --short=8 HEAD` mismatch) or a STOP trigger
the worker reports BLOCKED instead of improvising; the orchestrator
requeues once, then marks the issue blocked with the reason.

## Factory loop

1. Recompute the frontier (afk-loop rules: open + unblocked + unclaimed).
2. Check the fan-out budget before dispatching:
   `python scripts/fanout-gate.py --active <running-lanes> ` exits non-zero
   when the batch would exceed the cap (default 3; practitioner evidence,
   confidence-discounted - treat as a speedometer, not a wall). Over-cap is
   legitimate when lanes are truly disjoint; pass `--override-reason` so the
   decision is journaled instead of silent. Then dispatch one `implementer`
   subagent per ready issue, all in one
   response so they run in parallel. Each prompt carries: the issue file
   path, spec pointer, an exclusive worktree path
   (`/using-git-worktrees`, one lane per issue, `git-workflows` lane
   ownership), the TDD contract, the ticket's executor-proof fields
   (`Planned at` SHA + drift check first, `Verify:` gates, `STOP if:`),
   and "commit on the lane branch only".
   Respect `data/bundle-models.json` tiers: low risk builds on the cheap
   profile; high risk on `subagent_general`.
3. As each worker returns: run `scripts/done-evaluator.py --strict` on its
   transcript (afk-loop done-grading; the writer is not the grader).
   `not_done` -> requeue once with the signals; twice -> escalate tier or
   mark the issue blocked with the reason.
4. On `done`: risk-tiered review. low -> `reviewer` subagent on the diff;
   high -> `reviewer` plus a `code-review` pass. Every review finding is
   dispositioned in the issue's review notes as a ```` ```review-finding ````
   fenced block (id, severity, disposition, judgment_actor, rationale,
   diff_ref, fix_commit, revalidation_evidence) and validated with
   `python scripts/review-findings.py <notes-file>` before the round
   closes: `accepted`/`deferred` are explicit unresolved judgments,
   `rejected` needs a rationale, `fixed` needs the hex fix commit plus
   revalidation evidence. Undispositioned findings route back as a fix
   round (dispatching-parallel-agents fix-round rules, R<=5).
5. Clean review -> `/finishing-a-development-branch`: merge to the
   integration branch and open one PR per issue
   (`gh pr create`, `Closes #<n>`) unless the user wants local-only.
6. Update the board row and the issue `Status:` (`resolved`, `blocked`,
   or `pr-opened`) after every transition. Terminal implementation rows
   record implementer id/profile, reviewer id/profile, optional `qa_ci_id`,
   diff artifact, gate evidence artifact, and verdict in `provenance`;
   trivial inline rows use `trivial: true` or `mode=inline`. The board is
   the state; do not rely on memory.

## Fleet checkpoints

At every polling, review, or factory-loop checkpoint, consume
`python scripts/subagent-trace.py --summary --json` instead of reconstructing
triage from `--pending` or raw ledger reads. Handle rows in summary order:
`needs-human`, `blocked`, `stale-running`, `needs-review`, and `unknown`
before fresh `running` work; `done` rows carry explicit closure evidence.
Dispatch-only rows are hook evidence of dispatch admission, not lifecycle
proof: fresh silence is `unknown`, old silence is low-confidence
`stale-running`, and neither state proves completion or failure. The default
summary is compact; use `--detail full` when `provenance` or correlation
internals are needed. Use each row's `confidence`, `age_seconds`, and
`reasons` when updating
the board; do not merge the manual trace `profile` with the dispatch ledger
subagent `profile`. When a lane is blocked or escalates, update the trace
payload with explicit structured evidence (`blocked: true` or
`needs_human: true`); do not bury the signal in free-text notes. After clean
review, update the manual trace with explicit closure evidence (for example
`review_status: approved` in the record payload); otherwise `done` correctly
remains `needs-review`.

## Stop conditions

- A lane needs `main`/`master` commits or a push without confirmation.
- A worker cannot clear its blocker after one requeue.
- Baseline checks go red mid-run.
- Two issues collide on the same files (kill one lane, mark dependency,
  re-serialize through `/afk-loop`).

## Verification

Before declaring the run done: all issue rows terminal, `python audit.py`
green, full `pytest -q` green on the integration branch, and the board
appended to the run ledger. Report per issue: PR link or lane SHA,
grading verdict, review findings count.

## Cross-skills

- `/afk-loop` - sequential unattended variant; DAG and grading rules live there.
- `/dispatching-parallel-agents` - prompt structure, profile table, trace contract.
- `/using-git-worktrees` + `/git-workflows` - lane isolation and ownership.
- `/pr-review` + `/code-review` - the review stage.
- `/effort-calibration` - risk-to-model mapping rationale.
