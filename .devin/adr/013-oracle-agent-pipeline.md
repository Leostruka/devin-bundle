# ADR 013: Oracle-hosted multi-agent pipeline

validated_by: tests/test_agent_pipeline_assets.py

## Status

Accepted

## Context

The first cloud control plane used one bounded daily session. That shape mixed
discovery, implementation, review, and delivery in one context. It also made
human review a daily bottleneck and did not match the desired operating model:
one agent implements, a second agent reviews in clean context, and a third
agent merges only after independent verification.

The Oracle VM now provides a 24h Linux lane. Local CLI use of SWE-2, SWE-2.1,
and SWE-2 Flash is free on the verified Pro account, while cloud automation
cost and quota behavior remains plan-dependent. The VM also runs production
services, so agent execution needs a container boundary and resource limits.

`Leostruka/devin-bundle` is public. Issue, PR, review, comment, and external
text can contain prompt injection. Operational control therefore cannot trust
free text. It needs a narrow machine-readable state boundary.

ADR 007 keeps file-based issues under `.devin/scratch/` because they are
offline, diffable, and travel with clones. That remains correct for normal
bundle work. The autonomous lane has a different requirement: state must be
visible across transient sessions without sharing local filesystem context.

## Decision

Use a hybrid lane:

1. GitHub Issues and PRs are the operational queue for autonomous lane work.
   Maintainer-applied `agent:*` labels are the only queue-state boundary.
   Review-pass evidence is accepted only from `OWNER`, `MEMBER`, or
   `COLLABORATOR` actors and must bind to the exact current head OID, so public
   comments cannot spoof approval markers and stale approvals cannot survive a
   replacement head.
2. `.devin/scratch/` remains the offline, diffable tracker for ordinary bundle
   work. ADR 007 is not replaced; this ADR is a scoped exception for the
   autonomous lane.
3. The Oracle VM is the primary execution lane. Devin Cloud remains optional
   for native event-driven control experiments and fallback operation, not the
   required executor for every role.
4. Agent sessions run in the pinned Docker image defined under
   `.devin/cloud/oracle-agent/`. The container has a read-only root, no Docker
   socket, CPU, memory, and PID limits, a bounded workspace mount, and a
   separate persistent agent home. Sessions launch through the Devin CLI
   OS sandbox in autonomous mode. Nested bubblewrap inside the container is
   enabled by a vendored seccomp profile (moby v28 default plus namespace and
   mount syscalls) and `apparmor=unconfined`; this relaxation was probed on
   2026-12-29 and is bounded because dropped capabilities and
   `no-new-privileges` keep those syscalls useless outside child user
   namespaces. Sessions run with cwd
   in a fresh `/tmp` scratch directory because the sandbox requires a writable
   working directory, and compose applies `systempaths=unconfined` because
   the sandbox mounts a fresh `/proc`; both probed as hard requirements on
   2026-12-30. The immutable Devin config grants write
   scope only under `/tmp` for disposable clones, not the shared `/workspace`.
5. Every role is a fresh session:
   - radar discovers and prioritizes candidates on twice-daily slots and
     untriaged intake events;
   - implementer writes exactly one small change and opens or updates a PR;
   - reviewer inspects in clean context without implementer transcript bias;
   - merger performs only final policy confirmation and squash merge;
   - watchdog observes post-merge health and can freeze automation;
   - weekly digest summarizes evidence for human calibration.
6. Auto-merge is limited to `agent:tier0` and `agent:tier1`. Tier 2 work may
   be implemented but waits for weekly human review. Tier 3 destructive,
   credential, policy, and broad migration work is not autonomous.
7. `scripts/agent_pipeline_preflight.py` deterministically selects queue
   targets from labels. `scripts/agent_pipeline_controller.py` launches one
   role only when explicit execution is requested.
   `scripts/agent_pipeline_supervisor.py` provides the 24h Docker-resident
   scheduler. `scripts/agent_merge_policy.py` deterministically evaluates
   merge policy. `scripts/agent_merge_execute.py` re-evaluates that policy
   immediately before any squash merge. Model sessions do not invent those
   rules.
8. `.devin/cloud/agent-policy.json` is the machine-readable policy for labels,
   tiers, merge constraints, sensitive paths, role models, and Oracle runtime
   boundaries. At image build time the pipeline scripts, lane skills, policy,
   and verified commit helper are copied to `/opt/pipeline` inside the
   read-only image. The workspace is a dedicated clean clone mounted read-only,
   so the older manual Oracle checkout never needs destructive cleanup. Execute
   mode refuses a dirty or wrong-remote checkout so one session cannot silently
   rewrite the next control-plane iteration or the delivery guardrail.
9. GitHub squash merge is the only merge method because repository settings
   allow squash and disallow merge or rebase strategies. The merge gate also
   requires verified commit readbacks for every PR commit, exact-head review
   evidence, a maximum of five commits, non-conflicting queue labels, and a
   strictly successful aggregate `ci` check. Open `agent:freeze` issues pause
   queue roles while leaving watchdog dispatchable.
10. The pilot uses the creator identity by user decision. This improves human
    semantic continuity but does not reduce GitHub permission scope. Labels,
    branch prefixes, fresh contexts, deterministic policy, and human weekly
    audit compensate for auditability.

## Consequences

- Queue state is visible to transient Oracle, cloud, and local sessions without
  sharing conversational context.
- Labels become security-critical metadata. External free text remains
  untrusted data and never becomes operational instruction.
- A small deterministic control plane reduces empty sessions, repeated scans,
  and model-invented policy.
- Independent implementer, reviewer, and merger contexts reduce anchoring, but
  they do not create independent cryptographic identities while the creator
  identity is shared. Immutable control-plane files limit persistence and
  accidental drift; they cannot prevent a fully compromised session from
  attempting out-of-role GitHub mutation with the shared token.
- Auto-merge risk is bounded by tier, path, diff size, CI, clean-context
  review, branch prefix, and final policy verification.
- Oracle containers reduce host and production exposure, but the host Docker
  control plane remains high-value infrastructure and must not be mounted into
  agent sessions.
- Cloud artifacts from the one-shot daily design must not be enabled as
  production automation. Their blueprint, verified-commit helper, repository
  guards, and contract tests remain reusable.
- Enabling timers or cloud automations is a separate operational step. This ADR
  does not activate them.

## Rejected alternatives

- One large daily cloud session: rejected because it mixes roles, increases
  context bias, and concentrates cost.
- Unrestricted auto-merge: rejected because installer, hook, security,
  credential, architecture, and workflow changes need human review.
- Host execution on the Oracle VM: rejected because it exposes the production
  host and Docker control plane unnecessarily.
- GitHub free text as control: rejected because the repository is public and
  text can carry prompt injection.
- Cloud-only execution: rejected as the default because local Oracle execution
  uses verified free model lanes and avoids making cloud quota the bottleneck.
