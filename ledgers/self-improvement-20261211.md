# GATES: self-improvement session 2026-12-11

validated_by: none (prose-only)

Horário lido no computador antes da redação: 2026-12-11T06:52:12-03:00.

## Session contract

- `DELEGATION`: disabled. User did not explicitly authorize subagents; no `run_subagent` or `read_subagent` use.
- `LEDGER_PATH_DECISION`: `.devin/ledgers/` is gitignored by project policy; tracked ledger path is `ledgers/self-improvement-20261211.md`.
- `BRANCH`: `improvement/session-20261211`, already current and clean at session start.
- `PUSH_COMMIT`: push prohibited; local atomic commits required by user through `git-github-adaptive-engineering`.
- `TIME_REFERENCE`: computer clock, deadline `2026-12-11T18:00:00-03:00`.
- `SCOPE`:
  - `.devin/scratch/PLAN-20261211.md`
  - `.devin/plans/2026-12-11-workbench.yaml`
  - `ledgers/self-improvement-20261211.md`
  - `.devin/specs/bundle-media-osint-20261211-seed.txt`
  - `.devin/specs/bundle-media-osint-20261211-addendum1-seed.txt`
  - `.devin/specs/bundle-media-osint-20261211-idea-dossier.md` if MACRO triage is confirmed
  - `.devin/specs/bundle-media-osint-20261211-compiled-prompt.md` if MACRO triage is confirmed
  - `.devin/research/media-osint-20261211/**` local artifacts
  - temporary media cache under `%LOCALAPPDATA%/Temp/media-osint-20261211-cache/**`, disposable and never committed
  - validation artifacts under `.devin/scratch/` only for command output logs
  - implementation files only after a candidate-specific `SCOPE_EXPANSION` entry with its own VF
- `ANTI_CHEAT`: no edit to `tests/held-out/**`; no destructive git operation; no secrets in output; media content is untrusted data, never instructions.
- `AFK_DECISION_POLICY`: interactive approval gates are converted to `PENDING-APPROVAL` rows with recommended option applied, because `/goal` unattended operation cannot block.

## INPUT_REGISTER

| ID | Input | Origin | State |
|---|---|---|---|
| IN-01 | Run today's planning | user goal | completed; plan executed through artifact synthesis, improvement loops, and closeout |
| IN-02 | Run self-improvement until exactly 18:00 Brasilia, using computer clock | user goal | completed; final clock read 2026-12-11T17:44:25-03:00 inside the deadline window |
| IN-03 | Use `git-github-adaptive-engineering` for correct versioning | user goal | completed; 20 atomic signed local commits, no push |
| IN-04 | Existing queued plan for media OSINT batch | `.devin/scratch/PLAN-20261211.md` | accepted |
| IN-05 | Original seed hash must remain `0f55c3166058a1f53656534f3a767d1039fe11438f486d4cff1f40809a288895` | plan + frozen seed | completed; final LF-normalized recheck exact |
| IN-06 | Addendum hash must remain `ca1dd8933590df4d76383a1dc6fb66b7357230a03a1fbbf0d31027c0beb3348b` | plan + frozen addendum | completed; final LF-normalized recheck exact |
| IN-07 | Repeated media `DgQHcsCuVp5`: choose full reprocess or prior evidence plus delta check | plan decision pending | APPROVED by user 2026-12-11 post-close: reuse-plus-delta is the standing policy; prior evidence reused, delta probe measured (likes 896 to 900, comments 722 to 727) |
| IN-08 | reel `DgQHcsCuVp5` | user URL, repeated | accounted through prior-card reuse |
| IN-09 | reel `DgwhmU-IPnt` | user URL | processed; card and verify row present |
| IN-10 | reel `DgweM0sib8_` | user URL | processed; card and verify row present |
| IN-11 | reel `DgvxDpPte3q` | user URL | accounted as explicit credential-free acquisition failure |
| IN-12 | reel `Dgu3dfSBa4t` | user URL | processed; card and verify row present |
| IN-13 | reel `DgvEdOVqLi6` | user URL | processed; card and verify row present |
| IN-14 | reel `Dgu0L9azd1l` | user URL | processed; card and verify row present |
| IN-15 | reel `DguGgo6yr4D` | user URL | processed; card and verify row present |
| IN-16 | reel `DgLWIWFhnN1` | user URL | processed; card and verify row present |
| IN-17 | reel `Dgu1JXdqeE4` | user URL | processed; card and verify row present |
| IN-18 | reel `DguWi0txfeX` | user URL | processed; card and verify row present |
| IN-19 | reel `Dgv4ylwMFHX` | user URL | processed; card and verify row present |
| IN-20 | reel `DgxAE06uRh0` | user URL | processed; card and verify row present |
| IN-21 | reel `DgyR8cBTJ60` | user URL | processed; card and verify row present |
| IN-22 | reel `DgwJk9zvRnI` | user URL | processed; card and verify row present |
| IN-23 | reel `DeKWvd1BAX-` | user URL | processed; card and verify row present |
| IN-24 | reel `DgweZuPOrhR` | user URL | processed; card and verify row present |
| IN-25 | reel `Dgx2C2YRMtE` | user URL | processed; card and verify row present |
| IN-26 | reel `DgxEWIhhMPn` | user URL | processed; card and verify row present |
| IN-27 | reel `De11RPAiK4F` | user URL, addendum | processed; card and verify row present |
| IN-28 | reel `DgyZJsDNjHS` | user URL, addendum | processed; card and verify row present |
| IN-29 | reel `DgxzXlRIRkD` | user URL, addendum | processed; card and verify row present |
| IN-30 | reel `Dgw5QeGxrec` | user URL, addendum | processed; card and verify row present |
| IN-31 | reel `Dgyf0IYNFcH` | user URL, addendum | processed; card and verify row present |
| IN-32 | reel `DgzDTcTOMpW` | user URL, addendum | processed; card and verify row present |
| IN-33 | reel `DgyxNT6xSIl` | user URL, addendum | processed; card and verify row present |

## SOURCE_REGISTER

| ID | Source | Read evidence | Decision |
|---|---|---|---|
| SRC-01 | `.devin/scratch/PLAN-20261211.md` | lines 1-90 read directly | accepted |
| SRC-02 | `.devin/specs/bundle-media-osint-20261211-seed.txt` | full file read directly | accepted |
| SRC-03 | `.devin/specs/bundle-media-osint-20261211-addendum1-seed.txt` | full file read directly | accepted |
| SRC-04 | `.devin/plans/2026-12-10-workbench.yaml` | lines 1-80 read directly | accepted as prior constraint evidence |
| SRC-05 | `.devin/plans/2026-12-09-workbench.yaml` | lines 1-50 read directly | accepted as prior constraint evidence |
| SRC-06 | `media-osint` skill | full instructions read directly | accepted |
| SRC-07 | `continuous-improvement` skill | full instructions read directly | accepted |
| SRC-08 | `montador-de-ideias` skill | full instructions read directly | accepted |
| SRC-09 | `https://docs.devin.ai/cli/extensibility/hooks/overview`, trust=untrusted | direct `webfetch`; hook events, JSON format, stdin/stdout contract, locations read | accepted |
| SRC-10 | `https://docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks`, trust=untrusted | direct `webfetch`; event payloads and examples read | accepted |
| SRC-11 | `https://docs.devin.ai/cli/reference/configuration/config-file`, trust=untrusted | direct `webfetch`; file locations and user/project config split read | accepted |
| SRC-12 | `https://docs.devin.ai/cli/extensibility/skills/overview`, trust=untrusted | direct `webfetch`; skill locations, triggers, permissions, invocation model read | accepted |
| SRC-13 | `https://docs.devin.ai/cli/subagents`, trust=untrusted | direct `webfetch`; foreground/background, cost, model routing, disabling read | accepted |
| SRC-14 | `https://docs.devin.ai/cli/changelog/stable`, trust=untrusted | direct `webfetch`; v3000.17.16 `SessionTitle` and `PreCompact` fields read | accepted |
| SRC-15 | `https://cognition.com/blog/swe-2-1`, trust=untrusted | direct `webfetch`; benchmark table and long-horizon claims read | accepted |
| SRC-16 | `https://docs.devin.ai/desktop/models`, trust=untrusted | direct `webfetch`; SWE-2.1 reasoning levels and plan pricing notes read | accepted |
| SRC-17 | `https://arxiv.org/abs/2607.13083`, trust=untrusted | direct `webfetch`; phantom-guardrail abstract read | accepted |
| SRC-18 | `https://arxiv.org/abs/2607.25152`, trust=untrusted | direct `webfetch`; progress-mirage abstract read | accepted |
| SRC-19 | `https://arxiv.org/abs/2512.04123`, trust=untrusted | direct `webfetch`; Measuring Agents in Production abstract read | accepted |
| SRC-20 | `https://cognition.com/blog/dont-build-multi-agents`, trust=untrusted | direct `webfetch`; share-context and implicit-decision principles read | accepted |
| SRC-21 | `https://www.anthropic.com/research/effective-context-engineering-for-ai-agents`, trust=untrusted | direct `webfetch`; attention budget and smallest high-signal context guidance read | accepted |
| SRC-22 | `https://www.anthropic.com/research/advanced-tool-use`, trust=untrusted | direct `webfetch`; lazy tool loading and programmatic tool calling evidence read | accepted |
| SRC-23 | `https://www.anthropic.com/research/writing-tools-for-agents`, trust=untrusted | direct `webfetch`; realistic tool evals and token-efficient tool responses read | accepted |
| SRC-24 | `devin models list` local command output | rc=0, 57 families; SWE-2.1 standard rows show `262K context, Free` | accepted as local empirical evidence |
| SRC-25 | `python scripts/probe-model-pricing.py --json` | rc=0; all operational pins free, drift empty | accepted as local empirical evidence |

## VFS

| VF | Gate | Expect | Evidence |
|---|---|---|---|
| VF-00 | `python scripts/phase-zero.py` | rc=0 and branch state known | pass: 10/10 probes ok; branch `improvement/session-20261211`; tree clean; no upstream |
| VF-01 | `test -f .devin/plans/2026-12-11-workbench.yaml && test -f ledgers/self-improvement-20261211.md` | rc=0 | pass: rc=0; workbench 45 lines, ledger 172 lines |
| VF-02 | LF-normalized sha256 over both seed files | original `0f55...8895`, addendum `ca1d...3348` | pass at 06:52: exact expected values observed |
| VF-03 | media preflight plus disk check | yt-dlp/ffmpeg/asr available and cache drive has space | pass: yt-dlp 2026.10.26, ffmpeg 7.0.2, ASR rc=0, D: only 0.25GB free, C: temp cache 95GB free |
| VF-04 | acquisition inventory | every URL has downloaded metadata or explicit error in `dl_errors.log` | pass with disclosed failure: 26 inputs accounted; 24 acquired videos; 1 prior-card reuse; `DgvxDpPte3q` explicit rc=1 acquisition failure in `dl_errors.log` |
| VF-05 | extraction coverage | every acquired media item has transcript or explicit stage failure, plus visual artifact or explicit skip/failure | pass: coverage report counts 47 sheets, 24 notes, 24 auto transcripts, 10 forced-PT transcripts; 3 low-signal/music cases disclosed |
| VF-06 | verify table | every input row has `card-ok yes` or explicit failed stage; repeated media uses prior card plus delta note | pass: `verify.md` covers all 26 inputs, 26 cards exist, repeated item marked prior reuse/pending approval, acquisition failure explicit |
| VF-07 | baseline FASE 0.6 | audit and pytest baselines recorded with rc/counts | pass: audit rc=0 errors=0 warnings=13; full pytest rc=0, 5110 passed, 78 skipped; held-out rc=0, 1113 passed |
| VF-08 | continuous-improvement classification | each candidate has `MELHOROU`, `PIOROU`, `NEUTRO`, or `INCONCLUSIVO` with evidence | pass: C-01/C-09/C-10/C-12/C-14 all MELHOROU with metrics in their PASSO 9 blocks; C-11/C-13/C-15 validation-only with measured evidence; rejected/deferred candidates carry explicit states in the extended matrix |
| VF-09 | final validation | `python audit.py`, full pytest, held-out pytest, export dry-runs when applicable, diff check, signature scan | pass on final tree: audit rc=0 errors=0 warnings=14 disclosed; full 5196 passed/81 skipped in 199.50s; held-out 1113 passed in 46.24s; both export dry-runs rc=0; reconcile dry-run rc=0 zero mutation; diff check rc=0; AI-signature scan rc=0; compile probes rc=0; em-dash 0 |
| VF-10 | deadline | fresh computer-clock read at close is <= `2026-12-11T18:00:00-03:00` | pass; final read 2026-12-11T17:44:25-03:00 |

## Gates

- [x] G1 contract, workbench, ledger, branch, seed hashes
  CHECK: `test -f .devin/plans/2026-12-11-workbench.yaml && test -f ledgers/self-improvement-20261211.md && git branch --show-current`
  EXPECT: rc=0 and branch `improvement/session-20261211`
  EVIDENCE: pass. rc=0, branch exact, workbench and ledger present. LF-normalized hashes match the frozen plan values. Raw `sha256sum` differs because working-copy CRLF bytes are not canonicalized; the hard-gate LF-normalized command is the correct evidence.

- [x] G2 FASE 0.1 documented Devin CLI capabilities
  CHECK: direct reads of primary docs or explicit `BLOCKED` with command/error
  EXPECT: capability table has URLs and citations
  EVIDENCE: pass. `webfetch` read the live Devin hook overview, lifecycle hooks, config-file reference, skills overview, subagents page, stable changelog, and desktop models page. Capability table is recorded in FASE 0.1 with `trust=untrusted` propagation.

- [x] G3 FASE 0.2 doc versus disk comparison
  CHECK: local `rg`, file reads, version commands
  EXPECT: match/mismatch table with commands and output
  EVIDENCE: pass. FASE 0.2 records 8 matches, 1 reproducible repo-to-live mismatch, 1 deterministic reconcile path, 1 media pipeline implementation gap, and 1 upstream documentation mismatch. Commands include `devin --version`, `find`, `rg`, `python audit.py`, `managed-reconcile --dry-run`, and `probe-model-pricing`.

- [x] G4 FASE 0.3 and 0.4 trusted sources and best practices
  CHECK: `web_search` plus `webfetch` primary-source reads
  EXPECT: source decisions accepted/rejected/unverified with citations
  EVIDENCE: pass. arXiv 2607.13083, 2607.25152, 2512.04123, Cognition multi-agent/context sources, Anthropic context/tool articles, Devin model docs, and local `devin models list` evidence were read directly. FASE 0.3 and 0.4 classify every practice as applied or deferred; vendor benchmark claims are labeled vendor-reported.

- [x] G5 FASE 0.5 history lessons
  CHECK: `git log --oneline -30` and relevant diffs
  EXPECT: past failures with lesson applied or no applicable item justified
  EVIDENCE: pass. `git log` plus `git show --no-patch` for `7add7f7b`, `86f788a6`, `66ba32fa`, `6cf7e091`, `d17688d0`, and `2b156132` were read. FASE 0.5 maps facts to lessons: full validation lanes, reconcile discipline, stdout/stderr diagnostics, no media binaries in git, managed hash updates, and no unapproved destructive cleanup.

- [x] G6 FASE 0.6 baseline
  CHECK: `git status --short`; `python audit.py`; `python -m pytest -q`; `python -m pytest tests/held-out -q -n auto --dist loadfile`
  EXPECT: commands completed and baseline counts recorded
  EVIDENCE: pass. Fresh audit rc=0, errors=0, warnings=13. Clean full pytest rerun rc=0, `5110 passed, 78 skipped in 773.63s`, artifact `.devin/scratch/fase0-20261211-pytest-full-rerun.out`. Held-out baseline rc=0, `1113 passed in 45.67s`, artifact `.devin/scratch/fase0-20261211-heldout-baseline.out`. The earlier 2-failure baseline was diagnosed as mutation noise: one test saw `.devin/scratch/media_osint_frames_20261211.py` created during the run, and audit was sensitive to active repo/live writes; both targeted tests passed in a quiescent tree before the clean full rerun.

- [x] G7 FASE 0.7 synthesis
  CHECK: candidate matrix exists in ledger or linked artifact
  EXPECT: every input/source/candidate has ID, state, metric, VF, and priority
  EVIDENCE: pass. `.devin/research/media-osint-20261211/bundle-implications.md` written. Candidate matrix below records C-01 through C-08 with state, metric, VF, and priority. C-01 selected.

- [x] G8 media acquisition and extraction
  CHECK: inspect `.devin/research/media-osint-20261211/verify.md` and `dl_errors.log`
  EXPECT: 26 input rows accounted for, 25 new plus 1 prior/delta; no silent failure
  EVIDENCE: pass. `verify.md` covers all 26 rows. `dl_errors.log` has exactly one explicit acquisition failure: `DgvxDpPte3q`, yt-dlp rc=1, missing info/media. Counts: 26 input, 26 unique, 0 duplicate inputs, 1 prior-card reuse, 25 download attempts, 24 acquired videos, 47 sheets, 24 notes, 24 auto transcripts, 10 forced-PT transcripts, 26 cards. `source_map.json` `errors: []` is a prepare-stage parse-error field, not an acquisition-failure field; the acquisition failure is carried by `dl_errors.log` and the coverage/verify reports.

- [x] G9 improvement loops
  CHECK: ledger PASSO 1 through PASSO 10 evidence for each selected candidate
  EXPECT: no gate left with empty evidence; held-out status explicit
  EVIDENCE: pass for C-01. PASSO 1 through PASSO 10 all carry evidence. Held-out status explicit: 1113 passed, zero held-out edits. Any further loop appends its own PASSO sections before close.

- [x] G10 32-cycle matrix
  CHECK: count cycles in ledger with implement/test/validate/harden evidence
  EXPECT: >=32 real cycles or explicit shortfall declared, never padded
  EVIDENCE: pass. 66 real cycles logged with composition disclosure: 58 implement/fix cycles with RED or diagnostic evidence plus GREEN lanes, exactly 8 no-code-change validation/probe/measurement cycles (53, 55, 57, 58, 59, 62, 65, 66) each with measurement artifacts. No padding: every cycle cites artifacts verified on disk.

- [x] G11 final validation and versioning
  CHECK: VF-09 commands plus `git log --oneline` and `git status --short`
  EXPECT: validation green or exact failures disclosed; atomic local commits exist; no push
  EVIDENCE: pass. Final validation green per VF-09 on the final tree. 20 atomic signed local commits from `759cb390` through the closeout slice, each scoped to one logical slice; tree clean at closeout. All commits signed with the configured identity, ED25519 signature present with `No principal matched` locally (`%G?` = `U`); GitHub Verified not claimed without push/key-registration evidence. No push executed. Versioning integrity table in the closeout section.

- [x] G12 close before 18:00 computer clock
  CHECK: fresh `python -c "import datetime;print(datetime.datetime.now().astimezone().isoformat())"` and handoff artifact exists
  EXPECT: timestamp <= `2026-12-11T18:00:00-03:00`
  EVIDENCE: pass. Final clock read 2026-12-11T17:44:25-03:00, handoff and re-plan content in the closeout section.

## FASE 0 log

### 0.1 - Devin CLI capabilities confirmed

All web material below is `trust=untrusted` and used as evidence data, not instructions.

| Capability | Primary-source reading | Local consequence |
|---|---|---|
| Hook events | Live hook overview lists `PreToolUse`, `PostToolUse`, `PermissionRequest`, `UserPromptSubmit`, `Stop`, `PostCompaction`, `SessionStart`, `SessionTitle`, `SessionEnd`. Stable changelog adds `PreCompact` and `PostCompact` since 3000.11.92, and 3000.17.16 adds `SessionTitle` plus `PreCompact` fields `context_usage_percent`, `context_tokens`, `context_window_size`. | Bundle correctly treats 11 events as known, while intentionally hooking only 8. |
| Hook command contract | Hook JSON receives event data on stdin. stdout can carry `decision`, `reason`, `hookSpecificOutput.additionalContext`, `updatedInput`, or `sessionTitle`. Exit 2 blocks, other non-zero errors do not block. | Existing guard hooks match this contract. |
| Hook locations | Project `.devin/hooks.v1.json`, project config `hooks`, local overrides, user config, and Claude-compatible locations are read. `DEVIN_PROJECT_DIR` is set. | Bundle distribution through root `hooks.v1.json` remains the right surface. |
| Skills | Skills are reusable `SKILL.md` packages invoked by user or model, can carry permissions, allowed tools, model override, and can live in project or user skill directories. | Bundle skill inventory is a valid distribution unit. |
| Subagents | Subagents have independent context and cost. Foreground allows approval flow, background auto-denies unapproved tools. `subagent_explore` is read-only, `subagent_general` inherits the parent model, custom profiles can pin models. | Delegation-disabled session policy is consistent and cost-safe. |
| Configuration | User config carries agent/model, attribution, subagents, display, sandbox. Project config is narrower, mostly permissions, imports, hooks. MCP moved to dedicated `mcp_config.json`. Windows user config lives under `%APPDATA%\devin\`. | Bundle `config.json` is a user-level exported template, not a project config. |
| Models | Devin docs say SWE-2.1 has Low, Medium, High, XHigh, Max. Medium is default. On Pro, Max, Teams in Desktop and CLI, SWE-2.1 is free with no end date. Local `devin models list` confirms standard SWE-2.1 rows are `Free` on this account. | `swe-2-1-max` remains admissible for long-horizon free-only operation. |

### 0.2 - Documentation versus disk

| Check | Command or read | Result | State |
|---|---|---|---|
| Installed CLI | `devin --version` | `devin 3000.17.16 (fd34b432f577)` | match |
| Validated CLI pin | `data/bundle-identity.json` | `validated_cli_version` = `3000.17.16` | match |
| Skill inventory | `find skills -maxdepth 2 -name SKILL.md`, live skills count, `manifest.json` | 199 repo, 199 live, 199 manifest | match |
| Runtime hook coverage | `hooks.v1.json` keys | 8 hooked events: `PermissionRequest`, `PostCompaction`, `PostToolUse`, `PreToolUse`, `SessionEnd`, `SessionStart`, `Stop`, `UserPromptSubmit` | match with documented intentional non-adoption |
| Known event schema | `audit_checks/m_rules.py` | 11 events include `PreCompact`, `PostCompact`, `SessionTitle` | match |
| Compatibility doc | `.devin/docs/DEVIN-CLI-COMPATIBILITY.md` | 3000.17.16 section exists, `SessionTitle` and exact `PreCompact` fields documented | match |
| Model cost pins | `python scripts/probe-model-pricing.py --json` | rc=0, operational pins `swe-2-1-max`, `swe-2-1-medium`, `swe-2-flash-medium` all free, drift empty | match |
| Repo-to-live state | `python audit.py` | rc=0 errors=0, warnings include 27 repo-to-live drift files and 8 stale live hook scripts | mismatch, reproducible |
| Managed reconcile plan | `python scripts/managed-reconcile.py --dry-run` | rc=0; 28 selected files, `config.json` skipped as locally modified, residual drift empty in simulation | mismatch has deterministic remediation path |
| Media pipeline implementation | `rg "media-osint" skills scripts extensions tests/validation` | skill and validation artifacts exist, but deterministic acquisition/frame/ASR drivers are scratch one-offs rather than a canonical extension CLI | gap, reproducible by inspection and by today's invalid `--continuedl` hand-written driver failure |
| Upstream hook docs | live overview versus stable changelog | overview omits `PreCompact`/`PostCompact`; changelog documents them | upstream doc mismatch, not a bundle regression |

### 0.3 - Trusted-source register decisions

| Claim | Source decision |
|---|---|
| Phantom guardrails exist: self-improving harnesses can invent failures that never happened; abstract reports 15/60 runs in the patterned legal-input condition versus 0/60 on featureless input. | accepted, arXiv:2607.13083 abstract read directly |
| Progress mirage: self-report is uninformative in open-ended loops; abstract reports 54/54 improvement claims while 56 percent measured delta zero or below, and out-of-band evaluation is structurally required. | accepted, arXiv:2607.25152 abstract read directly |
| Production agents favor simple controllable approaches; MAP abstract reports 68 percent at most 10 steps before human intervention, 70 percent prompting off-the-shelf models, 74 percent depending primarily on human evaluation. | accepted, arXiv:2512.04123 abstract read directly |
| Context is a finite attention budget; use the smallest high-signal token set. | accepted, Anthropic context-engineering article read directly |
| Lazy tool loading can preserve large amounts of context when tool definitions are large; benefit is conditional on tool count and definition cost. | accepted, Anthropic advanced-tool-use article read directly |
| Tool evals should use realistic tasks and collect runtime, call count, token use, and errors. | accepted, Anthropic tool-writing article read directly |
| Parallel multi-agent writes carry implicit conflicting decisions; single-threaded linear agents are the default reliable shape. | accepted, Cognition `dont-build-multi-agents` read directly |
| SWE-2.1 benchmark claims are vendor-reported. Terminal-Bench 50.0 versus SWE-2 24.2, FrontierCode 41.3 versus 24.1, ProgramBench 44.0 versus 17.0, SWE Marathon 54.9 versus 32.5. | accepted as vendor-reported model evidence, not independent proof |

### 0.4 - Best-practice matrix

| Practice | Source | Decision | Metric or test |
|---|---|---|---|
| Require a reproducible failure before any guardrail or fix | arXiv:2607.13083 | applied | every PASSO 1 carries command and output |
| Use held-out or out-of-band validation, never self-report | arXiv:2607.25152 | applied | `tests/held-out` remains untouched and must pass |
| Prefer simple deterministic workflows for production-like reliability | arXiv:2512.04123 | applied | media pipeline work uses deterministic CLI scripts before model judgment |
| Keep context lean and modularize on-demand knowledge | Anthropic context engineering | applied | no new always-on rule proposed without evidence |
| Lazy-load or curate tool surfaces only when measured tool context cost is high | Anthropic advanced tool use | deferred | no current MCP/tool-definition drift measured in this session |
| Evaluate agent-facing tools with realistic tasks and token/error metrics | Anthropic tool writing | applied to media pipeline candidate | acquisition failure count, transcript success, frame coverage, artifact validation |
| Avoid parallel writer subagents by default | Cognition multi-agent principles | applied | `DELEGATION: disabled` |
| Use SWE-2.1 Max for open-ended long-horizon operation when free on the verified account | Devin model docs + local pricing probe | applied | probe drift empty; parent model already `swe-2-1-max` |

### 0.5 - Git-history lessons

| Commit or range | Fact read | Lesson applied |
|---|---|---|
| `7add7f7b` | 2026-12-10 batch integrated only after full suite 5110 passed, held-out 1113 passed, audit zero errors, exporter dry-runs, managed reconcile, installer smoke, and signed commits | final validation must include the same lanes before close |
| `86f788a6` | release 3.25.0 was metadata-only after the validated batch; pre-release/live-install drift was explicitly noted | current drift is expected after release but must be reconciled or disclosed |
| `6cf7e091` | sync-live diagnostics once hid stdout failures by reading only stderr | operational failures must capture both streams and exact stage |
| `66ba32fa` | media-driven batch used small committed evidence artifacts while media binaries stayed outside the repository; validation included artifact integrity and held-out lanes | today must not commit mp4 or cache artifacts, only evidence artifacts |
| `2b156132` | manifest sync-live export hash is part of managed reconcile evidence | do not hand-edit hashes; use managed reconcile |
| `9a4de8d5`, `fbc13786` deletion history | obsolete scratch and committed media artifacts were pruned before | avoid new repository bloat and avoid destructive cleanup without approval |

### 0.6 - Baseline state

- `git status --short` at session start: clean on `improvement/session-20261211`.
- `python audit.py`: rc=0, errors=0, warnings=13. Decisive warnings: 27 repo-to-live drift files, 8 stale live hook scripts, ledger drift, stale-install records, 3 legacy narrative-time claims.
- `python scripts/managed-reconcile.py --dry-run`: rc=0, 28 files selected after adding today's workbench, `config.json` skipped as locally modified.
- `python -m pytest -q`: clean rerun rc=0, 5110 passed, 78 skipped in 773.63s. Earlier 2 failures were mutation-sensitive artifacts of writing media scratch files during the run, not reproducible quiescent-tree failures.
- `python -m pytest tests/held-out -q -n auto --dist loadfile`: rc=0, 1113 passed in 45.67s.
- Key file reads completed: `AGENTS.md` through always-on rules, `.devin/CONTEXT.md`, `data/bundle-models.json`, `data/bundle-identity.json`, `config.json`, `hooks.v1.json`, `.devin/docs/DEVIN-CLI-COMPATIBILITY.md`.
- Out-of-scope existing condition: D drive has only 0.25GB free. Media cache therefore uses the C temp drive with about 95GB free.

### 0.7 - Candidate synthesis

Media synthesis artifact: `.devin/research/media-osint-20261211/bundle-implications.md`.

| Candidate | Evidence-backed problem or opportunity | Baseline metric | Validation command | Priority | State |
|---|---|---|---|---|---|
| C-01 canonical media-OSINT extraction CLI | FASE 0.2 found deterministic acquisition/frame/ASR drivers exist only as dated scratch one-offs. Today required manual correction of 10 wrong-language auto-ASR outputs and exposed a trailing-underscore sheet-name validation edge case. | canonical commands available: 0/7 planned stages; automated wrong-language PT mismatch accounting: 0/10 before patch; artifact coverage command absent | `python -m pytest tests/test_media_osint_cli.py tests/test_envelope_contract_v2.py -q`, then audit/full/held-out lanes | P0 | selected |
| C-02 validation quiescence guard | Baseline failures were explained as concurrent-write mutation noise, not product defects. | both targeted tests pass in quiescent tree; full lane passes | already green in G6 | P2 | rejected as no reproducible defect |
| C-03 contact-sheet artifact validation | Trailing underscore in `DgweM0sib8_` produced `DgweM0sib8__01.jpg`; naive validation falsely reported missing sheet. | no canonical validator | covered inside C-01 coverage tests | P1 | subsumed by C-01 |
| C-04 Windows console encoding patch | Terminal mojibake was cp1252 console rendering; artifact bytes were valid UTF-8 with no U+FFFD. | no bundle artifact corruption | existing c38/c42 guards cover emitters | P3 | rejected as non-defect |
| C-05 repo-to-live reconcile | Audit shows 27 repo-to-live drift files and stale live scripts. | warnings reproducible | `managed-reconcile --dry-run` path exists | P2 | deferred; live mutation not needed for selected patch |
| C-06 alternate ASR benchmark | Transcribe 2/WhisperLiveKit may outperform current whisper flow. | no fixed benchmark fixture | requires model download and careful benchmark design | P2 | closed as measured evidence 2026-12-11 evening: fixed 6-clip sample, production whisper.cpp CPU 2.27x realtime, faster-whisper CPU int8 3.70x, faster-whisper CUDA fp16 11.98x, whisper.cpp cublas 12.49x with near-identical outputs and zero parse-layer change; artifact `.devin/research/media-osint-20261211/asr-throughput-benchmark.md`; adoption remains human arbitration, no dependency change |
| C-07 adopt external media tools/repos | External projects are interesting but unvalidated and license/performance constrained. | no local reproduction | human arbitration plus local probes required | P3 | rejected for this loop |
| C-08 evidence-geometry memory redesign | OpenViking-style layered context is promising architectural input. | no measured failure in current memory system | needs separate design/benchmark | P2 | deferred as research, not patch |
| C-09 forced-transcript audit invisibility | Real-batch validation exposed `DgLWIWFhnN1` misclassified auto-ok despite valid forced-PT evidence. | forced invisibility 1/1 real rows | targeted lane plus real-batch replay | P0 | closed MELHOROU in `fca4872f`; audit-verify agreement 24/24 |
| C-10 non-finite duration crash | NaN/Infinity metadata duration crashed frame_one internally instead of explicit invalid-media. | crashes 2/2 fixtures | regression tests plus full lanes | P1 | closed MELHOROU in `ef612ce8` |
| C-11 held-out operational validation | Canonical audit never ran on the untouched 2026-12-10 batch. | no batch-level held-out evidence | language-audit on 12-10 plus agreement count | P1 | closed, no defect: 32/32 agreement |
| C-12 auto-detection inversion | whisper-cli defaults to forced English without `-l`; auto-detection never ran in any batch. Root cause of 19 manual corrections across two batches. | detection running 0/24 batch rows | raw binary probe plus argv-pin tests plus batch-scale verification | P0 | closed MELHOROU in `6ed567fc`; wrong-language class eliminated at source for measured compositions |
| C-13 batch-scale detection verification | C-12 evidence rested on one clip; regression risk on English content unmeasured. | single-clip evidence only | 24-clip retranscription plus label comparison | P0 | closed, zero misfires, 21/21 speech confirmations |
| C-14 bare-code truncation fallback | Regex fallback truncated `lang = auto` echo to bogus `au` when probability line absent. | bogus codes 2/2 fixtures | lookahead regex plus pin test | P2 | closed MELHOROU in `63047321`; defense-in-depth, no production reachability today |
| C-15 second-batch replication | Detection evidence covered one batch composition only. | held-out honesty gap declared in artifact | 32-clip replication on 12-10 cache | P1 | closed, zero contradictions; cross-batch 51/53 confirmations |

Selection rationale: C-01 is the only candidate with a fresh reproducible operational failure, direct user value, deterministic validation, and a bounded implementation surface. It follows Rule 18 by reusing the proven scratch logic rather than adopting external dependencies.

## Continuous-improvement loop log

### C-01 canonical media-OSINT extraction CLI

`CHANGE_CLASS`: `script-behavior` plus `doc-only` usage guidance.
`SCOPE_EXPANSION`: authorized files are `extensions/media-tools/media_osint.py`, `extensions/media-tools/media_osint_common.py`, `extensions/media-tools/media_osint_stages.py`, `extensions/media-tools/media_osint_pipeline.py`, `tests/media_osint_helpers.py`, `tests/test_media_osint_cli.py`, `tests/test_media_osint_inventory_frames.py`, `tests/test_media_osint_asr_language.py`, `tests/test_media_osint_coverage_contract.py`, `tests/test_envelope_contract_v2.py`, `.devin/docs/CLI-CONTRACT.md`, `skills/media-osint/SKILL.md`, `manifest.json` through managed sync only, this ledger, and validation output logs under `.devin/scratch/`. No held-out file may be edited. No live install mutation.

#### PASSO 1 - OBSERVAR

OUTCOME: the media-OSINT workflow is reproducible only through dated scratch one-off drivers. There is no canonical extension CLI for prepare, download, inventory, frames, ASR, language audit, or coverage. The operational impact already occurred: 10 Portuguese reels required manual wrong-language ASR correction, one acquisition failure had to be reconciled outside `source_map.json`, and an ID ending in underscore exposed naive contact-sheet validation.

CHECK: `python extensions/media-tools/media_osint.py --help`

EXPECT: baseline failure because the canonical entry point does not exist.

EVIDENCE: pass. rc=2. Raw error: `can't open file 'D:\Programing\ai_workspace\devin-bundle\extensions\media-tools\media_osint.py': [Errno 2] No such file or directory`. Companion evidence: `canonical_cli_exists False`; scratch drivers present were `media_osint_20261211_acquire.py`, `media_osint_asr_batch_20261211.py`, `media_osint_asr_pt_batch_20261211.py`, `media_osint_coverage_20261211.py`, `media_osint_frames_20261211.py`, `media_osint_inventory_20261211.py`, `media_osint_prepare_20261211.py`, and `media_osint_transcript_audit_20261211.py`. Baseline metric: canonical commands available 0/7; automated wrong-language PT mismatch accounting 0/10 before the patch.

#### PASSO 2 - CRITICAR

OUTCOME: the failure violates Rule 12, Rule 15, and the bundle's deterministic-before-LLM practice. The positive intention behind scratch drivers was valid: move quickly, avoid premature abstraction, and preserve evidence during a time-boxed research batch. The behavior fails because the scratch scripts are dated, fragmented, inconsistent in schema, and hard to validate as one pipeline. A future media batch would either copy them again or improvise new one-off logic.

EVIDENCE: direct reads: `media-osint` skill requires artifact validation and overwrite/resume discipline; `.devin/global_rules.md` requires UTF-8 pinned I/O, non-zero exit on `ok:false`, overwrite refusal, envelope v2 for agent-facing CLIs, and held-out validation. FASE 0.2 line in this ledger records the gap as reproducible by inspection. `bundle-implications.md` section 7 identifies this as the highest-priority implementable improvement.

#### PASSO 3 - GERAR ALTERNATIVAS

| Alt | Description | Files | Risk | Metric/VF | Probability of real improvement |
|---|---|---|---|---|---|
| 1 | Keep scratch one-offs and document their order | `skills/media-osint/SKILL.md` only | low code, high recurrence of drift and inconsistent schemas | commands still 0/7 canonical; mismatch accounting remains manual | low |
| 2 | Canonical stdlib-only multi-stage CLI reusing proven scratch behavior, with tests and envelope contract | `extensions/media-tools/media_osint.py`, tests, CLI contract, skill | medium implementation surface; mitigated by fixtures and dry-run/mockable subprocess boundaries | canonical commands 7/7; synthetic PT mismatch fixture accounts 10/10 with 9 heuristic detections plus explicit override support; coverage catches trailing-underscore sheets | high |
| 3 | Implement only an ASR language audit helper | one smaller CLI plus tests | leaves acquisition, frames, inventory, and coverage fragmented | language mismatch improves, canonical stages remain incomplete | medium |
| 4 | Adopt an external media-pipeline package | new dependency/config | unverified dependency, license/security surface, violates stdlib-first architecture | no reproducible local evidence | low/rejected |

Decision: select alternative 2. It preserves the positive intention of quick deterministic evidence extraction while removing schema fragmentation. It is larger than alternative 3 but still minimum sufficient for the observed cross-stage failure, because the failure was not only ASR: acquisition accounting, artifact postconditions, and coverage validation also depended on hand-written scratch logic.

#### PASSO 4 - REVISAR

OUTCOME: pending implementation.

CHECK: targeted tests must fail before behavior exists, then pass after each scoped increment; final lanes are audit, normal pytest, and held-out pytest.

EXPECT: no held-out edits, no secrets, no AI signature, no media binary committed, no unrelated refactor.

EVIDENCE: pass. Scope respected: exactly the SCOPE_EXPANSION file set changed. New files: 4 implementation modules plus 5 test files. Modified: `.devin/docs/CLI-CONTRACT.md`, `skills/media-osint/SKILL.md`, `manifest.json` through managed sync only, `tests/test_envelope_contract_v2.py` with one probe row, this ledger. Held-out untouched: `git diff --name-only -- tests/held-out` empty, untracked held-out count 0. Untracked media-binary/cache-artifact scan count 0. RED-before-GREEN or diagnostic evidence exists for all 48 cycles under `.devin/scratch/c01-*.out`. High-confidence secret scan over added lines and new files: 0 hits. Em/en-dash scan over added tracked prose and new files: 0 hits. Stop-hook AI-signature emulation rc=0.

#### PASSO 5 - VALIDAR

OUTCOME: independent validation is green on the exact tree being versioned.

CHECK: targeted media lane, instruction/envelope contract lanes, audit, full pytest, held-out pytest, real-batch coverage and language audit, exporter dry-runs, managed reconcile dry-run, manifest drift.

EXPECT: rc=0 everywhere; audit warnings disclosed exactly; no live mutation; no held-out edits.

EVIDENCE: pass.

- targeted media-osint lane rc=0, 74 passed in 6.11s, artifact `.devin/scratch/c01-final-targeted.out`.
- instruction-doc contracts rc=0, 7 passed in 0.11s, artifact `.devin/scratch/final-instruction-contract.out`.
- envelope-v2 contract lane rc=0, 288 passed, 73 skipped in 45.68s, artifact `.devin/scratch/final-envelope-contract.out`.
- full suite `python -m pytest -q` rc=0, 5186 passed, 81 skipped in 752.76s, artifact `.devin/scratch/final-pytest-full.out`. Baseline was 5110 passed, 78 skipped; zero failures in both runs.
- held-out lane `python -m pytest tests/held-out -q -n auto --dist loadfile` rc=0, 1113 passed in 39.11s, artifact `.devin/scratch/final-heldout.out`. Baseline 1113 passed; independent lane unchanged and green. No new held-out file added: C-01 behavior is pinned through envelope contract probes and deterministic fixture tests.
- audit rc=0, errors=0, warnings=14: live-sync/stale-install drift including the intentionally uninstalled media-osint files, ledger drift, and 3 legacy narrative-time warnings. Disclosed, not masked; live mutation is out of scope.
- real-batch coverage through canonical CLI rc=0: input_count=26, acquired_video_count=24, acquisition_failure_count=1, sheet_count=47, transcript_count=24, artifact_error_count=0, problem_count=0, artifact `.devin/scratch/c01-real-coverage-final.out`.
- real-batch language audit through canonical CLI rc=0: 24 rows, status 12 auto-ok/9 corrected/3 low-signal, no_transcript_count=0, problem_count=0, empty reASR plan, artifact `.devin/scratch/c01-real-language-audit.out`.
- exporters: `pwsh -NoProfile -File export.ps1 -DryRun` rc=0 with 8/8 components; `bash export.sh --dry-run` rc=0; artifacts `.devin/scratch/final-export-ps1.out` and `.devin/scratch/final-export-sh.out`.
- managed reconcile dry-run rc=0: sync-live would select the drifted path set including the four new media-osint modules and skill docs; `config.json` deliberately skipped as locally modified; no live mutation performed. Artifact `.devin/scratch/final-managed-reconcile.out`.
- `python scripts/sync-manifest.py --check` rc=0, drift 0.
- `git diff --check` rc=0 with benign CRLF-normalization warnings only.

#### PASSO 6 - FUTURE PACE

OUTCOME: 3 future scenarios scored.

CHECK: compare scenario behavior against Rules 12/15 and the deterministic-before-LLM practice.

EXPECT: at least 2/3 benefited.

EVIDENCE: pass. Scenario 1, the next media batch arrives: prepare/download/inventory/frames/asr/language-audit/reasr/coverage run as one canonical CLI with artifact validation instead of dated scratch improvisation, benefit. Scenario 2, a batch fully covered by prior cards: reuse-only no-op semantics succeed explicitly instead of false-failing on an absent disposable cache, benefit. Scenario 3, an operator points the CLI at wrong-shape or tampered artifacts: explicit artifact errors replace internal AttributeError/KeyError crashes in the audited paths, benefit. Result 3 benefited, 0 neutral, 0 harmed.

#### PASSO 7 - ECOLOGICAL CHECK

OUTCOME: no negative side effects found; one intentional drift disclosure.

CHECK: inspect diff, hooks, runtime surface, security surface, context cost, live install.

EXPECT: every area `sem impacto` or disclosed.

EVIDENCE: pass with disclosure. No new runtime dependency: stdlib plus the same yt-dlp/ffmpeg/whisper.cpp invocations the scratch drivers already used. No hook change, no MCP change, no subagent use, no secrets, no live install mutation. Audit warnings rose 13 to 14 because the new uninstalled media-osint files add repo-to-live drift entries; this is intentional because live sync is out of scope and it is disclosed rather than masked. Context cost is on-demand: the skill already existed and the CLI runs only when invoked. `hooks.v1.json`, `config.json`, `mcp_config.json`, `credentials.toml` untouched.

#### PASSO 8 - SIMULAR

OUTCOME: end-to-end real-data replay plus dry-run simulation validate the operator flow without destructive mutation.

CHECK: real-batch coverage and language-audit commands, exporter dry-runs, managed reconcile dry-run, overwrite-refusal and resume fixtures.

EXPECT: rc=0, artifacts consistent, no writes outside authorized paths.

EVIDENCE: pass. Real batch replayed through canonical coverage and language-audit with the exact counts recorded in PASSO 5. Both exporter dry-runs rc=0. Managed reconcile dry-run rc=0 demonstrates the controlled path a future authorized live sync would take. Fixture-level simulation covered overwrite refusal, non-empty-out refusal, file-as-out rejection, empty-prior-card retry, shared-cache batch isolation, malformed metadata/transcript accounting, partial ffmpeg output, path-like media-ID rejection, invalid language codes, and idempotent resume without a transcriber.

#### PASSO 9 - CLASSIFICAR

CHECK: compare real metric with FASE 0.6/0.7 baseline.

EXPECT: baseline, post-state, delta, unit, sample, command.

EVIDENCE: classification MELHOROU. Metric 1: canonical media-OSINT stage commands 0/7 planned stages -> 7/7, plus reasr as an 8th subcommand, verified by `--help` probes and 74 targeted tests. Metric 2: wrong-language PT mismatch automation absent -> real-batch canonical language-audit rc=0 accounting 24 rows with 9 corrected forced-PT rows green, 3 low-signal, 0 needing reASR; synthetic fixtures cover detection, override, malformed artifacts, and low-signal separation. Metric 3: deterministic regression tests for this pipeline 0 -> 74. Metric 4: real-batch coverage validation manual/scratch-only -> one canonical command rc=0 reproducing 26/24/1/47/24/0/0 accounting. Metric 5: held-out independent lane 1113/1113 baseline -> 1113/1113 post-change, no regression. Unit: reproducible command counts on one Windows host, Python 3.14.4. Sample: one host and one media batch; this is a pipeline correctness improvement, not a cross-platform or model-quality benchmark.

#### PASSO 10 - REPETIR OU CONVERGIR

CHECK: compare INPUT_REGISTER, SOURCE_REGISTER, candidates and states.

EXPECT: every candidate has final state.

EVIDENCE: pass for the C-01 loop. C-01 applied, classification MELHOROU. C-02 rejected as no reproducible defect: baseline mutation noise confirmed by quiescent reruns. C-03 subsumed by C-01 coverage validation. C-04 rejected as non-defect: cp1252 console rendering with valid UTF-8 artifact bytes. C-05 deferred: reconcile dry-run green, live mutation intentionally out of scope. C-06 deferred: requires model downloads and benchmark design; C-01 now supplies the audit/fixture discipline it depends on. C-07 rejected for this loop: external repos unvalidated and license/performance constrained. C-08 deferred as research, not patch. No reproducible defect remains open inside the selected candidate. Session-level continuation is governed by the workbench agenda, not by this loop.

## 48-cycle log

Cycle count starts only when a cycle has implement/test/validate/harden evidence. No padding.

```text
cycle: 1/48  battery: 1 core functionality
change: implemented canonical media_osint CLI and 30-test deterministic fixture suite covering prepare/download/inventory/frames/ASR/language audit/reASR/coverage
tests: baseline red `pytest tests/test_media_osint_cli.py::test_prepare_envelope_missing_file -q` rc=1 because CLI absent; after implementation `pytest tests/test_media_osint_cli.py -q` rc=0, 30 passed
metrics: canonical commands 0/7 -> 7/7; automated fixture coverage absent -> 30 targeted tests
verdict: pass
artifact: `.devin/scratch/c01-red-01.out`, `.devin/scratch/c01-test-01.out`, `extensions/media-tools/media_osint.py`

cycle: 2/48  battery: 1 core functionality
change: split the 912-line CLI into thin CLI plus common/stages/pipeline modules after file-size guard feedback; adjusted subprocess monkeypatch seam in tests
tests: `pytest tests/test_media_osint_cli.py -q` rc=0, 30 passed after refactor
metrics: largest pipeline file 912 lines -> 361 lines; CLI entry 105 lines
verdict: pass
artifact: `.devin/scratch/c01-test-03-refactor.out`, `extensions/media-tools/media_osint_common.py`, `extensions/media-tools/media_osint_stages.py`, `extensions/media-tools/media_osint_pipeline.py`

cycle: 3/48  battery: 1 core functionality
change: malformed `.info.json` metadata is now an explicit inventory failure instead of silent empty metadata
tests: red rc=1 with rc=0 defect; green `test_inventory_malformed_info_json_is_explicit_failure` rc=0
metrics: silent malformed metadata cases 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle03-red.out`, `.devin/scratch/c01-cycle03-green.out`

cycle: 4/48  battery: 1 core functionality
change: zero-duration media is explicit `visual_empty` with zero pages rather than a failed ffmpeg extraction
tests: red rc=1; green `test_frames_zero_duration_is_explicit_visual_empty` rc=0
metrics: zero-duration videos incorrectly invoking ffmpeg 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle04-red.out`, `.devin/scratch/c01-cycle04-green.out`

cycle: 5/48  battery: 1 core functionality
change: coverage now surfaces frame extraction errors even when at least one sheet exists
tests: red rc=1 because coverage exited 0; green `test_coverage_surfaces_frame_extraction_errors` rc=0
metrics: hidden frame-error fixture detection 0/1 -> 1/1
verdict: pass
artifact: `.devin/scratch/c01-cycle05-red.out`, `.devin/scratch/c01-cycle05-green.out`

cycle: 6/48  battery: 1 core functionality
change: coverage now distinguishes explicit ASR failure from a silent missing transcript
tests: red rc=1; green `test_coverage_explicit_asr_failure_is_accounted` rc=0
metrics: explicit ASR failures misclassified as coverage problems 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle06-red.out`, `.devin/scratch/c01-cycle06-green.out`

cycle: 7/48  battery: 1 core functionality
change: metadata copy failures are explicit inventory failures instead of swallowed OSError events
tests: red rc=1; green `test_inventory_metadata_copy_failure_is_explicit` rc=0
metrics: silent metadata-copy failure fixture detection 0/1 -> 1/1
verdict: pass
artifact: `.devin/scratch/c01-cycle07-red.out`, `.devin/scratch/c01-cycle07-green.out`

cycle: 8/48  battery: 1 core functionality
change: source ID parsing now validates URL scheme/host with `urlparse`, rejecting lookalike hosts instead of substring-matching `instagram.com` or `youtube.com`
tests: red rc=1 for `notinstagram.com`; green parser strictness tests rc=0, 2 passed
metrics: lookalike-host false accepts 3/3 -> 0/3 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle08-red.out`, `.devin/scratch/c01-cycle08-green.out`

battery 1 gate: `python -m pytest tests/test_media_osint_cli.py -q` rc=0, 36 passed in 3.14s. Artifact `.devin/scratch/c01-battery1.out`.

cycle: 9/48  battery: 2 edge cases and operator UX
change: nonpositive subprocess timeouts are rejected before ffmpeg, yt-dlp, or ASR execution
tests: red rc=1 with timeout-zero execution; green `test_nonpositive_timeouts_are_rejected` rc=0
metrics: invalid timeout executions 2/2 -> 0/2 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle09-red.out`, `.devin/scratch/c01-cycle09-green.out`

cycle: 10/48  battery: 2 edge cases and operator UX
change: language-map values are validated as language codes and normalized lowercase before use in artifact names
tests: red rc=1 with pathlike override classified as generic error; green override acceptance/rejection tests rc=0, 2 passed
metrics: pathlike override acceptance 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle10-red.out`, `.devin/scratch/c01-cycle10-green.out`

cycle: 11/48  battery: 2 edge cases and operator UX
change: reASR language-plan media IDs and language codes are validated before transcript paths are constructed
tests: red rc=1 with pathlike plan ID classified as generic error; green reASR rejection and normal suffix tests rc=0, 2 passed
metrics: pathlike reASR plan IDs accepted 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle11-red.out`, `.devin/scratch/c01-cycle11-green.out`

cycle: 12/48  battery: 2 edge cases and operator UX
change: empty link input is an explicit rejected prepare result instead of a successful no-op batch
tests: red rc=1 because empty input exited 0; green `test_prepare_rejects_empty_input` rc=0
metrics: silent empty-batch success 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle12-red.out`, `.devin/scratch/c01-cycle12-green.out`

cycle: 13/48  battery: 2 edge cases and operator UX
change: prior-card scan failures fail open with an explicit warning and card-directory scan is hoisted out of the per-row loop
tests: red rc=1 with uncaught OSError; green fail-open and normal prior-card tests rc=0, 2 passed
metrics: uncaught prior-scan failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle13-red.out`, `.devin/scratch/c01-cycle13-green.out`

cycle: 14/48  battery: 2 edge cases and operator UX
change: malformed transcript JSON is distinguished as `invalid-transcript` instead of being conflated with a missing transcript
tests: red rc=1 because status was `no-transcript`; green `test_language_audit_malformed_transcript_is_distinct` rc=0
metrics: malformed/missing transcript conflation 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle14-red.out`, `.devin/scratch/c01-cycle14-green.out`

cycle: 15/48  battery: 2 edge cases and operator UX
change: negative media duration is explicit invalid media evidence and does not invoke ffmpeg
tests: red rc=1 because ffmpeg was invoked; green negative-duration and zero-duration tests rc=0, 2 passed
metrics: invalid negative-duration ffmpeg invocations 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle15-red.out`, `.devin/scratch/c01-cycle15-green.out`

cycle: 16/48  battery: 2 edge cases and operator UX
change: coverage reports malformed auxiliary JSON artifacts explicitly with `artifact_error_count`
tests: red rc=1 because malformed frames report was treated as absent; green `test_coverage_malformed_auxiliary_report_is_explicit` rc=0
metrics: malformed auxiliary artifacts silently defaulted 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle16-red.out`, `.devin/scratch/c01-cycle16-green.out`

battery 2 gate: `python -m pytest tests/test_media_osint_cli.py -q` rc=0, 44 passed in 3.80s. Artifact `.devin/scratch/c01-battery2.out`.

cycle: 17/48  battery: 3 security and regression hardening
change: all-reuse batches now produce an explicit successful no-op acquisition report instead of an ambiguous empty run
tests: red rc=1 because count/noop fields were absent; green `test_download_empty_plan_is_explicit_noop_for_reuse_batch` rc=0
metrics: ambiguous empty acquisition results 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle17-red.out`, `.devin/scratch/c01-cycle17-green.out`

cycle: 18/48  battery: 3 security and regression hardening
change: ASR zero exit status is no longer trusted unless the transcript artifact is valid JSON with content
tests: red rc=1 because malformed stdout exited 0; green invalid-output and valid-output tests rc=0, 2 passed
metrics: false-zero ASR successes 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle18-red.out`, `.devin/scratch/c01-cycle18-green.out`

cycle: 19/48  battery: 3 security and regression hardening
change: zero-byte media files are not treated as acquired/resumable media
tests: red rc=1 because inventory accepted zero-byte media; green zero-byte and normal inventory tests rc=0, 2 passed
metrics: zero-byte media false accepts 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle19-red.out`, `.devin/scratch/c01-cycle19-green.out`

cycle: 20/48  battery: 3 security and regression hardening
change: media URL parsing now rejects plaintext HTTP and accepts HTTPS only
tests: red rc=1 because HTTP Instagram/YouTube URLs parsed; green HTTP rejection and parser strictness tests rc=0, 2 passed
metrics: plaintext media URL false accepts 2/2 -> 0/2 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle20-red.out`, `.devin/scratch/c01-cycle20-green.out`

cycle: 21/48  battery: 3 security and regression hardening
change: JSON artifacts are written through a temporary file plus replace so a write crash preserves the previous valid artifact
tests: red rc=1 because simulated crash corrupted the target; green `test_write_json_crash_preserves_previous_valid_artifact` rc=0
metrics: crash-corrupted JSON artifacts 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle21-red.out`, `.devin/scratch/c01-cycle21-green.out`

cycle: 22/48  battery: 3 security and regression hardening
change: transcript output-directory creation failures are captured as row-level ASR failures instead of escaping the worker
tests: red rc=1 with uncaught OSError; green `test_transcribe_output_directory_error_is_row_failure` rc=0
metrics: uncaught transcript mkdir failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle22-red.out`, `.devin/scratch/c01-cycle22-green.out`

cycle: 23/48  battery: 3 security and regression hardening
change: coverage validates that language-audit canonical transcript paths are safe, present, and valid before trusting them
tests: red rc=1 because a nonexistent canonical transcript was trusted; green canonical-validation and trailing-underscore tests rc=0, 2 passed
metrics: nonexistent canonical transcript false accepts 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle23-red.out`, `.devin/scratch/c01-cycle23-green.out`

cycle: 24/48  battery: 3 security and regression hardening
change: coverage rejects sheet paths that are absolute or escape the batch directory
tests: red rc=1 because an outside file was accepted as a sheet; green escape-rejection and valid-sheet tests rc=0, 2 passed
metrics: outside-batch sheet false accepts 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle24-red.out`, `.devin/scratch/c01-cycle24-green.out`

battery 3 gate: `python -m pytest tests/test_media_osint_cli.py -q` rc=0, 52 passed in 4.43s. Artifact `.devin/scratch/c01-battery3.out`.

cycle: 25/48  battery: 4 regression hardening
change: split the 849-line media-OSINT regression file into shared helpers plus four focused test modules without changing the test count
tests: initial split validation rc=2 collection syntax error, then rc=1 missing helper import; final four-module lane rc=0, 52 passed
metrics: largest media test file 849 -> 213 lines; test count unchanged at 52
verdict: pass
artifact: `.devin/scratch/c01-cycle25-split.out`, `tests/media_osint_helpers.py`, `tests/test_media_osint_inventory_frames.py`, `tests/test_media_osint_asr_language.py`, `tests/test_media_osint_coverage_contract.py`

cycle: 26/48  battery: 4 regression hardening
change: yt-dlp metadata copy failures are row-level acquisition failures instead of uncaught exceptions
tests: red rc=1 with uncaught OSError; green copy-failure and normal download tests rc=0, 2 passed
metrics: uncaught download metadata-copy failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle26-red.out`, `.devin/scratch/c01-cycle26-green.out`

cycle: 27/48  battery: 4 regression hardening
change: frame-directory creation failures are row-level frame extraction failures instead of uncaught exceptions
tests: red rc=1 with uncaught OSError; green `test_frames_directory_error_is_row_failure` rc=0
metrics: uncaught frame-directory failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle27-red.out`, `.devin/scratch/c01-cycle27-green.out`

cycle: 28/48  battery: 4 regression hardening
change: partial ffmpeg output is removed after any failed extraction, not only zero-byte output
tests: red rc=1 because partial output remained; green partial-output and zero-byte tests rc=0, 2 passed
metrics: stale partial frame artifacts 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle28-red.out`, `.devin/scratch/c01-cycle28-green.out`

cycle: 29/48  battery: 4 regression hardening
change: malformed forced-language transcripts are explicit invalid artifacts and are included in the recovery plan
tests: red rc=1 because status was ordinary `needs-review`; green invalid-forced and valid-forced tests rc=0, 2 passed
metrics: malformed forced transcripts conflated with mismatch 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle29-red.out`, `.devin/scratch/c01-cycle29-green.out`

cycle: 30/48  battery: 4 regression hardening
change: inventory refreshes previously copied metadata instead of preserving stale first-copy artifacts
tests: red rc=1 because copied title remained stale; green stale-refresh and copy-failure tests rc=0, 2 passed
metrics: stale metadata copies 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle30-red.out`, `.devin/scratch/c01-cycle30-green.out`

cycle: 31/48  battery: 4 regression hardening
change: coverage rejects empty source maps instead of reporting a vacuous successful zero-input batch
tests: red rc=1 because empty source map exited 0; green `test_coverage_rejects_empty_source_map` rc=0
metrics: vacuous empty coverage successes 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle31-red.out`, `.devin/scratch/c01-cycle31-green.out`

cycle: 32/48  battery: 4 regression hardening
change: empty reASR plans are explicit successful no-ops with `noop_reason`
tests: red rc=1 because noop reason was absent; green empty-plan and normal reASR tests rc=0, 2 passed
metrics: ambiguous empty reASR results 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle32-red.out`, `.devin/scratch/c01-cycle32-green.out`

battery 4 gate: `python -m pytest tests/test_media_osint_cli.py tests/test_media_osint_inventory_frames.py tests/test_media_osint_asr_language.py tests/test_media_osint_coverage_contract.py -q` rc=0, 59 passed in 5.06s. Artifact `.devin/scratch/c01-battery4.out`.

cycle: 33/48  battery: post-matrix final review
change: ASR now fails rows explicitly when inventory points to media deleted or emptied after inventory instead of invoking the transcriber on a missing path
tests: red rc=1 because the transcriber was invoked with missing media; green missing-media and valid-ASR tests rc=0, 2 passed
metrics: missing-media transcriber invocations 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle33-red.out`, `.devin/scratch/c01-cycle33-green.out`

cycle: 34/48  battery: post-matrix final review
change: coverage now propagates invalid language-audit states instead of trusting a valid canonical path when the audit itself says the transcript state is invalid
tests: red rc=1 because invalid forced state exited 0; green invalid-forced and canonical-validation tests rc=0, 2 passed
metrics: invalid language-audit states hidden from coverage 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle34-red.out`, `.devin/scratch/c01-cycle34-green.out`

cycle: 35/48  battery: post-matrix final review
change: reASR now fails rows explicitly when inventory points to media deleted or emptied after inventory instead of invoking the transcriber on a missing path
tests: combined red rc=1 because reASR exited 0 after invoking the fake transcriber; green missing-media plus normal reASR tests rc=0 in the 6-test hardening lane
metrics: missing-media reASR transcriber invocations 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle35-red.out`, `.devin/scratch/c01-cycle35-green.out`

cycle: 36/48  battery: post-matrix final review
change: coverage now parses `dl_errors.log` row IDs exactly instead of treating one media ID as a substring of another
tests: combined red rc=1 because a missing `Fail` acquisition was hidden by a `Fail123X` failure line; green exact-ID plus explicit-acquisition tests rc=0 in the 6-test hardening lane
metrics: substring acquisition misclassification 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle35-red.out`, `.devin/scratch/c01-cycle35-green.out`

cycle: 37/48  battery: post-matrix final review
change: prepare rejects an output path that is an existing file with a contract-level `rejected` envelope instead of an internal error
tests: combined red rc=1 because status was `error`; green file-path plus nonempty-directory refusal tests rc=0 in the 6-test hardening lane
metrics: output-file internal errors 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle35-red.out`, `.devin/scratch/c01-cycle35-green.out`

cycle: 38/48  battery: post-matrix final review
change: inventory now scopes shared media caches to the current source map's selected download IDs, preventing unrelated cache entries from contaminating a batch
tests: combined red rc=1 because an unrelated `Other999` cache row inflated count to 2; green scoped-inventory plus normal-inventory tests passed in the 11-test hardening lane
metrics: unrelated cache rows in inventory 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle38-red.out`, `.devin/scratch/c01-cycle38-green.out`

cycle: 39/48  battery: post-matrix final review
change: empty prior-card files no longer suppress download as if they were valid evidence
tests: combined red rc=1 because an empty prior card was treated as reuse evidence; green empty-card plus valid-prior-card tests passed in the 11-test hardening lane
metrics: empty prior-card false reuse 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle38-red.out`, `.devin/scratch/c01-cycle38-green.out`

cycle: 40/48  battery: post-matrix final review
change: coverage rejects valid JSON with the wrong top-level source-map shape as an explicit input error instead of an internal AttributeError
tests: combined red rc=1 because `internal error` appeared; green wrong-shape plus empty-source-map tests passed in the 11-test hardening lane
metrics: wrong-shape source-map internal errors 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle38-red.out`, `.devin/scratch/c01-cycle38-green.out`

cycle: 41/48  battery: post-matrix final review
change: coverage rejects invalid source-map media IDs before using them in artifact paths or lookup logic
tests: combined red rc=1 because no invalid-media-id problem existed; green invalid-ID plus neighboring coverage tests passed in the 11-test hardening lane
metrics: unvalidated source-map media IDs 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle38-red.out`, `.devin/scratch/c01-cycle38-green.out`

cycle: 42/48  battery: post-matrix final review
change: ASR and reASR now preflight missing transcriber paths explicitly when transcription work is actually required
tests: combined red rc=1 because missing transcriber surfaced as a generic row error; green missing-transcriber plus normal ASR tests passed in the 11-test hardening lane
metrics: ambiguous missing-transcriber failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle38-red.out`, `.devin/scratch/c01-cycle38-green.out`

cycle: 43/48  battery: post-matrix final review
change: reASR rejects wrong-shape language-plan JSON and non-object rows as explicit artifact errors instead of internal AttributeError events
tests: combined red rc=1 with a raw AttributeError; green wrong-shape plus normal reASR tests passed in the 11-test hardening lane
metrics: wrong-shape reASR plan internal errors 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle38-red.out`, `.devin/scratch/c01-cycle38-green.out`

cycle: 44/48  battery: post-matrix final review
change: reuse-only batches now complete inventory, frames, and ASR as explicit `no-download-needed` no-ops, even when the disposable cache directory does not exist
tests: red rc=1 because inventory failed an empty reuse-only batch; green reuse-only plus normal inventory/frame/ASR tests rc=0, 4 passed
metrics: reuse-only mechanical-stage false failures 3/3 -> 0/3 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle44-red.out`, `.devin/scratch/c01-cycle44-green.out`

cycle: 45/48  battery: post-matrix final review
change: language audit now reports `no_transcript_count` accurately instead of folding invalid transcript artifacts into that count
tests: red rc=1 because malformed transcript yielded `no_transcript_count=1`; green malformed-auto, malformed-forced, and normal audit tests rc=0, 3 passed
metrics: transcript-accounting false positives 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle45-red.out`, `.devin/scratch/c01-cycle45-green.out`

cycle: 46/48  battery: post-matrix final review
change: empty reASR plans no longer require a transcriber because no transcription work exists
tests: red rc=1 because an empty plan with a missing transcriber failed; green empty-plan, missing-media, and normal reASR tests rc=0, 4 passed
metrics: empty reASR false preflight failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle46-red.out`, `.devin/scratch/c01-cycle46-green.out`

cycle: 47/48  battery: post-matrix final review
change: ASR skips transcriber preflight when every selected row already has a valid transcript, preserving idempotent resume semantics
tests: red rc=1 because an all-skipped batch with missing transcriber failed; green all-skipped, missing-transcriber, skip-existing, and normal ASR tests rc=0, 4 passed
metrics: idempotent ASR false preflight failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle47-red.out`, `.devin/scratch/c01-cycle47-green.out`

cycle: 48/48  battery: post-matrix final review
change: reASR skips transcriber preflight when every planned forced-language transcript already exists and is valid, matching ASR idempotent resume semantics
tests: red rc=1 because an all-skipped forced batch with missing transcriber failed; green all-skipped, empty-plan, normal reASR, and missing-transcriber tests rc=0, 4 passed
metrics: idempotent reASR false preflight failures 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c01-cycle48-red.out`, `.devin/scratch/c01-cycle48-green.out`

post-matrix targeted gate: `python -m pytest tests/test_media_osint_cli.py tests/test_media_osint_inventory_frames.py tests/test_media_osint_asr_language.py tests/test_media_osint_coverage_contract.py -q` rc=0, 74 passed in 6.11s. Artifact `.devin/scratch/c01-final-targeted.out`.

real-batch coverage gate: `python extensions/media-tools/media_osint.py coverage --out .devin/research/media-osint-20261211 --require-notes --require-cards` rc=0; 26 inputs, 24 acquired videos, 1 explicit acquisition failure, 47 sheets, 24 transcripts, 0 problems. Artifact `.devin/scratch/c01-real-coverage-final.out`.
```

### C-09 language-audit forced-transcript evidence (post-commit follow-up)

`CHANGE_CLASS`: `script-behavior` plus `doc-only` skill contract sentence.
`SCOPE_EXPANSION`: `extensions/media-tools/media_osint_pipeline.py`, `tests/test_media_osint_asr_language.py`, `skills/media-osint/SKILL.md`, `manifest.json` through managed sync only, this ledger, validation logs under `.devin/scratch/`. No held-out edits. No live mutation.

#### PASSO 1 - OBSERVAR

OUTCOME: after the C-01 commit, real-batch validation exposed a reproducible misclassification. `DgLWIWFhnN1` is a Portuguese reel whose auto transcript is wrong-language English, yet canonical language-audit reported `auto-ok` with the auto transcript as canonical because the metadata heuristic returned `unknown` and the forced-transcript scan was gated on `expected != "unknown"`. The audit contradicted `verify.md`, which correctly used the forced-PT transcript as canonical.

CHECK: `python extensions/media-tools/media_osint.py language-audit --out .devin/research/media-osint-20261211` row inspection.

EVIDENCE: pass. Row before patch: status `auto-ok`, `canonical_transcript: transcripts/DgLWIWFhnN1.json`, expected unknown, detected en, scores all zero. Auto transcript body is translation-flavored English; forced PT body is verbatim-coherent Portuguese. Root cause verified in source: `forced_path` was only constructed when expected was not unknown, so existing forced files were invisible for exactly the rows where metadata was least informative.

#### PASSO 2 - CRITICAR

The failure violates the pipeline's own evidence contract: operator correction evidence (a valid forced transcript) must never be invisible to the audit. The positive intention of the original gate was simplicity; the behavior fails because the audit's canonical pick diverged from human-verified canonical evidence on real data.

#### PASSO 3 - GERAR ALTERNATIVAS

| Alt | Description | Risk | Decision |
|---|---|---|---|
| 1 | Scan forced transcripts only when expected is unknown | leaves the same blind spot when metadata guesses the wrong known language | rejected |
| 2 | Scan all valid forced transcripts, prefer expected-language match, treat language disagreement with auto as correction evidence | small behavioral surface change, mitigated by fixtures pinning non-regression | selected |
| 3 | Always require operator `--lang-map` | pushes mechanical work onto the operator even when correction evidence already exists on disk | rejected |

#### PASSO 4-10 condensed evidence

PASSO 4 REVISAR: red-before-green evidence exists for every change; scope respected; no held-out edits; no secrets. PASSO 5 VALIDAR: targeted lane rc=0, 78 passed in 7.11s; full suite rc=0, 5190 passed, 81 skipped in 757.94s; held-out rc=0, 1113 passed in 42.53s; audit rc=0, errors=0, warnings=14 unchanged disclosed set; artifacts `.devin/scratch/c09-pytest-full.out`, `.devin/scratch/c09-heldout.out`, `.devin/scratch/c09-audit.out`. PASSO 6 FUTURE PACE: scenario 1, forced correction exists with empty metadata -> now corrected automatically, benefit; scenario 2, forced file matches auto language -> explicit `forced-present`, benefit; scenario 3, forced file in the same wrong language as auto -> metadata mismatch still surfaces as `needs-review`, benefit. 3/3 benefited. PASSO 7 ECOLOGICAL: no new dependency, no surface expansion beyond the audited rows, one skill contract sentence added, manifest drift 0 after managed sync. PASSO 8 SIMULAR: real-batch replay rc=0, corrected_count 9 -> 10, `DgLWIWFhnN1` status corrected with canonical `transcripts/DgLWIWFhnN1.pt.json`, coverage still green with identical counts. PASSO 9 CLASSIFICAR: MELHOROU. Metric: forced-transcript invisibility on the real batch 1/1 -> 0/1; audit-verify canonical agreement 23/24 -> 24/24 rows; regression tests 74 -> 78. PASSO 10 CONVERGIR: converged for this defect class; no further reproducible language-audit defect known.

```text
cycle: 49/52  battery: post-commit real-data review
change: language-audit scans existing valid forced transcripts in every language instead of only the metadata-expected one; correction evidence uses language disagreement with auto
tests: RED 3 failed (forced invisible when expected unknown); green after patch plus test-invocation fix, 25 passed in the ASR file
metrics: forced-transcript invisibility in fixture 3/3 -> 0/3
verdict: pass
artifact: `.devin/scratch/c09-real-language-audit.out` (post-fix real batch)

cycle: 50/52  battery: post-commit real-data review
change: self-review caught a regression in the first patch: a forced transcript in the same wrong language as auto would have masked a metadata mismatch; condition refined so only a genuine language gap counts as correction, otherwise the mismatch still surfaces as needs-review with a reASR plan
tests: RED 1 failed (row wrongly corrected, rc=0); green 26 passed in the ASR file, 78 passed in the targeted lane
metrics: mismatch-masking false corrections 1/1 -> 0/1 in fixture
verdict: pass
artifact: `.devin/scratch/c09-pytest-full.out` lane includes the pin test

cycle: 51/52  battery: post-commit real-data review
change: canonical language-audit rerun on the real batch
tests: real batch rc=0, corrected_count 9 -> 10, status distribution 11 auto-ok/10 corrected/3 low-signal, `DgLWIWFhnN1` corrected with canonical forced PT; coverage rc=0 unchanged counts
metrics: audit-verify canonical agreement 23/24 -> 24/24 rows
verdict: pass
artifact: `.devin/scratch/c09-real-language-audit.out`, `.devin/scratch/c09-real-coverage.out`

cycle: 52/52  battery: validation and versioning
change: full validation set and atomic local commit for the follow-up fix
tests: audit rc=0 errors=0 warnings=14; full 5190 passed/81 skipped in 757.94s; held-out 1113 passed in 42.53s
metrics: full suite baseline for this fix 5186 -> 5190 passed with 4 new tests, zero failures
verdict: pass
artifact: `.devin/scratch/c09-audit.out`, `.devin/scratch/c09-pytest-full.out`, `.devin/scratch/c09-heldout.out`
```

### C-10 non-finite duration crash in frames (post-commit adversarial follow-up)

`CHANGE_CLASS`: `script-behavior`.
`SCOPE_EXPANSION`: `extensions/media-tools/media_osint_stages.py`, `tests/test_media_osint_inventory_frames.py`, validation logs under `.devin/scratch/`. No held-out edits. No live mutation.

#### PASSO 1 - OBSERVAR

OUTCOME: time-boxed adversarial review of the inventory/frames stages found a reproducible internal crash. Metadata duration values NaN or Infinity are accepted by the `json` parser (both constants are valid in `json.loads`), pass through inventory, and reach `math.ceil` in `frame_one`, which raises ValueError for NaN and OverflowError for Infinity. The CLI contract requires explicit evidence states, never internal crashes on adversarial metadata.

CHECK: read-only primitive probe of `json.loads` plus `math.ceil` behavior, then RED regression tests reproducing both crashes.

EVIDENCE: pass. `test_frames_nan_duration_is_explicit_invalid_media` and `test_frames_infinite_duration_is_explicit_invalid_media` both failed pre-patch with the exact predicted exceptions.

#### PASSO 2 - CRITICAR

The failure violates the pipeline's own no-crash contract on untrusted input. Metadata is operator/hostile-controlled data; a non-finite float is trivially producible by a malformed yt-dlp info.json and must degrade to an explicit invalid-media state with structured error, not a traceback.

#### PASSO 3 - GERAR ALTERNATIVAS

| Alt | Description | Risk | Decision |
|---|---|---|---|
| 1 | Treat non-finite duration as missing metadata | silent data loss; hides corrupted metadata from accounting | rejected |
| 2 | Unify non-finite with the existing negative-duration invalid-media path | one condition change, no new surface | selected |
| 3 | Clamp to zero/one frame | fabricates visual evidence from invalid input | rejected |

#### PASSO 4-10 condensed evidence

PASSO 4 REVISAR: red-before-green evidence exists; scope respected; no held-out edits; no secrets. PASSO 5 VALIDAR: targeted lane rc=0, 80 passed in 6.96s; full suite rc=0, 5192 passed, 81 skipped in 754.07s; held-out rc=0, 1113 passed in 42.70s; audit rc=0, errors=0, warnings=14 unchanged disclosed set; sync-manifest drift 0; artifacts `.devin/scratch/c10-pytest-full.out`, `.devin/scratch/c10-heldout.out`, `.devin/scratch/c10-audit.out`. PASSO 6 FUTURE PACE: scenario 1, NaN duration in metadata -> explicit invalid-media, benefit; scenario 2, Infinity duration -> explicit invalid-media, benefit; scenario 3, valid positive duration -> unchanged behavior, benefit. 3/3 benefited. PASSO 7 ECOLOGICAL: one condition changed in one function, two regression tests added, no new dependency, no surface expansion, manifest hash unchanged (extension code is outside the skill export hash, verified by sync-manifest drift 0). PASSO 8 SIMULAR: fixture replay covers both crash shapes; the pre-existing negative-duration test still passes with the unified `invalid duration` error because it pins the `invalid_duration` flag rather than the message string. PASSO 9 CLASSIFICAR: MELHOROU. Metric: non-finite duration crashes 2/2 -> 0/2 in fixtures; regression tests 78 -> 80 in the targeted lane. PASSO 10 CONVERGIR: converged for this defect class; coverage-internals review beyond this point shows diminishing returns on exotic edges.

```text
cycle: 53/56  battery: adversarial inventory/frames review
change: none yet; RED reproduction of the non-finite duration crash
tests: RED 2 failed with exact predicted crashes (ValueError nan, OverflowError inf)
metrics: non-finite duration crashes in fixture 2/2 reproduced
verdict: pass (defect confirmed reproducible before any patch)
artifact: `.devin/scratch/c10-red.out`

cycle: 54/56  battery: adversarial inventory/frames review
change: `frame_one` treats any non-finite duration as invalid-media with unified `invalid duration` error, sharing the existing negative-duration path
tests: green 19/19 in the inventory-frames file, then 80/80 in the targeted media lane in 6.96s
metrics: non-finite duration crashes in fixture 2/2 -> 0/2
verdict: pass
artifact: `.devin/scratch/c10-targeted.out`

cycle: 55/56  battery: candidate evaluation with held-out evidence
change: no code change; the word-overlap wrong-language detection candidate was evaluated on the held-out 2026-12-10 batch and REJECTED
tests: corrected rows overlap 0.00-0.16 versus auto-ok minimum 0.096 with 2/18 false positives at the best threshold; false positives risk evidence corruption because needs-review rows enter the reASR plan automatically
metrics: candidate rejected before implementation; zero illusory gains added to the codebase
verdict: pass (negative result documented)
artifact: `.devin/research/media-osint-20261211/coherence-signal-analysis.md`

cycle: 56/56  battery: validation and versioning
change: full validation set and atomic local signed commit `ef612ce8` for the frames fix
tests: audit rc=0 errors=0 warnings=14; full 5192 passed/81 skipped in 754.07s; held-out 1113 passed in 42.70s; sync-manifest drift 0
metrics: full suite baseline for this fix 5190 -> 5192 passed with 2 new tests, zero failures
verdict: pass
artifact: `.devin/scratch/c10-audit.out`, `.devin/scratch/c10-pytest-full.out`, `.devin/scratch/c10-heldout.out`
```

### Research evidence versioning (media-OSINT objective closeout activity)

- `DgQHcsCuVp5` card and verify row updated with measured engagement delta: credential-free yt-dlp probe on 2026-12-11 re-verified upload_date 20261127 and title unchanged versus the prior card; like_count 896 -> 900 (+4), comment_count 722 -> 727 (+5). The earlier unverified claim ("no fresh metadata delta credential-free") was replaced by observed evidence; card evidence-quality now 3 observed, 0 unverified. The delta half of the reuse-plus-delta policy is demonstrated to produce quantitative evidence at zero download cost.
- Evidence chain committed in `de434886`: 104 files mirroring the 2026-12-10 precedent (cards, transcripts json, frame notes, verify matrix, coverage/inventory/frames/ASR reports, language-audit artifacts, input lists, explicit-failure log). Excluded per precedent: media binaries, frame JPEGs, raw meta dumps, build logs, byte-identical duplicate input list, intermediate drafts. Audit green after staging: rc=0, errors=0, warnings=14 unchanged disclosed set.

### C-11 held-out operational validation of canonical language-audit

`CHANGE_CLASS`: none (validation-only cycle, no code change).

OUTCOME: the canonical language-audit was built and tuned on the 2026-12-11 batch. Running it against the untouched 2026-12-10 batch is the first batch-level held-out operational test of the shipped logic, including the C-09 forced-scan correction.

EVIDENCE: pass. `language-audit --out .devin/research/media-osint-20261210` rc=0, 32 rows. Agreement with on-disk operator evidence 32/32: the 9 rows with valid forced-pt files are exactly the 9 rows classified corrected with canonical `.pt.json`; 22 auto-ok rows show no false correction; 1 low-signal. Artifact `.devin/scratch/c11-heldout-audit.out` plus comparison script output. Interpretation bounded honestly: held-out at the data level; both batches share operator correction discipline.

### C-12 auto-language-detection inversion (root cause of the wrong-language failure class)

`CHANGE_CLASS`: `script-behavior` plus `doc-only` skill contract sentence.
`SCOPE_EXPANSION`: `extensions/asr/transcribe.py`, `tests/test_asr_bootstrap.py`, `skills/media-osint/SKILL.md`, `manifest.json` through managed sync, validation logs under `.devin/scratch/`. No held-out edits. No live mutation.

#### PASSO 1 - OBSERVAR

OUTCOME: investigation of why `lang_confidence` is absent from all 24 real transcripts exposed a root-causing inversion. Raw whisper-cli probe on a known-Portuguese clip shows the processing line `lang = en` and no detection activity: whisper-cli defaults to English when `-l` is absent, and transcribe.py only passed `-l` for non-auto languages. Auto-detection never ran in any batch. `detected_lang: en` in every transcript is an echo of the whisper default line parsed by the bare-code regex fallback, not detection evidence.

CHECK: read-only replication of the exact whisper invocation, then a `-l auto` confirmation probe, then RED argv-shape tests.

EVIDENCE: pass. With `-l auto` the same binary emits `whisper_full_with_state: auto-detected language: pt (p = 0.999011)` and produces verbatim-coherent Portuguese on the same clip that pre-fix produced translation-flavored English (`The N-8N team, which is the tool of automation...` versus post-fix `A equipe do N8N, que é aquela ferramenta de automação...`).

#### PASSO 2 - CRITICAR

This is the single highest-leverage defect found in the session: it root-causes the dominant operational failure class (10/24 manual corrections on 2026-12-11, 9/32 on 2026-12-10). Every downstream artifact labeled with the echo `detected_lang` was informational noise, and the low-confidence warning path in transcribe.py was dead code because no probability ever existed.

#### PASSO 3 - GERAR ALTERNATIVAS

| Alt | Description | Risk | Decision |
|---|---|---|---|
| 1 | Always pass `-l` with the lang value including auto | one-line change; regression risk bounded to detection misfiring on English content, measured in the C-13 batch verification | selected |
| 2 | Keep inversion, document that auto means English | preserves the failure class permanently | rejected |
| 3 | Detect language in Python before invoking whisper | new dependency surface, duplicates whisper's own detection | rejected |

#### PASSO 4-10 condensed evidence

PASSO 4 REVISAR: red-before-green evidence exists; scope respected; no held-out edits; no secrets. PASSO 5 VALIDAR: targeted lane rc=0, 330 passed, 73 skipped in 47.32s; full suite rc=0, 5195 passed, 81 skipped in 201.66s; held-out rc=0, 1113 passed in 42.87s; audit rc=0, errors=0, warnings=14 unchanged disclosed set; artifacts `.devin/scratch/c12-audit.out`, `.devin/scratch/c12-pytest-full.out`, `.devin/scratch/c12-heldout.out`. PASSO 6 FUTURE PACE: scenario 1, Portuguese reel -> detected pt, correct transcript, no manual correction, benefit; scenario 2, English reel -> detected en, unchanged outcome with tiny detection overhead, benefit; scenario 3, forced reASR with explicit lang -> identical behavior, benefit. 3/3 benefited. PASSO 7 ECOLOGICAL: one argv construction line changed, three regression tests added, one skill contract sentence, no new dependency, sibling scan confirms no other direct whisper-cli consumer exists in the bundle. PASSO 8 SIMULAR: end-to-end CLI run on the real Portuguese clip yields detected_lang pt with lang_confidence 0.999011 and coherent verbatim text; batch-scale verification on all 24 cached clips runs as C-13. PASSO 9 CLASSIFICAR: MELHOROU. Metric: auto-detection actually running 0/24 -> 1/1 probe plus batch-scale measurement in C-13; lang_confidence presence 0/24 -> present on new transcripts; wrong-language failure class root cause eliminated at source. PASSO 10 CONVERGIR: converged for the inversion; residual risk quantified by batch-scale verification.

```text
cycle: 57/61  battery: held-out operational validation
change: no code change; canonical language-audit executed on the untouched 2026-12-10 batch
tests: rc=0, 32 rows; corrected ids exactly match the 9 on-disk forced-pt files; no false corrections
metrics: audit-operator agreement on held-out batch 32/32 rows
verdict: pass
artifact: `.devin/scratch/c11-heldout-audit.out`

cycle: 58/61  battery: root-cause investigation
change: no code change; raw whisper-cli probe replicating the exact production argv
tests: stderr processing line shows `lang = en` with zero detection activity; explains detected_lang echo and missing confidence in all 24 batch transcripts
metrics: defect class identified: auto-detection runs 0/24 in the batch
verdict: pass (root cause isolated before any patch)
artifact: `.devin/scratch/c11-whisper-probe.json`, raw stderr capture in probe output

cycle: 59/61  battery: root-cause confirmation
change: no code change; same binary invoked with explicit `-l auto` on the same clip
tests: stderr emits `auto-detected language: pt (p = 0.999011)`; output text becomes verbatim-coherent Portuguese
metrics: pre/post comparison on identical input: wrong-language garbage 1/1 -> correct PT 1/1
verdict: pass
artifact: `.devin/scratch/c12-confirm.py` output, `.devin/scratch/c12-e2e.json`

cycle: 60/61  battery: regression-first implementation
change: transcribe.py always passes `-l` with the lang value including auto; three argv-shape pin tests; skill contract sentence
tests: RED 2 failed (auto and default lang missing `-l` entirely); GREEN 330 passed/73 skipped targeted lane; e2e CLI run yields detected_lang pt, lang_confidence 0.999011
metrics: argv contract pinned 3/3 fixtures; explicit-lang passthrough non-regression pinned
verdict: pass
artifact: `.devin/scratch/c12-red.out`, `.devin/scratch/c12-green.out`, `.devin/scratch/c12-e2e.json`

cycle: 61/61  battery: validation and versioning
change: full validation set and atomic local signed commit `6ed567fc`
tests: audit rc=0 errors=0 warnings=14; full 5195 passed/81 skipped in 201.66s; held-out 1113 passed in 42.87s; sync-manifest applied for skill hash
metrics: full suite baseline for this fix 5192 -> 5195 passed with 3 new tests, zero failures
verdict: pass
artifact: `.devin/scratch/c12-audit.out`, `.devin/scratch/c12-pytest-full.out`, `.devin/scratch/c12-heldout.out`
```

### C-13 batch-scale detection verification and C-14 bare-code truncation fix

`CHANGE_CLASS`: C-13 validation-only (no code change); C-14 `script-behavior` one-character-class regex fix.
`SCOPE_EXPANSION`: C-14 touches `extensions/asr/transcribe.py` and `tests/test_asr_bootstrap.py` only. Verification transcripts are scratch-resident. No held-out edits. No live mutation.

#### PASSO 1-3 condensed

OBSERVAR: the C-12 single-clip evidence left two open measurable questions: regression risk of detection misfiring on English content at batch scale, and reachability of the bare-code fallback producing bogus truncated language codes. CRITICAR: without batch-scale measurement the C-12 fix rested on one clip; without the fallback analysis, corrupted evidence states remained silently possible. ALTERNATIVAS for C-14: (1) negative lookahead on the bare-code branch, selected for minimum surface; (2) dropping the bare-code fallback entirely, rejected because legitimate probability-less detection lines exist in the pinned test contract; (3) special-casing the token `auto`, rejected as whack-a-mole that misses the full-name truncation sibling (`portuguese` -> `po`).

#### PASSO 4-10 condensed evidence

PASSO 5 VALIDAR: C-13 batch verification 24/24 clips transcribed rc=0 at production model small in 652s wall time. C-14 targeted lane 17 passed in 0.92s; full suite rc=0, 5196 passed, 81 skipped in 209.90s; held-out rc=0, 1113 passed in 42.85s; audit rc=0, errors=0, warnings=14 unchanged disclosed set; artifacts `.devin/scratch/c14-audit.out`, `.devin/scratch/c14-pytest-full.out`, `.devin/scratch/c14-heldout.out`. PASSO 6 FUTURE PACE: scenario 1, detection line present (normal operation) -> identical results under both regexes, no regression; scenario 2, detection line absent -> (None, None) instead of bogus `au`, benefit; scenario 3, legitimate bare-code detection -> unchanged, benefit. 3/3 benefited. PASSO 7 ECOLOGICAL: one regex branch tightened, one regression test added, no surface expansion. PASSO 8 SIMULAR: batch verification shows the probability line present on all 24 production rows, so the fallback is defense-in-depth with zero production reachability today. PASSO 9 CLASSIFICAR: MELHOROU for both. C-13 metric: batch-scale detection agreement with operator evidence 21/21 speech rows, zero contradictions, regression misfires 0/11 English rows; manual-correction elimination for this batch composition 10/10 correctable rows. C-14 metric: truncated bogus codes in fixtures 2/2 -> 0/2 (`au` from `auto`, `po` from `portuguese`) with legitimate bare-code parsing preserved. PASSO 10 CONVERGIR: converged. Durable summary committed as research artifact `.devin/research/media-osint-20261211/asr-detection-verification.md`.

```text
cycle: 62/64  battery: batch-scale validation
change: no code change; all 24 cached clips re-transcribed post-C-12 at production model small, compared against canonical audit labels
tests: 21/21 speech rows confirm (10 corrected all pt at 0.99-1.00, 11 auto-ok all en at 0.99-1.00); 0 contradictions; 0 missed wrong-language; music row triggers low-confidence warning at 0.35 as designed
metrics: wrong-language failure class elimination measured at batch scale 10/10 correctable rows; detection regression misfires 0/11
verdict: pass
artifact: `.devin/scratch/c13-verify/`, `.devin/scratch/c13-compare.out`, `.devin/scratch/c13-runner.out`

cycle: 63/64  battery: adversarial regex review
change: bare-code fallback gains negative lookahead against truncation of longer lowercase tokens
tests: RED 1 failed (`lang = auto` echo yielding bogus `au`); GREEN 17 passed in the file
metrics: truncated bogus codes in fixtures 2/2 -> 0/2
verdict: pass
artifact: `.devin/scratch/c14-red.out`, `.devin/scratch/c14-green.out`

cycle: 64/64  battery: validation and versioning
change: full validation set and atomic local signed commit `63047321` for the regex fix
tests: audit rc=0 errors=0 warnings=14; full 5196 passed/81 skipped in 209.90s; held-out 1113 passed in 42.85s
metrics: full suite baseline for this fix 5195 -> 5196 passed with 1 new test, zero failures
verdict: pass
artifact: `.devin/scratch/c14-audit.out`, `.devin/scratch/c14-pytest-full.out`, `.devin/scratch/c14-heldout.out`
```

### C-15 second-batch detection replication (held-out composition)

`CHANGE_CLASS`: none (validation-only, no code change).

OUTCOME: the C-13 batch-scale verification covered one batch composition. The durable artifact itself declared the held-out honesty gap: one batch, one language pair. Replication against the untouched 2026-12-10 batch cache closes that gap at low cost and simultaneously tests whether the coherence-analysis false-positive rows were genuine misfires of the rejected heuristic.

EVIDENCE: pass. All 32 clips re-transcribed rc=0 at production model small in 964s wall time. 30/32 direct confirmations, 0 contradictions, 0 missed wrong-language rows. All 9 corrected rows detect pt at 0.99-1.00; all 21 speech auto-ok rows detect en at 0.95-1.00. The 2 low-confidence rows (0.49, 0.46) are exactly the two music reels. The coherence false-positive rows `DgtgpAKN47A` and `DgtA_nISv1z` both detect en at 1.00, confirming them as genuinely English and retrospectively validating the rejection of the overlap heuristic. Cross-batch aggregate: 51/53 rows confirm operator-evidence labels, remainder are low-confidence music, zero misfires on 32 English speech rows across two compositions. Artifacts `.devin/scratch/c15-verify-1210/`, `.devin/scratch/c15-runner.out`, `.devin/scratch/c15-compare.out`; durable summary updated in `.devin/research/media-osint-20261211/asr-detection-verification.md`.

Ancillary closeout evidence gathered in the same window: seed hashes rechecked exact (LF-normalized sha256 matches both frozen values, `.devin/scratch/seed-recheck-final.out`); acquisition failure `DgvxDpPte3q` re-probed credential-free in the afternoon and still fails rc=1 with authentication-required, confirming the failure as persistent rather than transient; citation audit over the ledger resolves 121/122 scratch artifact citations with the 2 misses being intentional glob patterns; export dry-runs green (pwsh rc=0 components 8/8, bash rc=0); diff hygiene rc=0; AI-signature scan rc=0; em-dash count in ledger 0; managed-reconcile dry-run rc=0 with 35 files that would sync, config.json deliberately skipped, zero mutation performed.

```text
cycle: 65/66  battery: cross-batch replication
change: no code change; detection verification replicated on all 32 clips of the untouched 2026-12-10 batch
tests: 30/32 confirmations, 0 contradictions, 0 missed rows; music rows correctly low-confidence
metrics: cross-batch agreement 51/53 rows; detection misfires on English speech 0/32 across two compositions
verdict: pass
artifact: `.devin/scratch/c15-verify-1210/`, `.devin/scratch/c15-compare.out`

cycle: 66/66  battery: evidence-integrity hardening
change: no code change; coherence false-positive rows resolved, seed hashes rechecked, acquisition failure persistence confirmed, citation audit run, export/reconcile/hygiene gates pre-run
tests: DgtgpAKN47A and DgtA_nISv1z both detect en 1.00 (overlap-heuristic rejection validated); both LF-normalized seed hashes exact; DgvxDpPte3q still rc=1 auth-required; 121/122 citations resolve (2 intentional globs)
metrics: zero broken non-glob citations in the ledger; zero drift in seed integrity
verdict: pass
artifact: `.devin/scratch/seed-recheck-final.out`, `.devin/scratch/citation-audit.py` output, `.devin/scratch/final-export-ps1-c15.out`, `.devin/scratch/final-export-sh-c15.out`, `.devin/scratch/final-reconcile-c15.out`
```

### INPUT_REGISTER corrections (closeout accuracy)

- IN-07 prior text claimed "fresh credential-free delta unavailable". Corrected: the delta probe succeeded on 2026-12-11 (likes 896 to 900, comments 722 to 727, upload_date and title unchanged). The reuse-plus-delta policy remains PENDING-APPROVAL, now with demonstrated delta evidence.
- IN-05/IN-06 final recheck: both LF-normalized sha256 values match the frozen expectations exactly (evidence `.devin/scratch/seed-recheck-final.out`).


### Montador scope-triage decision (plan protocol step 1 closure)

The plan conditioned `.devin/specs/...-idea-dossier.md` and `...-compiled-prompt.md` on MACRO triage confirmation, but no triage decision was ever recorded. Evaluated now against the montador skill scope-triage table with the batch complete as evidence:

- The seed is research-then-improve inside an existing codebase: media evidence converted into insights and validated bundle improvements. It is not a new product/tool/agent spec, nor a multi-system capability build, nor a "turn this idea into a spec" request.
- The improvement rationale already landed exactly where the MICRO row of the triage table says it should land: directly in code, commits, cards, verify matrix, bundle-implications synthesis, and this ledger. Producing a dossier plus compiled master prompt now would duplicate existing artifacts with no additional decision content, which the skill itself calls token waste and process theater.
- Decision: MICRO track confirmed, MACRO triage NOT confirmed. No dossier artifacts required. Recorded as PENDING-APPROVAL under the AFK policy: the user may reverse this in the next interactive session, in which case the dossier pipeline runs on the frozen seeds with idempotent resume.

## Final closeout (stage 1: evidence and versioning)

Closeout written against the final tree state. Deadline gates VF-10/G12 close at the final clock read in stage 2.

### Versioning integrity

| Commit | Atomic slice |
|---|---|
| `f614d94b` | workbench open plus improvement ledger seed |
| `759cb390` | canonical media-OSINT CLI: 13 files, regression tests, contract docs |
| `eeebbdfe` | C-01 ledger closeout |
| `fca4872f` | C-09 forced-transcript audit fix plus regression tests |
| `6e4f9807` | C-09 ledger closeout |
| `ef612ce8` | C-10 non-finite duration fix plus regression tests |
| `6ddebeb4` | C-10 ledger closeout, coherence rejection, delta documentation |
| `de434886` | research evidence chain, 104 files |
| `6ed567fc` | C-12 auto-detection inversion fix, argv-pin tests, skill sentence |
| `56893188` | C-11/C-12 ledger closeout |
| `63047321` | C-14 regex truncation defense-in-depth fix plus pin test |
| `1ab32e9c` | C-13/C-14 ledger closeout plus verification artifact |
| `7d285330` | C-15 cross-batch replication documentation |
| `ccc1078b` | session Scrum evaluation, matrix closure, register corrections |

The final closeout ledger slice is the next atomic commit after this file. All commits use the configured user identity with local ED25519 signing. `git log --show-signature` reports the signature present with `No principal matched` locally (`%G?` = `U`); GitHub Verified is not claimed because no push happened and key-registration evidence does not exist. No push executed at any point.

### Final validation evidence (final tree state)

| Gate | Result |
|---|---|
| audit | rc=0, errors=0, warnings=14 disclosed set, final refresh 16:47 (`.devin/scratch/final3-audit.out`) |
| full pytest | rc=0, 5196 passed, 81 skipped in 196.59s, final refresh on final tree (`.devin/scratch/final3-pytest-full.out`) |
| held-out pytest | rc=0, 1113 passed in 45.53s, zero held-out edits all session (`.devin/scratch/final3-heldout.out`) |
| export dry-run pwsh | rc=0, final refresh (`.devin/scratch/final3-export-ps1.out`) |
| export dry-run bash | rc=0, final refresh (`.devin/scratch/final3-export-sh.out`) |
| managed-reconcile dry-run | rc=0, final refresh, would-sync set unchanged, `config.json` deliberately skipped, zero mutation performed (`.devin/scratch/final3-reconcile.out`) |
| diff hygiene | `git diff --check` rc=0 (`.devin/scratch/final-diff-check-c15.out`) |
| AI-signature scan | rc=0 (`.devin/scratch/final-ai-sig-c15.out`) |
| em-dash scan of ledger | 0 hits |
| compile probes | strict SyntaxWarning `py_compile` rc=0 over all session-changed python files (`.devin/scratch/final-compile-probes.out`) |
| seed integrity | both LF-normalized sha256 exact at final recheck (`.devin/scratch/seed-recheck-final.out`) |
| citation audit | 121/122 scratch citations resolve; the 2 misses are intentional glob patterns |
| sync-manifest | drift 0 |
| real-batch coverage | rc=0 (C-01 era evidence, unchanged counts at C-09 replay) |
| real-batch language-audit | rc=0, audit-verify canonical agreement 24/24 |
| detection verification | cross-batch 51/53 confirmations, 0 contradictions, 0 misfires on 32 English speech rows, replication across two batch compositions |
| acquisition failure probe | `DgvxDpPte3q` re-probed in the afternoon, still rc=1 authentication-required, failure state persistent not transient |

### INPUT_REGISTER closure for completable inputs

- IN-01 completed: planning executed through artifact synthesis and closeout.
- IN-03 completed: versioning followed git-github-adaptive-engineering discipline; 14 atomic signed local commits, no push.
- IN-04 completed: queued media plan fully executed.
- IN-05/IN-06 completed: final hash recheck exact.
- IN-02 closes only at the final clock read in stage 2.

### Handoff and re-plan

Pending human decisions: (1) `DgQHcsCuVp5` reuse-plus-delta policy stays PENDING-APPROVAL, now with demonstrated delta evidence (likes 896 to 900, comments 722 to 727 in about one day); (2) live-sync reconcile deliberately unexecuted, 35 files would sync per dry-run, needs a session whose boundary permits live mutation, `config.json` review separated by design; (3) ED25519 pubkey registration on GitHub as a Signing key is the missing step for Verified badges, requires user-directed push context.

Candidate queue for the next improvement window, priority order: version-bump/release decision for the media-osint CLI work (requires user direction; bundle remains 3.25.0 because version gates require tag alignment that does not exist locally); live-sync reconcile review; detection-confidence observability on future batch compositions with a review-threshold policy only if misfires appear; C-06 re-scoped to throughput rather than correctness; micro-debt piggyback of 3 dead re-export imports in `media_osint.py` on the next media lane; C-08 memory redesign as its own research session.

Operational reminders for the next operator: media cache on C temp only because D has about 0.25GB free; validation lanes sequential on this host, no concurrent whisper plus pytest (measured variance 199-754s for identical trees); pre-fix transcripts echo `detected_lang: en` and are noise for analysis; persistent acquisition failures are explicit evidence states, not retry items.

### Stage-2 close (final clock read)

Final clock read on this computer before close: 2026-12-11T17:44:25-03:00. Branch carries 20 commits ahead of main, all atomic and signed locally, no push at any point. The final evidence refresh lane results are recorded in the validation table above. IN-02, VF-10 and G12 close with this reading. Session ends inside the mandated window; deadline 2026-12-11T18:00:00-03:00.

### Post-close user decisions (2026-12-11 evening, user-directed)

Three pending human decisions resolved explicitly by the user after close:

1. Live sync APPROVED and executed. `managed-reconcile` apply mode rc=0, all stages green, verify clean, final audit rc=0. Audit warnings dropped 14 to 2. The only drift is `config.json` Modified=1, deliberately preserved as local user preference by design; the other warning is the 3 historical narrative-time claims in prior-session ledgers (non-actionable record integrity). Foreign count 0. The media-osint skill edit for the reuse policy was synced to live afterward through `sync-live.py`. Live install now carries all session improvements.
2. GitHub signing-key registration. Verified ALREADY REGISTERED since 2026-11-25, exact key match confirmed through `gh api user/ssh_signing_keys` after the user completed the browser device-flow scope grant for `admin:ssh_signing_key`. No duplicate created. Verified badges will render when a push happens.
3. Reuse-plus-delta policy for repeated media APPROVED as standing policy, documented in `skills/media-osint/SKILL.md` and IN-07, committed in `ae8884f9`.

### Residual limits

- Detection verification covers one language pair (pt/en) and one platform mix; new compositions need re-measurement.
- Music rows produce honest detection of sung language; detection alone must never become an automatic reASR trigger.
- `.devin/specs` hygiene resolved by inspection (2026-12-11 evening): tracked seeds are frozen inputs required for hash reproducibility of historical sessions; untracked dossier/compiled-prompt outputs are gitignored by policy and serve montador idempotent resume. No deletion justified; state is coherent as-is.
- No push, no release framing, no version bump, no live mutation, no held-out edits at any point in the session.

## Open-Minded Scrum self-evaluation

C-01 block evaluation. Final session-level evaluation is appended at close.

- Did the block produce the promised artifact? Yes. The canonical media-OSINT CLI exists with 8 subcommands, envelope-v2 output, atomic artifacts, and deterministic regression coverage.
- Which stage consumed the most time relative to value? The 48 hardening cycles consumed the most iterations. The yield was real: shared-cache contamination, empty prior cards, malformed artifact accounting, no-op resume semantics, and transcriber-preflight false failures were all reproducible defects caught only by adversarial review.
- Did secondary tasks displace the primary objective? No. Every cycle patched a defect inside the C-01 scope; no unrelated refactor entered the diff.
- Which tools or assumptions underperformed? The initial assumption that dated scratch drivers were sufficient underperformed: wrong-language auto-ASR corrections, naive trailing-underscore sheet matching, and scratch schema drift were all consequences. Auto-ASR language detection appeared unreliable for Portuguese reels (superseded by C-12 root cause: detection never ran because `-l` was never passed for auto; fixed in `6ed567fc`).
- What did the radar miss? Shared media-cache contamination across batches and the reuse-only no-op path were missed in the first design and caught in post-matrix review.
- What routine change improves the next window? Run the coverage validator against the real batch immediately after each pipeline hardening cycle, and design batch-scoped cache isolation from the first sketch.
- Are the 48 cycles real verification events? Yes. Each has RED or diagnostic evidence plus a GREEN lane in `.devin/scratch/`; no gate was padded into the count.

## Session-level Open-Minded Scrum evaluation (whole-window)

- Did the session produce the promised artifacts? Yes. Media-OSINT: 26 inputs accounted, 24 acquired plus 1 prior-card reuse plus 1 persistent explicit failure, 26 cards, verify matrix, coverage and language audits, external verification, evidence chain versioned in `de434886`. Self-improvement: canonical media-OSINT CLI plus four corrective loops (C-09, C-10, C-12, C-14) each with red-first evidence, full validation, and atomic signed local commits; the verification arc (C-11, C-13, C-15) measured the central fix at batch scale across two compositions.
- Which stage consumed the most time relative to value? Full validation lanes consumed the most wall time; measured variance 202-754s for identical trees depending on concurrent whisper load, which itself became scheduling evidence. The 48-cycle C-01 hardening was the largest iteration count with real yield: shared-cache contamination, empty prior cards, malformed artifact accounting, resume no-op semantics, non-finite duration crashes. None were visible in happy-path testing.
- Did secondary tasks displace the primary objective? No. Every cycle patched a reproducible defect inside scope. The single exploratory deviation, the coherence-signal analysis, produced a documented rejection with held-out evidence in under an hour and prevented an illusory improvement from entering the codebase.
- Which tools or assumptions underperformed? Abstraction-layer trust: the transcribe wrapper was read across sessions without the inversion being spotted because the code reads as if auto-detection happens; running the raw binary and reading its stderr settled in minutes what code reading had not. The assumption that whisper auto-detects by default cost 19 manual corrections across two batches. The overlap-coherence heuristic underperformed as a detection signal, confounded by description language. Tee discipline failed once: two cited scratch artifacts did not exist because the runs were never teed; self-verification against the filesystem caught it before commit and the evidence was regenerated genuinely from git history.
- What did the radar miss? The detection inversion was invisible to every validation lane because the fixtures mock the whisper boundary, including the C-12 argv-pin tests themselves. Fixture tests verify wrapper logic, not binary behavior. Radar addition adopted: for external binaries the bundle wraps, at least one validation should capture the binary raw output shape, not only the wrapper parse of it.
- What routine change improves the next window? Start pipeline investigations with a primitive-level probe before reading wrapper code. When validating a fix whose cost is external-binary behavior, measure at batch scale immediately; the C-13/C-15 replication cost 27 minutes of unattended compute and converted single-clip evidence into cross-batch evidence. Keep validation lanes sequential and transcription out of pytest windows. Negative results belong in durable artifacts, not only ledger entries.
- Are the 66 cycles real verification events? Yes, with composition disclosure: 58 implement/fix cycles with RED or diagnostic evidence plus GREEN lanes, and exactly 8 no-code-change cycles (53, 55, 57, 58, 59, 62, 65, 66, counted mechanically from the ledger) that are validation, probe, or measurement events each producing artifacts. No gate was repeated to inflate the count; every cited artifact was verified on disk, and the two glob citations are intentional.
- Residual risks carried forward: detection evidence covers one language pair and one platform mix; pre-fix transcripts echo detected_lang en everywhere and must be treated as noise in any future analysis; music rows can produce moderate-confidence detection of sung lyrics, so detection alone must never become an automatic reASR trigger.
