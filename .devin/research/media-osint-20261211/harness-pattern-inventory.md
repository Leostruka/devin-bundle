# Harness pattern inventory
validated_by: none (prose-only)

Date: 2026-12-12. Scope: inventory only. No runtime change is proposed or implemented here.

## Method

Controls were selected from `hooks.v1.json`, consolidated hook launchers, validation scripts, installer workflows, and the media-osint CLI. Classification uses the bundle distinction between mechanisms that can stop an action, mechanisms that shape a workflow, mechanisms that measure or warn, and controls that exist mainly as instructions.

Enforcement classes:

- **hard boundary**: can deny or fail closed before a protected action.
- **deterministic workflow**: constrains the normal path mechanically, but is not primarily a deny boundary.
- **measured gate**: evaluates evidence and emits pass/fail or warnings at validation time.
- **prose guardrail**: depends on agent/operator compliance or manual invocation.
- **measurement gap**: a real risk is observed or warned about, but evidence does not reliably prevent recurrence.

Phases:

- **before**: before the action or mutation.
- **after**: after tool execution or file mutation.
- **validation**: explicit test, audit, review, release, or pre-push validation.

## Inventory

| control | path | class | phase | evidence and failure shape |
|---|---|---|---|---|
| destructive command gate | `scripts/destructive-gate.py` | hard boundary | before | Emits `decision:block` and exit 2 for destructive or unverifiable shell commands. Consolidated through `scripts/pre-exec-guard.py` with `fail_closed:true` in `hooks.v1.json`. |
| architecture manifest gate | `scripts/architecture-gate.py` | hard boundary | before | Blocks source mutations when `.devin/ARCHITECTURE_MANIFEST.md` is absent. Fails open only for malformed hook input or gate bugs. |
| tool argument validator | `scripts/validate-tool-args.py` | hard boundary | before | Blocks malformed tool arguments and invalid subagent dispatch shapes before execution. Also records successful dispatch metadata. |
| consolidated pre-exec launcher | `scripts/pre-exec-guard.py` | deterministic workflow | before | Runs destructive, architecture, signature, staged artifact, push-green, tool-argument, style, and Laya checks in one interpreter. The boundary comes from child gates. |
| consolidated pre-write launcher | `scripts/pre-write-guard.py` | deterministic workflow | before | Runs architecture, tool-argument, style, ledger, signature, and Mermaid checks for write/edit payloads in one interpreter. |
| system-control confirmation policy | `extensions/system-control/sc_policy.py` | hard boundary | before | Deny wins by capability class. Confirmation-required operations need a one-shot request-bound token. Unknown capabilities deny. |
| permission gate | `scripts/permission-gate.py` | measured gate | before | Evaluates permission requests. `hooks.v1.json` sets `fail_closed:false`, so hook failure does not become a hard boundary. |
| untrusted content gate | `scripts/untrusted-content-gate.py` | deterministic workflow | after | Labels retrieved web/MCP/exec content as untrusted and propagates a trust warning. It does not block retrieval. |
| consolidated post-exec launcher | `scripts/post-exec-guard.py` | deterministic workflow | after | Routes dependency audit, post-exec inspection, and trust-boundary handling in one spawn. Mostly advisory after the action has already occurred. |
| consolidated post-write launcher | `scripts/post-write-guard.py` | deterministic workflow | after | Runs memory, compaction, file-size, and design-lint post-write checks in one interpreter. Mostly warning and workflow feedback. |
| compaction gate | `scripts/compact-gate.py` | measured gate | after | Monitors context compaction pressure and emits advisory output. It does not itself prove task-state completeness. |
| file size guard | `scripts/file-size-guard.py` | measured gate | after | Warns when files cross size bands. Warning-only behavior means violation growth can continue unless a separate ratchet or review stops it. |
| ratchet gate | `scripts/ratchet-gate.py` | measured gate | validation | Compares configured violation budgets mechanically. Useful only when invoked by validation or CI. |
| audit runner | `audit.py` | measured gate | validation | Repository audit returns nonzero on enforcement errors and summarizes warnings. It measures drift and contract violations but does not itself prevent edits. |
| push-green gate | `scripts/check-push-green.py` | hard boundary | validation | Blocks push-shaped commands when validation/held-out evidence is stale or missing. Protection depends on hook mediation of the push command. |
| refinement evidence validator | `scripts/validate-refinement-evidence.py` | measured gate | validation | Rejects refinement ledger entries without reproducible evidence. It is an evidence integrity control, not a runtime boundary. |
| review provenance validator | `scripts/review-provenance.py` | measured gate | validation | Checks that completion records carry independent reviewer provenance. It does not create the review or guarantee review quality. |
| autonomy preflight | `scripts/autonomy-preflight.py` | measurement gap | validation | Produces an attestation for sandbox, credential, network, and database posture. It documents the boundary but cannot prove the outer launcher actually enforced it. |
| fanout gate | `scripts/fanout-gate.py` | measurement gap | validation | Provides a machine check for parallel lane count, but factory skills decide whether to call it. Hook integration is not a universal hard cap. |
| context pressure monitor | `scripts/context-pressure.py` | measurement gap | after | Measures context pressure and warns. It cannot recover task state or force the correct clear/compact decision by itself. |
| skill maturity-aware picker | `scripts/skill-picker.py` | prose guardrail | validation | Uses maturity metadata such as `data/skill-maturity-seed.json` only when the discovery path invokes and honors the picker. |
| worktree registry | `scripts/worktree-registry.py` | deterministic workflow | validation | Tracks lane lifecycle mechanically when the orchestrator records transitions. It does not create or clean lanes autonomously. |
| media-osint deterministic CLI | `extensions/media-tools/media_osint.py` | deterministic workflow | validation | Canonical subcommands write explicit stage artifacts and fail nonzero on invalid evidence states. It reduces scratch-driver drift when operators use the documented sequence. |
| installer payload workflow | `install.sh` | deterministic workflow | before | Copies payload while pruning regenerable runtime trees and isolates dependency state in extension virtual environments. It is an install-time workflow, not a general repository boundary. |
| PowerShell installer payload workflow | `install.ps1` | deterministic workflow | before | Windows counterpart to the shell installer. Parity depends on behavioral tests because the implementations are separate. |
| held-out behavior suites | `tests/held-out/test_envelope_completeness.py` | measured gate | validation | Held-out probes validate externally visible contracts rather than implementation-shaped tests. They measure, but cannot prevent regression unless run before merge or push. |
| system-control held-out probes | `tests/held-out/system-control` | measured gate | validation | Behavior probes cover sensitive system-control contracts. Directory-level suite evidence depends on explicit invocation. |

## Counts

| enforcement class | count |
|---|---:|
| hard boundary | 5 |
| deterministic workflow | 9 |
| measured gate | 9 |
| prose guardrail | 1 |
| measurement gap | 3 |

The counts are row-level classifications, not a claim that every hard boundary is impossible to bypass.

## Highest-value hardening opportunities

1. **Fanout enforcement**: `scripts/fanout-gate.py` is callable, but the cap still depends on orchestrator discipline. Wire dispatch admission or a pre-dispatch hook to the gate, with an explicit journaled override.
2. **Isolation attestation**: `scripts/autonomy-preflight.py` records posture but cannot prove sandbox enforcement. Add externally verifiable launcher evidence or a CI probe for the supported isolation modes.
3. **Warn-only file growth**: `scripts/file-size-guard.py` observes growth after mutation. Connect ratchet budgets to validation so worsening legacy violations fail while existing violations remain explicitly budgeted.
4. **Trust propagation closure**: `scripts/untrusted-content-gate.py` labels retrieval after content enters context. Measure whether downstream research and memory artifacts actually preserve `trust=untrusted` instead of relying on prose discipline.
5. **Installer parity drift**: `install.sh` and `install.ps1` implement payload behavior independently. Expand behavioral cross-installer fixtures so casing, backup, dry-run, and reusable environment semantics cannot drift silently.

## Residual measurement gaps and prose-only controls

- Factory risk-tier review remains partly procedural. `scripts/review-provenance.py` can validate records, but it cannot tell whether a reviewer actually inspected the diff deeply.
- Context-pressure controls measure and advise, yet the operator or runtime still decides whether to compact or clear.
- Skill maturity metadata influences discovery only if the consuming skill-picker and agent honor it.
- The media-osint reuse-plus-delta policy is documented, but a mechanical delta probe is still incomplete unless the canonical CLI implements it end to end.
- hooks can fail open by design in several places. That is sometimes correct for availability, but the inventory should not treat every hooked script as a hard boundary.

## Non-goals

- No new hook, gate, schema, or runtime implementation.
- No claim that a measured gate is a hard boundary.
- No external harness adoption. This inventory maps only the current repository shape.
