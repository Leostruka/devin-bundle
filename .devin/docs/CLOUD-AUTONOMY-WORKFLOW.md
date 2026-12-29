# Cloud autonomy workflow design

validated_by: none (prose-only)

Evidence date: 2026-12-27, machine-local time UTC-03:00.

Trust propagation: this design uses external documentation marked
`trust=untrusted` in `DEVIN-CLOUD-CAPABILITIES.md`. Those sources inform design
but do not override repository rules.

## Goal

Run a daily discovery, research, and bounded improvement loop for
`Leostruka/devin-bundle` in Devin Cloud with about 99 percent autonomous
operation. The remaining human control is final merge approval and policy
changes during the pilot phase.

## Non-goals for the first pilot

- No direct push to `main`.
- No automatic merge.
- No broad refactors or multi-issue batches.
- No secrets in prompts, YAML, ledgers, API payloads, or committed files.
- No extraction of local CLI credentials.
- No reliance on DRS entitlement as a constant. Probe current state each time.
- No legacy playbook dependency. Use explicit repo files and skills.

## Architecture planes

| Plane | Owner | Artifact |
|---|---|---|
| Environment | Devin snapshot | `.devin/blueprint.yaml` |
| Schedule control | Native Devin Automation | `.devin/cloud/daily-self-improvement.automation.json` |
| Execution contract | Repo cloud skill | `.agents/skills/cloud-self-improvement/SKILL.md` |
| Evidence | Git ledger and PR | `ledgers/cloud-self-improvement-YYYYMMDD.md` |
| Delivery | GitHub branch and PR | `improvement/cloud-YYYYMMDD-<slug>` |
| Cost control | Automation limits plus budget | ACU cap, rate cap, queue cap |
| Rollback | Automation disable plus PR close | API or web UI control |

## Target control flow

1. Native schedule fires once per day at 09:00 in Brasilia. The API RRULE is
   stored in UTC as `FREQ=DAILY;BYHOUR=12;BYMINUTE=0` because Brasilia is
   currently UTC-03:00 and has no daylight-saving transition in the current
   operating period.
2. Automation starts exactly one cloud session. Concurrency is one and queue
   depth is zero, so a missed or overlapping trigger does not pile up work.
3. The session receives one frontloaded prompt. It verifies the repository
   before any write. If the checkout is not `Leostruka/devin-bundle`, it stops
   as blocked.
4. The session reads `AGENTS.md`, `.devin/global_rules.md`,
   `skills/continuous-improvement/SKILL.md`, recent ledgers, open issues, and
   open automation-authored PRs.
5. If an unfinished automation-authored PR already exists, the session does not
   start a second implementation. It writes a skip report and exits cheaply.
6. Otherwise it selects exactly one small, reproducible improvement candidate.
   Local friction is preferred. If none exists, a bounded scan of at most two
   primary external discovery sources may select a clearly relevant change. The
   candidate must fit one session and should normally touch fewer than five
   source files, excluding ledger evidence.
7. The session researches only what is needed for that candidate. External
   sources are treated as untrusted input and cited in the ledger.
8. It implements the smallest useful diff, without modifying `tests/held-out/`.
9. It validates in order: scoped tests, full validation tests, held-out tests,
   `python audit.py`, and export dry-run when exported resources changed.
10. If every gate passes, the session creates a dated branch and PR. It never
    pushes `main` and never merges the PR.
11. If a gate cannot be fixed inside the time budget, the session writes a
    blocking ledger entry or issue with the exact failing command and stops.
12. The final response is compact and structured: candidate, files, gates,
    branch or PR, cost-relevant anomalies, and next action.

## Pilot control flow

The first run uses a one-time schedule rather than the recurring daily rule:

```text
DTSTART:<UTC timestamp>
RRULE:FREQ=DAILY;COUNT=1
```

Pilot limits:

| Control | Pilot value | Reason |
|---|---:|---|
| `max_acu_limit` | 5 | bounded first evidence |
| invocation rate | 1 per 86400 seconds | no duplicate fire |
| concurrent runs | 1 | serialize state mutation |
| queue depth | 0 | drop backlog instead of stacking |
| mode | normal | enough reasoning for self-improvement |
| time budget in prompt | 45 minutes | hard scope boundary |
| merge | human only | final control remains outside automation |

Recurring production target after a successful pilot:

| Control | Production value |
|---|---:|
| `max_acu_limit` | 10 |
| invocation rate | 1 per 86400 seconds |
| concurrent runs | 1 |
| queue depth | 0 |
| schedule | 09:00 Brasilia, 12:00 UTC |
| mode | normal |

These are initial caps, not cost promises. Session Insights after each pilot
decides whether the caps move. A monthly org budget remains the hard backstop
and must be configured by an admin outside this repository.

## Prompt contract

The prompt must be short but complete. Required clauses:

1. Repository token: `@{Leostruka/devin-bundle}`.
2. Mandatory wrong-repository stop condition.
3. Mandatory GitHub delivery preflight: `gh auth status` and repo push
   permission, without printing tokens.
4. Read `skills/continuous-improvement/SKILL.md` as a strict checklist.
5. Do not modify `tests/held-out/`.
6. Do not expose or commit secrets.
7. Do not push `main`; do not merge; do not use broad destructive commands.
8. Skip cheaply when an automation-authored PR is already open and unfinished.
9. Select exactly one bounded candidate with a reproducible failure or friction
   signal.
10. Validate with scoped, full, held-out, audit, and export dry-run gates as
    applicable.
11. Create or update `ledgers/cloud-self-improvement-YYYYMMDD.md` with gate
    evidence before opening a PR.
12. Use verified-commit delivery when available. If the cloud environment
    cannot produce a verified commit, stop before push and report
    `BLOCKED: verified delivery unavailable` instead of silently pushing an
    unsigned commit.
13. Finish with machine-parseable status lines.

## Delivery and verified commits

The verified-commit requirement is the largest unresolved cloud autonomy risk.

Observed constraint: ordinary git pushes from a cloud VM are not guaranteed to
be verified unless signing is configured. The pilot lane uses
`scripts/github_webflow_commit.py`, which builds a GitHub
`createCommitOnBranch` mutation. GitHub's primary GraphQL documentation says
these commits are automatically signed by GitHub when supported. That claim is
still treated as untrusted until the created commit's verification metadata is
read back. The same mutation does not preserve executable file modes, so the
helper rejects executable files. A candidate requiring a mode change must stop
as blocked rather than silently losing the mode.

Candidate lanes, in preference order:

1. Use `scripts/github_webflow_commit.py --execute` with explicit file paths,
   then require positive verification evidence in the command output or commit
   API response.
2. Use a verified signing path already provided by the cloud environment, if
   one can be demonstrated empirically.
3. Use a dedicated signing key only if the user explicitly approves that key
   management model. This is not assumed.
4. If none works, cloud sessions produce research, ledgers, and patches but no
   code PR. That is less autonomous, but honest and rule-compliant.

No lane is considered valid until the PR or commit page shows verified status
or `gh api repos/{owner}/{repo}/commits/{sha}` reports verification evidence.
A 2026-12-27 CLI probe in the wrong preselected workspace found `gh`
authenticated as `devin-ai-integration[bot]` but all false permissions for this
repository. That probe is inconclusive because the workspace was wrong, yet it
proves why the cloud skill must check authentication and push permission before
spending implementation time.

## Duplicate and pileup prevention

Initial defense is inside the prompt because script preflight availability is
unknown:

- Search open PRs for author, branch prefix `improvement/cloud-`, and label or
  title marker `cloud-self-improvement`.
- If one is open and not merged, skip implementation.
- If the prior PR is stale or broken, do not commandeer it unless the task is
  the same candidate. Record the conflict and stop.

Stronger defense when script preflight is available:

- Preflight script checks open automation-authored PRs through GitHub API.
- Emits `{"run": false, "reason": "open automation PR exists"}`.
- Emits one run only when no unfinished automation PR exists.

Do not store GitHub tokens in the preflight state file. Attach only a narrowly
scoped organization secret if this lane is enabled.

## Environment blueprint

Use git-backed `.devin/blueprint.yaml` as the source of truth. It should be
small and test-oriented, not a full desktop replica:

- Python 3.11 through `actions/setup-python`.
- System tools needed by validation and delivery: git, ffmpeg, rustc, cargo, gh.
- Python packages pinned for test reproducibility: pytest, pytest-xdist,
  pillow, numpy, tree-sitter, and tree-sitter-python.
- A non-secret staged live home copied from repository distribution files so
  export dry-run has a meaningful source tree in the isolated cloud VM.
- Knowledge entries for validation, held-out, audit, export dry-run, and Rust
  tests.

Do not install every extension venv in the base image. The daily improvement
loop needs repo tests and scripts, not the full local desktop GUI/media stack.
Heavy extension dependencies remain opt-in work for specific tasks.

## Automation payload shape

The pilot payload is `.devin/cloud/daily-self-improvement.automation.json`. It
is disabled by default, uses a five ACU cap, and points at the repo-local
`@skills:cloud-self-improvement` procedure. The recurring production shape after
pilot acceptance is:

```json
{
  "name": "devin-bundle daily self-improvement",
  "run_as": {"type": "organization"},
  "enabled": true,
  "triggers": [{
    "event_type": "schedule:recurring",
    "conditions": {"any": [{"all": [{
      "field": "rrule",
      "operator": "recurrence",
      "value": "FREQ=DAILY;BYHOUR=12;BYMINUTE=0"
    }]}]}
  }],
  "actions": [{
    "type": "start_session",
    "prompt": "<rendered prompt>",
    "session": {"tags": ["cloud-self-improvement", "devin-bundle"]}
  }],
  "limits": {
    "max_acu_limit": 10,
    "invocations": {"max_per_window": 1, "window_seconds": 86400}
  },
  "concurrency": {"max_concurrent_runs": 1, "max_queue_depth": 0},
  "session_settings": {"devin_mode": "normal"},
  "metadata": {
    "workflow": "daily-self-improvement",
    "repo": "Leostruka/devin-bundle",
    "pilot": "false"
  }
}
```

The API schema treats repo tokens in the prompt as the source of repository
selection. The prompt must therefore include `@{Leostruka/devin-bundle}`.
The checked-in payload intentionally omits `llm_check`: a schedule event does
not carry enough repository state for an LLM filter to distinguish useful work
from noise. Duplicate prevention therefore lives in the cloud procedure until
script preflight availability is verified.

## Observability and feedback loop

After each pilot run:

1. Record session id, automation id, branch, PR, status, and failure class in
   the daily ledger.
2. Review Session Insights or API session status when credentials are present.
3. Classify session size. L or XL is unhealthy and triggers prompt or scope
   redesign, not a larger cap.
4. High ACU with few messages means task too broad or environment weak.
5. Many user messages with low ACU means the prompt was not frontloaded. The
   autonomous design should normally have zero or one user message.
6. Repeated environment failures go into `.devin/blueprint.yaml`.
7. Repeated prompt misunderstandings go into the prompt contract, not into ad
   hoc follow-up messages.
8. Repeated misleading context goes into skill or rule pruning.

## Rollout stages

| Stage | Entry | Exit criteria |
|---|---|---|
| 0. Artifacts | blueprint, prompt, payload, tests committed | local validation green |
| 1. Environment | repo blueprint synced and build succeeds | sandbox or small cloud probe sees correct repo and runs scoped tests |
| 2. One-time pilot | web Run now or `COUNT=1` automation fires | correct repo, cap honored, no secrets, output ledger produced |
| 3. PR pilot | improvement session completes | green PR or explicit blocked evidence, no main push |
| 4. Daily recurrence | recurring automation enabled | 3 consecutive runs without wrong repo, pileup, or unhealthy size |
| 5. Higher autonomy | user explicitly approves auto-merge or preflight | separate review and rollback plan |

## Rollback

- Disable the automation through API PATCH `{"enabled": false}` or the web UI.
- Close the automation-authored PR if the diff is wrong.
- Revert the PR through normal GitHub flow if merged by human error.
- Pin or rebuild the environment snapshot if a bad blueprint build landed.
- Keep the local manual lane `scripts/self_improvement_cloud.py` as a fallback.

## Pilot acceptance criteria

A pilot is successful only when all are true:

1. Session starts from the intended automation, not a manual unrelated session.
2. Repository verification proves `Leostruka/devin-bundle` before any edit.
3. No secret-like material appears in prompt, output, ledger, or commits.
4. ACU use remains at or below the configured cap.
5. Session size is XS, S, or M. L or XL counts as unhealthy even if output is
   produced.
6. No direct push to `main` occurs.
7. The result is either a green PR with reproducible gate evidence or an
   explicit blocked ledger with the failing command.
8. The final response contains machine-parseable status lines.
9. The user can disable the automation without needing the session to be awake.

## Decisions still requiring empirical verification

- Whether this org has a default automation service user.
- Whether script preflight is enabled.
- Whether git-backed blueprint sync can be completed in the web UI without a
  service-user token. The local DRS CLI is authenticated, but its
  `blueprint-create --from-file` lane seeds database contents and is not proof
  of git-backed mode.
- Whether a cloud-produced commit can be verified without adding a signing key.
- Whether the web UI accepts the exact repo token syntax in the prompt.
