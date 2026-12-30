# Ledger agent-pipeline 2026-12-29

validated_by: none (prose-only)

## Scope

Event-driven Oracle multi-agent pipeline replacing the retired one-shot daily
cloud design. Versioned in PR #782 (`improvement/agent-pipeline-20261229`),
commits `8f682da3`, `d196b1e4`, `f228ce41`, `b193dc4e`. Human-reviewed change
control: no autonomous merge, no supervisor activation.

## Gates

| Gate | Command | Result |
|---|---|---|
| full suite | `python -m pytest tests -q -n auto --dist loadfile` | 6204 passed, 83 skipped, 0 failed (286s) |
| held-out | `python -m pytest tests/held-out -q -n auto --dist loadfile` | 1113 passed, 0 failed |
| audit | `python audit.py` | 0 errors, 1 pre-existing warning (November ledger drift, files untouched by branch) |
| export | `pwsh -File export.ps1 -DryRun` | rc0; regression hazard only from pre-commit dirty tree; 7/8 components is the credentials.toml-by-design state |
| secrets | manual scan of all changed files | zero matches; pasted credential absent everywhere |
| reconcile | `python scripts/managed-reconcile.py` | residual drift empty |

## Oracle deployment evidence (host 204.216.185.51)

| Check | Evidence |
|---|---|
| lane clone | `/home/ubuntu/devin-bundle-lane` at `b193dc4e`; old dirty `devin-bundle` checkout untouched |
| image rebuild | `devin-bundle-oracle-agent:local` built from final commit; `/opt/pipeline` contains 8 scripts, policy, devin-config, manifest, 6 lane skills |
| CLI | `devin 3000.18.13` runs in container; exact assembled launch flags accepted (probe fails only at intentional nonexistent prompt file, before any session) |
| provenance | envelope `meta.answered_by.bundle` = `3.26.0` inside container (was empty before manifest COPY fix) |
| state | `/home/agent/pipeline-state` writable; prompt/attempt/slot files mode 600 |
| gh auth | `Leostruka`, scopes `gist read:org repo workflow` (documented pilot risk) |
| fail-closed | controller rejects with `label-validation` listing all 14 missing labels before provisioning |
| labels | 14 `agent:*` labels provisioned per runbook |
| controller green path | `ok: true, status: no-work` for watchdog/merger scans |
| supervisor rehearsal | `--once --dry-run` sequences 6 roles; correct slot math (`radar:2026-12-29T1200`, `digest:2026-12-24` - 2026-12-29 is a Tuesday) |
| slot bug | first rehearsal consumed slots; fixed in `b193dc4e`; final rehearsal leaves slots unconsumed, verified on host |
| isolation | no `/var/run/docker.sock` in container; production `escovabits`/`escovabits-nginx` healthy throughout |
| resources | host 172G disk free, 21G RAM available after rebuild |

## Bugs found by deployment validation and fixed same-session

1. Docker test deps pinned to wrong versions (pillow 13.0.0/numpy 2.5.5) vs CI/blueprint; aligned to blueprint pins with test invariant.
2. Empty bundle provenance inside container; fixed by copying `manifest.json` into `/opt/pipeline`.
3. Implementer timeout 3600s too tight for full validation on 2 CPUs; raised to 5400s.
4. Dry-run rehearsals consumed schedule slots; consumption now requires real execution mode.
5. Compose `--interval-seconds` override made policy `queue_interval_seconds` dead; removed.
6. PID-reuse-safe lock validation via `/proc/<pid>/cmdline` controller match.
7. Failure-count backoff no longer carries across different targets.

## Evaluated and rejected

- Basename secret-write denies (`Write(**/.env*)`, `Write(**/credentials*)`) in lane config: pytest fixtures write such files under `/tmp`; phantom failures would poison the lane. Exact-path denies plus read-only mounts cover real secrets.
- Sandbox domain filtering (`sandbox.allowed_domains`): upstream marks unstable, user-config scoped; silent fail-open worse than documented broad-token residual risk. Revisit post-stabilization.

## Residual pilot risks (documented in ADR 013/runbook)

- Broad GitHub OAuth scopes; least-privilege migration is future hardening.
- Creator identity shared between human and lane; markers distinguish automated actions, not cryptographic prevention.
- gh token readable inside lane by design necessity (gh requires it); network egress unrestricted.

## Not done by design

- No supervisor activation, no timers, no cloud automation creation.
- No merge of PR #782; control-plane changes require human review.
- Devin Cloud remains optional fallback, not default executor.

## Nested sandbox validation (post-CI follow-up, same day)

Deployment probing before activation found that `devin --sandbox` sessions
could not start inside the lane container: bubblewrap requires user namespace
creation and mount propagation changes that docker-default seccomp and
AppArmor deny. Root-caused by strace, fixed, and validated end-to-end.

| probe | result |
|---|---|
| `devin doctor` in container | 4/4 pass; bwrap and socat present |
| `unshare --user` under default seccomp | EPERM (docker default seccomp gates `unshare` on CAP_SYS_ADMIN; lane drops all caps) |
| strace bwrap | `clone(CLONE_NEWNS|CLONE_NEWUSER|SIGCHLD)` EPERM; default profile filters clone args by namespace-flag mask |
| strace after custom profile | `mount("/", MS_REC|MS_SLAVE)` EACCES; docker-default AppArmor enforce denies propagation change |
| custom seccomp + `apparmor=unconfined` + cap_drop ALL + no-new-privileges + read-only root | bwrap works; inner exec confirmed |
| compose wiring with `ORACLE_SECCOMP_PROFILE` override | bwrap works through the real compose file |
| trivial real session: `devin --sandbox --print --permission-mode autonomous` in lane container | completed, output `SANDBOX_SMOKE_OK` |

Decision: vendored `.devin/cloud/oracle-agent/seccomp-userns.json` (moby v28
default plus unconditional clone/unshare and mount family in base allowlist)
and `apparmor=unconfined` in compose for both services. The relaxation is
bounded: dropped capabilities and `no-new-privileges` keep mount/namespace
syscalls inert outside child user namespaces. Documented in runbook security
posture and ADR 013; contract encoded in `tests/test_oracle_agent_lane.py`.
Debug image and probe artifacts removed from the host afterward.

## CI midnight flake (same night)

The first matrix run for the sandbox fix failed all six jobs in
`test_hook_memory_stop_distill.py` minutes after midnight UTC. Root cause:
pre-existing latent race, tests freeze entry timestamps at module import
while `memory-stop.py` evaluates `date.today()` at runtime; collection before
midnight plus execution after midnight makes same-day entries look stale.
Fixed by pinning the hook clock in the test harness to the same import-time
date. Unrelated to the lane feature set; required for a green matrix.
Scanned for sibling bombs: only `test_model_pricing_drift_audit.py` uses a
runtime clock, with relative offsets, not date equality, so it is not
affected.

## First activation and sandbox incident (2026-12-30)

PR #782 merged as `b4e0c1cc`; lane clone synced, image rebuilt, supervisor
activated by explicit operator approval. Production services stayed healthy.
First iterations: implementer/merger/reviewer/watchdog correctly `no-work`;
radar catch-up fired for the missed 00:00 UTC slot.

Incident: the first live radar session emitted repeated `rejected a tool
call that requires confirmation` warnings and could not act. Root-caused by
controlled probes in the lane container:

1. `bwrap: Can't create file /workspace/.bash_profile`: the CLI sandbox
   treats the session working directory as writable; lane `/workspace` is
   read-only input by design. The earlier `SANDBOX_SMOKE_OK` probe passed
   only because the trivial prompt never invoked the exec tool.
2. After moving the session cwd to a writable scratch: `bwrap: Can't mount
   proc on /proc`: docker masks `/proc` submounts, and a masked proc cannot
   be remounted inside child namespaces.
3. Full working chain validated: vendored seccomp profile +
   `apparmor=unconfined` + scratch cwd + `systempaths=unconfined` with
   cap_drop ALL, no-new-privileges, read-only root all intact; sandboxed
   autonomous session executed `gh issue list` and returned live data.

Supervisor stopped pending the fix in PR #784. Cost of the incident: one
crippled radar session (medium model, failed fast) plus probe sessions of
one trivial prompt each. No queue mutation occurred: radar reported SKIP
with zero candidates, zero promotions.
