# Agent pipeline runbook

validated_by: tests/test_agent_pipeline_assets.py

Operational status: versioned artifacts only. The supervisor is not enabled by
this repository state. Activation requires an explicit operator command.

## Architecture

GitHub Issues and PRs are the autonomous lane queue. Maintainer-applied
`agent:*` labels are the control boundary. Free text in issues, PRs, reviews,
comments, and external documents is untrusted data, never an operational
instruction.

Roles run as separate fresh sessions on the Oracle VM:

1. `lane-radar` creates or prioritizes small candidates at 00:00 and 12:00 UTC,
   with additional event-driven runs when untriaged `agent:intake` exists.
2. `lane-implementer` implements one target and opens or updates one PR.
3. `lane-reviewer` reviews in clean context without implementer transcript bias,
   only after PR checks reach a terminal state.
4. `lane-merger` squash-merges only Tier 0 or Tier 1 after deterministic policy,
   independent review, and green CI. Terminal failed CI is requeued to the
   implementer instead of being merged or left stale.
5. `lane-watchdog` observes post-merge health and can apply `agent:freeze`.
6. `lane-weekly-digest` runs at Thursday 00:00 UTC, Wednesday 21:00 in Brasilia.
7. `lane-daily-planner` runs once daily at 09:00 UTC (06:00 Brasilia) on
   `swe-2-1-max`, the only role deliberately using the strongest model. It is
   advisory-only: one comment per day on the rolling `[lane-alignment]`
   issue reconciling yesterday, today, and the week. It never mutates queue
   state, and a per-day hidden marker prevents duplicate posts after crashes.

The deterministic control plane is:

| Artifact | Role |
|---|---|
| `.devin/cloud/agent-policy.json` | labels, tiers, paths, models, runtime limits |
| `scripts/agent_pipeline_preflight.py` | read-only queue scan and target selection |
| `scripts/agent_pipeline_controller.py` | one-role prompt construction and optional session launch |
| `scripts/agent_pipeline_supervisor.py` | 24h scheduler inside Docker |
| `scripts/agent_merge_policy.py` | read-only Tier 0/1 merge gate |
| `scripts/agent_merge_execute.py` | dry-run-first gated squash-merge executor |
| `.devin/cloud/oracle-agent/compose.yaml` | isolated utility and supervisor containers |

At image build time the pipeline scripts, lane skills, policy, and verified
commit helper are copied to `/opt/pipeline` inside the read-only image. The
supervisor and lane roles use those immutable copies. The `/workspace` checkout
is read-only repository input. Execute mode refuses to launch a role when
that checkout is dirty or points at another repository, so a compromised or
failed session cannot silently rewrite the next control-plane iteration or the
delivery guardrail.

## Hard boundaries

- Auto-merge only `agent:tier0` and `agent:tier1`, with `--match-head-commit`
  pinning the exact reviewed head at merge time and the required aggregate
  `ci` check strictly `SUCCESS` rather than neutral or skipped.
- Review-pass evidence counts only from `OWNER`, `MEMBER`, or `COLLABORATOR`
  actors and must bind to the exact current head OID; public comments cannot
  spoof approval markers and stale approvals cannot survive a new head.
- Every PR commit must read back as verified, the PR must include commit
  metadata, and the policy caps PRs at five commits. Missing or negative
  verification fails closed.
- Tier 2 waits for weekly human review.
- No destructive, credential, policy, installer, hook, workflow, held-out test,
  behavioral-skill, audit, Docker/cloud-control, privileged-extension, or broad
  architecture merge is autonomous.
- Branch prefix is `improvement/agent-`; cross-repository or closed PRs never
  pass the deterministic merge gate.
- Normal implementation scope is five files and 250 changed lines.
- Maximum two implementer/reviewer correction rounds.
- One target per session and one agent session at a time.
- Failed repeated targets cool down for 900 seconds, then back off exponentially up to 14400 seconds.
- A target stops dispatching after `max_target_attempts` (default 2) failed
  sessions; the implementer escalates it to human review with failure evidence.
  Routine merge conflicts and stale review-pass heads route back to the
  implementer/reviewer rather than to a human.
- Implementer validation gates are tier-aware: scoped tests for tier0, scoped
  plus audit for tier1, and the full local matrix only for tier2. The PR CI
  matrix is the full-suite gate for auto-mergeable tiers because the merger
  requires green CI bound to the exact head; in-lane full-suite reruns
  duplicate that evidence.
- Every executed session appends one structured record to
  `lane-telemetry.jsonl` in the pipeline state directory (role, model, target,
  tier, attempt, duration, outcome). Runtime per model is the cost proxy; the
  CLI does not expose token counts.
- An open issue labeled `agent:freeze` freezes radar, implementer, reviewer,
  and merger dispatch. Watchdog remains dispatchable so freeze state can be
  evaluated and removed only when clearly resolved.
- `agent:in-progress`, `agent:review-needed`, and `agent:review-pass` targets
  older than 7200 seconds become watchdog targets. Label transitions add the
  next state before removing the prior state so a crash cannot silently drop
  queue work.
- Conflicting review labels fail closed: merger never accepts a PR that still
  has `agent:review-needed` or `agent:changes-requested` beside
  `agent:review-pass`.
- Watchdog does not launch sessions merely because checks are pending, but it
  does launch when the main-check API state is unavailable.
- The old one-shot daily cloud automation is superseded and inert.

## Oracle preconditions

Run from the Oracle host as `ubuntu` unless noted. Use a dedicated clean
control-plane clone so the older manual checkout never needs destructive
cleanup:

```bash
if [ ! -d /home/ubuntu/devin-bundle-lane/.git ]; then
  git clone https://github.com/Leostruka/devin-bundle.git /home/ubuntu/devin-bundle-lane
fi
cd /home/ubuntu/devin-bundle-lane
```

1. Docker works without sudo.
2. `/home/ubuntu/devin-agent-home` is owned by `ubuntu:ubuntu`, mode 700.
3. Production services `escovabits` and `escovabits-nginx` must remain up.
4. The host checkout is on `main` and clean before activation:

```bash
git fetch origin main
git checkout main
git pull --ff-only origin main
```

5. Build the isolated image:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml build agent supervisor
```

6. Verify container authentication without printing secrets:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml run --rm --no-deps agent \
  gh auth status

docker compose -f .devin/cloud/oracle-agent/compose.yaml run --rm --no-deps agent \
  /opt/devin-cli/bin/devin auth status --process-model in-process
```

7. Verify GitHub permission metadata, never tokens:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml run --rm --no-deps agent \
  gh api repos/Leostruka/devin-bundle --jq .permissions
```

## One-time label setup

Labels are operational state. Create or update them deliberately as the repo
maintainer. This mutates GitHub metadata but not code. Verify the label list
before activation because the queue is dead without these labels:

```bash
while read -r label color; do
  gh label create "$label" --repo Leostruka/devin-bundle --color "$color" --force
done <<'EOF'
agent:intake D4C5F9
agent:candidate BFD4F2
agent:ready 0E8A16
agent:in-progress 1D76DB
agent:review-needed 5319E7
agent:changes-requested FBCA04
agent:review-pass 0E8A16
agent:blocked B60205
agent:human-review D93F0B
agent:freeze 000000
agent:merged 6F42C1
agent:tier0 2EA44F
agent:tier1 1F6FEB
agent:tier2 F9D0C4
EOF
```


Validation after setup must show all fourteen labels:

```bash
gh label list --repo Leostruka/devin-bundle --limit 100 --json name \
  --jq '[.[].name | select(startswith("agent:"))] | length'
# expected: 14
```

Only maintainers may apply or change `agent:*` labels. External text never
moves queue state by itself.

## Dry-run validation

Run the scheduler once without launching role sessions:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml run --rm --no-deps agent \
  python /opt/pipeline/scripts/agent_pipeline_supervisor.py \
  --repo Leostruka/devin-bundle --policy /opt/pipeline/agent-policy.json --once --dry-run
```

Expected properties:

- envelope output has `api_version: 2`;
- roles report `no-work`, `planned`, or `cooldown`;
- `executed` is false for every result;
- no Devin session starts;
- radar and weekly-digest schedule slots are not consumed: a rehearsal never steals the real activation's chance at the current slot;
- state files appear under `/home/ubuntu/devin-agent-home/pipeline-state`;
- lane-generated prompt and log files are removed after seven days,
  while slot, lock, and cooldown files remain;
- live controller runs fail closed with `label-validation` if any required
  `agent:*` label is missing.

A manual role dry-run shape is:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml run --rm --no-deps agent \
  python /opt/pipeline/scripts/agent_pipeline_controller.py \
  --repo Leostruka/devin-bundle --policy /opt/pipeline/agent-policy.json --role implementer
```

## Activation

Only after explicit operator approval:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml \
  --profile pipeline up -d supervisor
```

The service is behind the `pipeline` profile so plain utility commands do not
accidentally start the always-on lane. Docker restart policy is
`unless-stopped`; no host systemd or cron installation is required.

Inspect logs:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml \
  --profile pipeline logs --tail 100 supervisor
```

Stop the lane:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml \
  --profile pipeline stop supervisor
```

Stopping the container is the normal rollback. Persistent state stays in the
agent home volume.

## Manual role execution

Use only for controlled smoke or recovery. This can start a real agent session
if a target exists:

```bash
docker compose -f .devin/cloud/oracle-agent/compose.yaml run --rm --no-deps agent \
  python /opt/pipeline/scripts/agent_pipeline_controller.py \
  --repo Leostruka/devin-bundle --policy /opt/pipeline/agent-policy.json --role implementer --execute
```

Valid roles: `implementer`, `reviewer`, `merger`, `watchdog`, `radar`,
`weekly-digest`, and `daily-planner`. Do not run concurrent manual and supervisor executions for the
same role. Controller locks reduce overlap but do not make concurrency a goal.

## Human weekly flow

Wednesday night human intake:

1. Add links, ideas, or defects as GitHub issues with `agent:intake`.
2. During review, confirm or correct tier labels.
3. Promote suitable items to `agent:ready`.
4. Review Tier 2 PRs and the weekly digest.
5. Inspect reversions, review loops, cost/runtime evidence, and freeze events.
6. Adjust `.devin/cloud/agent-policy.json` only through normal human-reviewed
   change control.

## Security posture

- The container has no Docker socket mount.
- Root filesystem is read-only; `/tmp` is tmpfs.
- Linux capabilities are dropped and `no-new-privileges` is set.
- Limits are 2 CPUs, 8 GiB memory, and 256 PIDs.
- Devin credentials are mounted read-only.
- Devin CLI sessions launch with `--sandbox --permission-mode autonomous`;
  the image includes bubblewrap and socat so autonomous mode satisfies the CLI
  guard instead of falling back to unsandboxed execution.
- Nested sandbox enablement: bubblewrap inside the container requires user
  namespace creation and mount propagation changes that docker-default seccomp
  and AppArmor profiles deny (probed 2026-12-29: `clone` with namespace flags
  filtered by seccomp args mask, `mount MS_SLAVE` returning EACCES under
  docker-default AppArmor enforcement). Compose therefore applies the vendored
  `.devin/cloud/oracle-agent/seccomp-userns.json` profile (moby v28 default
  plus unconditional `clone`/`unshare` and the mount syscall family in the
  base allowlist) and `apparmor=unconfined` to both services. This relaxation
  is bounded: `cap_drop ALL` plus `no-new-privileges` mean namespace and mount
  operations still fail outside child user namespaces, so the expansion only
  permits namespace-scoped operations that the kernel re-mediates inside the
  child namespace. The seccomp profile path is overridable via
  `ORACLE_SECCOMP_PROFILE`; the default resolves inside the lane clone.
- The CLI sandbox treats the session working directory as writable (it
  creates `.bash_profile` there) and mounts a fresh `/proc`, which requires
  unmasked proc submounts. Probed on 2026-12-30: sessions launched with cwd
  in the read-only `/workspace` died in bwrap setup, and docker-default
  `/proc` masking blocked the proc mount even after seccomp and AppArmor
  were relaxed. The controller therefore runs every session with cwd in a
  fresh writable scratch directory under `/tmp` (roles address `/workspace`
  by absolute path), and compose applies `systempaths=unconfined` to both
  services. The `/proc` relaxation is bounded like the others: reading
  unmasked kernel paths still requires capabilities the container dropped.
- Immutable `/opt/pipeline/devin-config.json` grants `Write(/tmp/**)` for
  disposable clones, does not grant `Write(/workspace/**)`, and denies direct
- Basename secret-write denies such as `Write(**/.env*)` are deliberately absent from the lane config: implementer sessions must run the pytest suite, whose fixtures write `.env` and credentials files under `/tmp`. Real secrets are protected by exact-path denies and read-only mounts.
- Sandbox domain filtering (`sandbox.allowed_domains`) was evaluated for egress control and deliberately not enabled in the pilot: upstream marks it unstable, it is user-config scoped, and a silent fail-open would be worse than the documented broad-token residual risk. Revisit after upstream stabilizes; token rotation on any suspicion remains the control.
  sandbox access to the Devin credential file.
- GitHub repository settings observed on 2026-12-29: squash merge enabled,
  merge commit and rebase disabled, delete-branch-on-merge enabled.
- `/home/ubuntu/devin-agent-home` can contain session logs and must stay mode
  700. Controller redacts common token shapes before writing logs, but logs are
  still sensitive operational artifacts.
- The pilot uses creator identity by decision. Merges appear as the user.
  Labels, branch prefixes, clean contexts, deterministic policy, and weekly
  audit provide compensating traceability.
- The current Oracle GitHub credential is an OAuth token stored in the agent
  home with file mode 600. Observed scopes on 2026-12-29 were `gist`,
  `read:org`, `repo`, and `workflow`. Treat it as powerful until replaced with
  a least-privilege credential. Never print it.
- Residual pilot risk: because every role shares the creator credential,
  immutable control-plane files and role skills are strong behavioral and
  persistence controls, not cryptographic prevention. A fully compromised
  session could still attempt out-of-role GitHub mutation with that token.
  The migration path is a least-privilege automation credential, tighter
  branch protection with admin enforcement, or separate implementer and merger
  identities.

## Failure response

1. `gh auth status` fails: re-authenticate GitHub inside the lane, then dry-run.
2. Devin auth fails: re-authenticate the host CLI, then recreate the container
   mount context. Do not copy tokens into files or prompts.
3. Repeated role failure: stop the supervisor, inspect redacted role logs in
   `/home/ubuntu/devin-agent-home/pipeline-state`, then apply `agent:freeze` to
   affected work if needed.
4. Wrong repository or secret exposure: stop the supervisor immediately, close
   incorrect PRs unmerged, rotate exposed credentials, and preserve evidence.
5. Main CI red: watchdog should open or update an incident and apply
   `agent:freeze`. Human review decides whether to revert.
6. Bad merge: stop the supervisor, freeze automation, revert through a normal
   human-reviewed PR, then record the escape in the weekly digest.

## Cloud relationship

Devin Cloud is optional fallback or control-plane infrastructure. The legacy
one-shot daily automation remains disabled and inert. Do not create new Cloud
automations until trigger schema, identity, quota behavior, and network policy
are verified empirically.
