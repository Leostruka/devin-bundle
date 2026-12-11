# GATES: self-improvement session 2026-12-10

validated_by: none (prose-only)

Horário lido no computador antes da redação: 2026-12-10T06:46:18-03:00.

## Session contract

- `DELEGATION`: disabled. User did not explicitly authorize subagents; no `run_subagent` or `read_subagent` use.
- `LEDGER_PATH_DECISION`: `.devin/ledgers/` is gitignored by project policy; tracked ledger path is `ledgers/self-improvement-20261210.md`.
- `BRANCH`: `improvement/session-20261210`, created from `improvement/session-20261209` at 06:45 local.
- `PUSH_COMMIT`: push prohibited; local atomic commits required by user.
- `SCOPE`:
  - `.devin/scratch/PLAN-20261210.md`
  - `.devin/plans/2026-12-10-workbench.yaml`
  - `ledgers/self-improvement-20261210.md`
  - `.devin/specs/leo-situational-menu-seed.txt`
  - `skills/leo/**`
  - `tests/validation/**` and root `tests/**` only for new validation coverage
  - `.devin/research/media-osint-20261210/**` local artifacts
  - `.devin/evals/**` benchmark artifacts already governed by repo-only policy
  - benchmark input/output scripts only when tied to approved benchmark decisions
  - `.devin/docs/DEVIN-CLI-COMPATIBILITY.md`, `README.md`, `data/bundle-identity.json`
  - `tests/validation/test_cli_3000_17_16_compatibility.py`, `tests/validation/test_config_schema.py`
  - `audit_checks/m_rules.py`, `audit_checks/m_lifecycle.py` only if CLI event contract requires it
  - `.devin/docs/TOOLS-MAP.md` for the unused-hook inventory only
  - `manifest.json` only through managed reconcile after source edits

## INPUT_REGISTER

| ID | Input | Origin | State |
|---|---|---|---|
| IN-01 | Run today's planning | user goal | applied: plan/branch/ledger/workbench created |
| IN-02 | Run self-improvement with montador-de-ideias | user goal | applied: C1 CLI alignment classified MELHOROU with held-out evidence; other candidates disposed |
| IN-03 | Add quick idea: LEO as situational action menu, list options + quick descriptions before menu, Other can accept typed number/custom option | user goal | applied: implemented in `skills/leo/scripts/leo_menu.py` + routing docs/tests |
| IN-04 | Finish by 18:00 Brasilia, using computer clock as reference | user goal | applied: final closeout evidence recorded before the deadline; fresh computer-clock timestamp is in Final closeout |
| IN-05 | Use git-github-adaptive-engineering for correct versioning | user goal | applied: phase-zero ran clean, atomic signed local commits created, no push executed |
| IN-06 | instagram reel Df-MJJ-BA2u | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-07 | instagram reel DgudR57IQ_Z | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-08 | instagram reel Dgvb_HLsmn9 | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-09 | instagram reel Df6mXBSSBCv | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-10 | instagram reel DgvSWL4stp3 | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-11 | instagram reel DgfFpcERuZt | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-12 | instagram reel DgQHcsCuVp5 | user URL | applied: downloaded, transcribed, contact-sheeted, carded, verified in media-osint-20261210 |
| IN-13 | Existing PLAN-20261210 items: approved benchmarks, 24 effective reels + YouTube item, CLI follow-ups | `.devin/scratch/PLAN-20261210.md` | applied: 32/32 media processed; CLI alignment complete; four benchmark decisions executed or explicitly blocked with evidence |

## SOURCE_REGISTER

| ID | Source | Read evidence | Decision |
|---|---|---|---|
| SRC-01 | `.devin/scratch/PLAN-20261210.md` | lines 1-71 read directly | accepted |
| SRC-02 | `.devin/plans/2026-12-09-workbench.yaml` | lines 1-34 read directly | accepted as prior constraint evidence |
| SRC-03 | `.devin/scratch/SESSION-HANDOFF-20261209-1719.md` | lines 1-52 read directly | accepted |
| SRC-04 | `.devin/scratch/FINAL-GATE-RECONCILIATION-20261209.md` | lines 1-55 read directly | accepted |
| SRC-05 | `.devin/scratch/DECISION-BRIEFING-20261209.md` | lines 1-220 read directly | accepted |

## VFS

| VF | Gate | Expect | Evidence |
|---|---|---|---|
| VF-00 | `git branch --show-current` | `improvement/session-20261210` | pass: observed branch after switch |
| VF-01 | `test -f .devin/plans/2026-12-10-workbench.yaml && test -f ledgers/self-improvement-20261210.md` | rc=0 | pass: `vf01_rc=0` |
| VF-02 | `rg -n "Df-MJJ-BA2u|DgudR57IQ_Z|Dgvb_HLsmn9|Df6mXBSSBCv|DgvSWL4stp3|DgfFpcERuZt|DgQHcsCuVp5|LEO" .devin/scratch/PLAN-20261210.md` | all 7 IDs + LEO present | pass: lines 47-53 carry all 7 IDs, lines 62-70 carry LEO seed/criterion; seed sha256 `c008a4b627a545a8f9f0d2951863fd365e5e0905d167a5df41dada8be4f2caeb` |
| VF-03 | LEO focused tests | new RED then GREEN evidence | pass: RED `test_staged_modification_is_not_counted_as_unstaged` exposed staged porcelain being counted as unstaged; fix parsed index 0/1 separately; GREEN 7/7 `test_leo_situational_menu.py`, 6/6 `test_montador_de_ideias.py` after focused fix, full suite 4965 passed/78 skipped |
| VF-04 | media verify table | every input row has card-ok yes or explicit failed stage | pass: artifact validation PASS, 32/32 videos/infojson/transcripts/visual notes/cards/sheet groups, 65 sheet files, 9 forced-PT transcripts, required docs present; `.devin/research/media-osint-20261210/run-state.md` |
| VF-05 | `python audit.py` | rc=0, errors=0 or documented accepted warnings | pass final: preclose `python audit.py` rc=0, errors=0, warnings=1 legacy narrative-time warning group in older ledgers; post-plan reconcile removed repo/live drift |
| VF-06 | `python -m pytest -q` | rc=0 | pass final: first closeout run exposed 4 validation-coupling failures with 4985 passed/78 skipped in 723.94s; fixture isolation and relative-date fixes then focused GREEN 23/23 and final full suite GREEN 4989 passed/78 skipped in 721.93s |
| VF-07 | `python -m pytest tests/held-out -q -n auto --dist loadfile` | rc=0 | pass final: current tree 1113 passed in 39.90s; earlier baseline archive at `d4c4172` 1113 passed in 54.29s and post-alignment tree 1113 passed in 38.83s |
| VF-08 | `git diff --check` | rc=0 | pass final: committed session diff `d4c4172^..3ba6913` rc=0; final ledger staged diff check is repeated before the closeout commit |
| VF-09 | `python scripts/check-ai-signature.py` if present/CI-equivalent scan | rc=0 | pass final: Stop-hook emulation over unpushed commits through `3ba6913` rc=0; final closeout commit message is scanned before commit |

## FASE 0 gates

- [x] F0.1 Devin CLI capabilities researched
  CHECK: `curl -L https://docs.devin.ai/cli/changelog/stable` rc=0, `curl -L https://docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks.md` rc=0, plus local CLI probes under `.devin/scratch/cli-3000-17-16-probe/`
  EXPECT: capability table with URLs and direct evidence paths
  EVIDENCE: pass. Official stable changelog `v3000.17.16` says `SessionTitle` was added and `PreCompact` payloads now include `context_usage_percent`, `context_tokens`, and `context_window_size`. Live lifecycle doc says `SessionTitle` stdin includes `title` and `prompt`, and `hookSpecificOutput.sessionTitle` replaces the generated title. Local probe `devin --version` printed `devin 3000.17.16 (fd34b432f577)`. `hook-capture-summary.json` observed `SessionTitle` keys `hook_event_name,prompt,prompt_id,session_id,title`. `PreToolUse` and `PostToolUse` payload shapes match 3000.16.16. `devin doctor` passed with 27 custom profiles; `devin skills list` reported 204; `devin rules list` 9; `devin mcp list --json` returned `[]`; `devin ls --format json` retained the documented object shape.
- [x] F0.2 Docs checked against disk
  CHECK: `python` comparison of `devin --version` vs `data/bundle-identity.json`; `rg -n "SessionTitle|context_usage_percent|context_window_size" tests/validation/test_config_schema.py audit_checks/m_rules.py audit_checks/m_lifecycle.py hooks.v1.json .devin/docs/DEVIN-CLI-COMPATIBILITY.md README.md data/bundle-identity.json`
  EXPECT: match/mismatch table
  EVIDENCE: pass. mismatch table: installed `3000.17.16` vs validated `3000.16.16`, `version_drift=1`; compat doc has no 3000.17.16 section; local event allowlists and docs have zero `SessionTitle` or exact-context-field matches (`rg` rc=1). Packaged 3000.17.16 docs contain 42 files, with only `changelog/stable.mdx` and `extensibility/plugins/overview.mdx` changed from 3000.16.16; packaged changelog still stops at 3000.16.16 and packaged lifecycle docs do not list `SessionTitle`, so live docs plus binary probes are the primary evidence.
- [x] F0.3 Trusted sources registered
  CHECK: primary source per claim, secondary claims marked unverified
  EXPECT: source register complete
  EVIDENCE: pass. Accepted primary sources: docs.devin.ai stable changelog and lifecycle-hooks page; installed binary probes; cognition.com SWE-2.1 and context-lessons posts as vendor self-reports; cognition.com multi-agent context-engineering post as design guidance; arXiv:2307.03172; arXiv:2508.21433. Rejected as decision basis: Devin Central fan summary, vendor benchmark prose without local reproduction, and all media/reel claims except where externally verified in the media register.
- [x] F0.4 Best-practice matrix
  CHECK: practice -> source -> decision -> metric/test
  EXPECT: matrix recorded
  EVIDENCE: pass. Matrix: exact CLI probe before version pin, source cli-compatibility-alignment + docs.devin.ai, decision apply as C1, metric version drift 1->0 and compat tests green. Lean cache-stable context, source AGENTS Rule 18 + Cognition context lessons, decision already applied, metric audit/test suite. Default clear over compact, source AGENTS Rule 18 + arXiv masking literature, decision already applied, no new edit. Use exact `PreCompact` token fields, source official changelog, decision deferred because the event fires after the compaction decision and no compact-trigger probe exists. Adopt `SessionTitle` rewrite hook, source live lifecycle doc, decision rejected because no user-visible need or title taxonomy exists. Multi-agent fan-out caution, source Cognition context-engineering post, decision already applied through disabled delegation and narrow research-only subagent policy.
- [x] F0.5 Git history errors reviewed
  CHECK: `git log --oneline -30`, `git log --diff-filter=D --oneline -30`, `git show` for `fbc1378`, `bbcdaec`, `5fa651a`, `c29121d`, `ba19ec2`
  EXPECT: past failures and lessons table
  EVIDENCE: pass. Lessons: `fbc1378` shows generated media binaries must not be committed merely because research artifacts are useful; `ba19ec2` shows `.devin/` ignore rules can silently omit intentional fixtures, so small deliberate files need explicit add/force-add review; `c29121d` shows repo-only eval evidence must not flow into live install; `bbcdaec` shows hook latency claims need before/after measurements and environment parity; `5fa651a` shows host toolchain differences need fallback paths; `479ccbd` shows accidental scratch checkouts must not enter versioned slices.
- [x] F0.6 Current-state baseline
  CHECK: `git status --short`, `git diff --stat`, `python audit.py`, main pytest, held-out pytest
  EXPECT: fresh baseline outputs
  EVIDENCE: pass. Fresh status at 09:00:36 -0300: only `ledgers/self-improvement-20261210.md` modified, diffstat 13 insertions/13 deletions. `python audit.py` rc=0, errors=0, warnings=1 pre-existing narrative-time warning. Main pytest baseline before edits: 4965 passed, 78 skipped in 752.23s. Held-out baseline from a clean `git archive d4c4172` scratch copy: 1113 passed in 54.29s.
- [x] F0.7 Synthesis
  CHECK: prioritized candidate list covers every IN ID
  EXPECT: no input missing disposition
  EVIDENCE: pass. Coverage: IN-01 applied; IN-02 active through this loop; IN-03 applied; IN-04 pending close gate; IN-05 pending final commits; IN-06 through IN-12 applied; IN-13 partial with benchmarks and CLI follow-up. Candidates: C1 CLI 3000.17.16 alignment selected; C2 exact `PreCompact` telemetry adoption deferred; C3 `SessionTitle` rewrite hook rejected; C4 broad context-management redesign deferred as no reproducible local failure; C5 benchmark decisions pending as separate plan item, not conflated with C1.

## Session gates

- [x] G1 contract and agenda artifacts exist
  CHECK: `test -f .devin/plans/2026-12-10-workbench.yaml && test -f ledgers/self-improvement-20261210.md`
  EXPECT: rc=0
  EVIDENCE: pass, `vf01_rc=0`
- [x] G2 plan updated with new reels and LEO idea
  CHECK: VF-02 command
  EXPECT: all 7 new reel IDs + LEO menu text present
  EVIDENCE: pass, plan lines 47-53 and 62-70; seed hash `c008a4b627a545a8f9f0d2951863fd365e5e0905d167a5df41dada8be4f2caeb`
- [x] G3 media OSINT complete
  CHECK: inspect `.devin/research/media-osint-20261210/verify.md`
  EXPECT: every input has card-ok yes or explicit stage failure
  EVIDENCE: pass: artifact validation PASS, 32/32 effective sources have videos, metadata, transcripts, visual notes, cards, and sheet groups; 65 sheet files; 9 corrective PT transcripts; `verify.md`, `captions.md`, `external-verification.md`, `bundle-implications.md`, and `run-state.md` present. Media cache external at `C:/Users/leand/AppData/Local/Temp/media-osint-20261210-cache/media/`
- [x] G4 LEO situational menu implemented
  CHECK: focused pytest + contract probe
  EXPECT: RED/GREEN evidence, no overfit implementation
  EVIDENCE: pass: initial staged-porcelain RED fixed by separate staged/unstaged parsing; 7/7 focused menu tests green; menu probe included in envelope v2 PROBES; full `python -m pytest -q` 4965 passed/78 skipped; `python audit.py` rc=0 errors=0; `python scripts/managed-reconcile.py` clean; `bash export.sh --dry-run` rc=0
- [x] G5 self-improvement loop classified
  CHECK: FASE 0 + Passo 1-10 evidence rows complete
  EXPECT: each candidate applied/deferred/rejected/blocked with evidence
  EVIDENCE: pass: C1 CLI 3000.17.16 alignment classified MELHOROU; C2 deferred, C3 rejected, C4 deferred, C5 routed to benchmark gate G6
- [x] G6 benchmark decisions executed or blocked explicitly
  CHECK: benchmark artifact paths and commands
  EXPECT: Trail-Code, Sculta, raea, Mirage have measured output or blocker evidence
  EVIDENCE: pass. Trail-Code enlarged benchmark complete and validated; Sculta theoretical benchmark complete and validated; raea constraint-pinned local probe complete and validated; Mirage acceleration/context investigation complete and gold execution blocked pending user inputs
- [x] G7 final validation
  CHECK: audit + main pytest + held-out pytest + export dry-runs + diffcheck + signature scan
  EXPECT: rc=0 or explicit accepted warning, no failures hidden
  EVIDENCE: pass. Final full suite 4989 passed/78 skipped in 721.93s; held-out 1113 passed in 39.90s; audit rc=0 errors=0 with one legacy narrative-time warning group; bash and PowerShell export dry-runs rc=0; managed reconcile rc=0 residual drift empty; committed branch diffcheck rc=0; signature scan through `3ba6913` rc=0. The initial closeout full-suite RED is disclosed in VF-06 and fixed in `3ba6913`, not hidden.
- [x] G8 close before 18:00 computer clock
  CHECK: fresh `date` at close and handoff artifact exists
  EXPECT: timestamp <= 2026-12-10T18:00:00-03:00
  EVIDENCE: pass. Fresh computer-clock timestamp is recorded in Final closeout and is before the deadline. This ledger closeout is the versioned handoff artifact; the chat handoff summarizes it after the final commit.

## 32-cycle log

Cycle count starts only when a cycle has implement/test/validate/harden evidence. No padding.

FINAL ACCOUNT: 0 formal cycles were logged in the required per-cycle implement/test/validate/harden format. This is a shortfall against the strict adaptive-agenda routine, not a pass. The session used task-specific RED/GREEN lanes, artifact validators, full-suite regression, and held-out validation instead. Those gates are evidence, but they are not retroactively renamed as cycles.

## Continuous-improvement loop log

### C1 - CLI 3000.17.16 alignment

CHANGE_CLASS: doc-only plus validation/config metadata. No hook runtime behavior changes.

PASSO 1 - OBSERVAR
- OUTCOME: installed CLI and validated bundle contract diverge; local hook-event schema does not know the officially documented `SessionTitle` event.
- CHECK: `python` comparison of `devin --version` vs `data/bundle-identity.json`; `rg -n "SessionTitle|context_usage_percent|context_window_size" ...`; `python -m pytest tests/validation/test_cli_3000_17_16_compatibility.py -q` after adding the versioned regression test.
- EXPECT: version drift and schema/doc gaps visible before edit.
- EVIDENCE: pass. `installed=3000.17.16`, `validated=3000.16.16`, `version_drift=1`; `rg` rc=1 with zero matches; new focused test run RED with 3 failed and 7 passed (`pytest-30001716-red.out`): missing compat section, missing `SessionTitle` allowlist entries, missing eleven-event lifecycle text.

PASSO 2 - CRITICAR
- OUTCOME: failure tied to IN-13 and Rules 12/15. The bundle claims verified CLI compatibility while the local validated surface lags the installed runtime.
- CHECK: read `.devin/docs/DEVIN-CLI-COMPATIBILITY.md`, `data/bundle-identity.json`, `tests/validation/test_config_schema.py`, `audit_checks/m_rules.py`.
- EXPECT: positive intent separated from current behavior.
- EVIDENCE: pass. Positive intent: evidence-first caution, never bump a pin on changelog prose alone. Current failure: caution became stagnation after the host advanced to 3000.17.16; schema allowlists would treat a valid `SessionTitle` hook as unknown, and the compatibility document cannot guide users of the installed binary.

PASSO 3 - GERAR ALTERNATIVAS

| Alt | Description | Files | Risk | Metric/VF | Probability |
|---|---|---|---|---|---|
| 1 | Full evidence-first alignment: probe, document capabilities, update schema allowlists, add versioned test, then bump pin | compat doc, README, identity, validation tests, schema audit | Medium: docs must distinguish live docs from packaged docs | drift 1->0; focused tests, audit, held-out green | Highest |
| 2 | Bump only `validated_cli_version` | identity/README | Low edit risk, high evidence risk | audit may pass vacuously but no capability verification | Rejected |
| 3 | Leave pin at 3000.16.16 and document host divergence | compat doc only | Low | drift remains 1; schema remains stale | Rejected |

SELECTED: alternative 1, because it preserves the positive intent of evidence-first pinning while closing the measured drift.

PASSO 4 - REVISAR
- OUTCOME: only scoped files changed; patch is additive documentation/schema/validation metadata, no runtime hook activation.
- CHECK: `git diff --check`; focused RED/GREEN pytest; manual diff review.
- EXPECT: no secrets, signatures, test deletion, or unrelated edits.
- EVIDENCE: pass. `git diff --check` rc=0. Files: `.devin/docs/DEVIN-CLI-COMPATIBILITY.md`, `.devin/docs/TOOLS-MAP.md`, `README.md`, `audit_checks/m_lifecycle.py`, `audit_checks/m_rules.py`, `data/bundle-identity.json`, `tests/validation/test_config_schema.py`, new `tests/validation/test_cli_3000_17_16_compatibility.py`, ledger. No hook runtime files changed.

PASSO 5 - VALIDAR
- OUTCOME: aligned contract passes focused validation and independent held-out lane.
- CHECK: `python -m pytest tests/validation/test_cli_3000_15_14_compatibility.py tests/validation/test_cli_3000_16_11_compatibility.py tests/validation/test_cli_3000_16_16_compatibility.py tests/validation/test_cli_3000_17_16_compatibility.py tests/validation/test_config_schema.py -q`; `python -m pytest tests/held-out -q -n auto --dist loadfile`; `python audit.py`.
- EXPECT: rc=0, no regressions.
- EVIDENCE: pass. Focused compatibility/schema lane 38 passed in 2.27s; post-alignment held-out 1113 passed in 38.83s; audit rc=0 errors=0. `test_tools_map_hooks` plus 17.16/schema focused lane 21 passed in 0.77s after the TOOLS-MAP edit.

PASSO 6 - FUTURE PACE
- OUTCOME: 3 future scenarios scored.
- CHECK: compare scenario behavior against Rules 12/15 and cli-compatibility-alignment evidence order.
- EXPECT: at least 2/3 benefited.
- EVIDENCE: pass. Scenario 1, a project adds a `SessionTitle` hook: schema/audit now recognize a valid runtime event instead of rejecting it, benefit. Scenario 2, the next CLI minor arrives: the versioned probe/test ladder shows the evidence order and reduces repeated research, benefit. Scenario 3, compaction pressure rises: exact `PreCompact` fields are documented but deliberately not adopted, so behavior remains stable, neutral. Result 2 benefited, 1 neutral, 0 harmed.

PASSO 7 - ECOLOGICAL CHECK
- OUTCOME: no negative side effects found.
- CHECK: inspect diff, hook registry, runtime scripts, install/export surface, security surface, context cost.
- EXPECT: every area `sem impacto` or corrected.
- EVIDENCE: pass. Runtime hooks unchanged (`hooks.v1.json` untouched); no subagent use; no secrets; no new dependencies; no MCP change; no permanent always-loaded prompt growth because compat docs are on-demand; audit/schema change only expands recognized events. `managed-reconcile.py` rc=0 with zero residual drift.

PASSO 8 - SIMULAR
- OUTCOME: live configuration reflects reviewed diff through controlled reconcile, not broad install.
- CHECK: `python scripts/managed-reconcile.py`; `bash export.sh --dry-run`; live `rg` for 3000.17.16.
- EXPECT: reconcile clean, export dry-run rc=0, live copies aligned.
- EVIDENCE: pass. Managed reconcile rc=0, stages sync-live/sync-manifest/skill-tiers/counts/settle/verify/audit completed, residual drift `[]`, audit errors=0. `bash export.sh --dry-run` rc=0. Live probes: `%APPDATA%/devin/docs/DEVIN-CLI-COMPATIBILITY.md` line 5 names 3000.17.16, live `data/bundle-identity.json` line 8 pins 3000.17.16, live README line 64 names 3000.17.16. Practical impact: future hook/config validation now uses the actual installed CLI contract; no runtime hook behavior changed.

PASSO 9 - CLASSIFICAR
- CHECK: compare real metric with FASE 0.6 baseline.
- EXPECT: baseline, post-state, delta, unit, sample, command.
- EVIDENCE: classification MELHOROU. Metric 1: CLI version drift `1` -> `0` (`installed=3000.17.16`, `validated` changed `3000.16.16` -> `3000.17.16`). Metric 2: versioned focused failures `3 failed/10` -> `0 failed/10`; compatibility/schema lane 38/38 green. Metric 3: held-out independent lane baseline 1113/1113 and post-change 1113/1113, no regression. Sample: one host, one CLI binary `fd34b432f577`; result is alignment validation, not a model-quality benchmark.

PASSO 10 - REPETIR OU CONVERGIR
- CHECK: compare `INPUT_REGISTER`, `SOURCE_REGISTER`, candidates and states.
- EXPECT: every candidate has final state.
- EVIDENCE: pass for the self-improvement loop. C1 applied/MELHOROU. C2 exact `PreCompact` telemetry adoption deferred: exact fields do not help decide before compaction and no compaction-trigger probe exists. C3 `SessionTitle` rewrite hook rejected: no customer need or title taxonomy. C4 broad context-management redesign deferred: no reproducible local failure. C5 benchmark execution is not part of C1 and remains tracked under G6. No reproducible failure remains inside the selected self-improvement candidate set.


## Benchmark evidence log

### B1 - Trail-Code enlarged corpus benchmark

OUTCOME: user-approved follow-up benchmark executed on an enlarged gold corpus without adopting or integrating Trail-Code.
CHECK: expand `.devin/evals/codegraph/bench.json`; run `bench_codegraph.py`; install pinned `@trailhq/trail-code@0.30.5` and `pyright@1.1.414` only in scratch; build structural and LSP graphs with `DO_NOT_TRACK=1`, `--no-gitignore`, `--no-ignore`; run `bench_trail_code.py`; run rotated latency repeats.
EXPECT: precise backend, Trail-Code structural, and Trail-Code LSP compared on the same gold task set; errors counted; cost and integration effects explicit.
EVIDENCE: pass. Gold corpus grew from 11 to 20 tasks with line-level curation evidence. `report-20261210.json`: baseline macro P/R 0.366/0.45, precise 1.0/1.0, precise 0 noise/0 missed over 20 tasks. `trail-report-20261210.json`: structural macro P/R 0.95/0.721, defs recall 1.0, refs recall 0.492, 0 noise/15 missed. `trail-lsp-report-20261210.json`: LSP macro P/R 0.95/0.829, refs recall 0.689, 0 noise/9 missed. `latency-repeats-20261210.json`: 40/40 query subprocesses rc=0 across 5 rotated repetitions; median defs baseline 130.5ms, precise 257.0ms, Trail structural 669.4ms, Trail LSP 699.2ms; median refs baseline 104.3ms but output was only 3 bytes because the result was empty, precise 245.6ms, Trail structural 616.9ms, Trail LSP 611.7ms. Bare startup floor medians: Python query help 103.6ms, Trail Node CLI 548.8ms. Cost: structural build 12.18s over 786 scoped files, 52MB graph, 310MB dependency tree; LSP build 61.74s, 1263 LSP edges, plus 93MB pyright. `scorecard-20261210.json` keeps verdict `defer` and requires human arbitration. `data/tool-categories.json` now carries pending arbitration `trail-code-reference-or-reject-after-expanded-benchmark`; no adoption or integration.
VALIDATION: `python -m pytest tests/test_codegraph_bench.py tests/test_codegraph_trail_eval.py tests/validation/test_codegraph_scorecard.py tests/validation/test_tool_categories.py -q` -> 67 passed in 27.42s. `python scripts/check-tool-categories.py` -> rc=0, `OK tool-categories: 31 extension(s), 18 categories mode=repo`. Absolute workspace path scan over 2026-12-10 artifacts found no `D:/`, `D:\`, or `ai_workspace` matches. New-prose em-dash scan found none.
LIMITS: Trail-Code graph projection excludes root `audit.py` and `.devin`; no gold task depends on those paths. Structural benchmark first pass overlapped with the LSP build, so one-pass latency is treated as noisy orientation; the rotated latency artifact is the controlled latency evidence. Retrieval correctness is unaffected because output correctness was scored from fixed gold sets.


### B2 - Sculta theoretical blender-operator benchmark

OUTCOME: user-approved theoretical/documental technical benchmark executed with maximum available local and package evidence; no adoption or integration.
CHECK: inspect incumbent `blender-operator` code and skill docs, inspect Sculta 0.4.6 package docs/API/license/WASM artifact, verify Blender host presence, run repeated local Sculta CLI supplement, write validated benchmark document.
EXPECT: explicit separation of locally executed facts from vendor-reported upstream benchmark claims; clear substitute/complement verdict; blockers before any spike.
EVIDENCE: pass. `.devin/evals/media3d/sculta-vs-blender-theoretical-20261210.md` classifies Sculta as a complement candidate for narrow mechanical CAD, not a substitute for full bpy/blender-operator. Blender absence was verified with `shutil.which` plus standard install globs; `.devin/docs/3D-STACK-INSTALL.md` is stale for this host. `.devin/evals/media3d/sculta-local-supplement-20261210.json` recorded 5/5 rc=0 probes for version, spec, strict bracket eval, and lint: medians 53.2ms, 88.44ms, 164.22ms, and 157.11ms. Strict output included `WT=ok NM=0 B=0`; lint output `OK lint: 0 findings`; spec output measured 1537 bytes. The benchmark documents the packaged WASM size mismatch: vendor prose says roughly 0.8 to 0.99MB, while local `sculta.wasm` measures 1,303,392 bytes. `data/tool-categories.json` now carries pending arbitration `sculta-reference-or-complement-spike-after-theoretical-benchmark`; GPL-3.0-or-later, package immaturity, and missing paired Blender execution block integration.
VALIDATION: RED before document creation: `test_sculta_blender_theoretical_benchmark_is_explicit_and_conservative` failed with FileNotFoundError. GREEN after artifact: 4/4 `test_media3d_sculta_probe.py` passed, and combined media/tool-category lane 52 passed in 0.57s. `python scripts/check-tool-categories.py` rc=0.
LIMITS: no paired Blender benchmark ran because Blender is absent; upstream speed/IoU/token tables remain vendor-reported hypotheses, not local evidence.


### B3 - raea constraint-pinned local probe

OUTCOME: user-approved constraint pinning and local probe executed without installing, adopting, integrating, or replacing Remotion.
CHECK: inspect current upstream source/license/docs, pin constraints before probe, manually download pinned release plus SHA-256 sidecar, verify checksum, extract only in scratch, run CLI/render/check with `RAEA_OFFLINE=1`, validate output with ffprobe and direct visual inspection.
EXPECT: every constraint pinned before execution; errors and quality-gate failures counted; output-equivalence limits explicit.
EVIDENCE: pass. `.devin/evals/video-render/raea-constraints-20261210.json` pins license, acquisition, toolchain, privacy/network, probe scope, and output-equivalence constraints. Current upstream snapshot: main `a0b45f50a4ec7bfef92ed6199ad5347e91157645`, release v0.1.17, FSL-1.1-ALv2. Manual Windows x86_64 asset checksum matched `0837dc99b672dc54c86f90a99e4bded3569de7c022850fdfa89d9a10e6c3e594`; installer was not executed. `.devin/evals/video-render/raea-probe-20261210.json` records: `--version` median 86.93ms; initial MP4 rc=1 but decodeable because font-missing plus safe-area/floor findings; flex-centered MP4 rc=1 because full-frame text metadata triggered safe-area; corrected nested-position composition rc=0, 90 frames, h264 1920x1080, 30fps, 3.0s, ffprobe probe_score 100, raea check passed 5 checks with 0 errors/0 warnings. Total MP4 wall time 12.2048s, engine-reported 7.3ms/frame. Single-frame repeated invocations had median total 11.651s despite 36-50ms internal frame time, so short-job initialization dominates. Visual inspection confirmed centered legible `Hello`. Structured metadata exposes text box, ink box, opacity, font, exposure, and per-check JSON. Extracted release footprint about 992MB, binary about 423MB, zip about 344MB in scratch. `.devin/evals/video-render/scorecard-20261210.json` keeps verdict `defer`; registry opens `raea-reference-or-optional-backend-after-local-probe`; no adoption/integration/backend flag/skill change.
VALIDATION: RED before probe artifact: `test_raea_local_probe_records_errors_and_decodeable_output` failed with FileNotFoundError. GREEN after artifact: 6/6 video benchmark tests passed. Registry lane initially exposed schema/test mismatch for the new measured state; after classifying as measured-with-limited-scope and updating tests, combined lane 55 passed in 1.67s. `python scripts/check-tool-categories.py` rc=0.
LIMITS: no Remotion render arm, no 10-20x reproduction, no visual-quality equivalence, no source build, no network-egress monitor, and no user-approved visual gold corpus. Large scratch runtime/download artifacts remain local evidence inputs and are not versioned.


### B4 - Mirage acceleration/context investigation and gold-benchmark gate

OUTCOME: execute the approved Mirage follow-up without inventing a gold corpus or weakening the prior non-adoption posture.
CHECK: inspect pinned package/runtime/model provenance, API surface, package documentation, Windows DLL imports/strings, runtime GPU process evidence, CPU thread scaling, resolution scaling, and `max_tokens` quality/latency tradeoff before deciding whether the approved-in-principle gold benchmark can execute.
EXPECT: no integration, no agent-invented gold oracle, no overclaim about input token accounting, no GPU claim without evidence, all latency/quality tradeoffs counted.
EVIDENCE: pass for investigation; gold benchmark remains blocked. `.devin/evals/vision-perception/mirage-acceleration-context-20261210.json` records package 4.3.1, engine 4.2.2, verified engine manifest/wheel/model checksums, and upstream source snapshot `f16bf49d96925a636cfc296c6512a4cc7f08836f`. The Windows `libcactus.dll` SHA-256 starts `b0e7cdb1258a`, imports only KERNEL32 plus CRT API modules, exports `cactus_set_threads`, and has zero exact ASCII hits for CUDA, Vulkan, DirectML, DirectX, OpenCL, OpenVINO, GPU, Metal, AVX, NEON, SSE, and NPU. Public API/docs expose CPU thread control but no Mirage GPU device/backend option; `[gpu]` maps to JAX CUDA for training, not native Mirage inference. Twelve repeated inference iterations completed while no Python process appeared in eight nvidia-smi compute-app samples. CPU thread scaling on the 720x1280 code screen: 1 thread median 3584.45ms, default 1797.30ms, 8 threads 1376.12ms, best 12 threads 1217.73ms, 16 threads 1351.42ms. Thus CPU threading helps but remains far from realtime perception. Resolution scaling at 12 threads moved from 180x320 median 1010.62ms with 6 objects/11 OCR lines to 1440x2560 median 1226.06ms with 10 objects/19 OCR lines: only 1.21x latency across 64x pixels, suggestive but not proof of fixed internal normalization near configured canvas 512. Exact input token accounting remains not established; `text=8192` semantics are not overclaimed. `max_tokens` is an output/detail budget: 8/64 tokens returned zero objects, 128 returned 7/10, 256 returned 10/10 but not exact default payload, 512+ matched default on the single probe image. Registry opens `mirage-gold-corpus-and-acceleration-requirements`; no adoption, integration, computer-use wiring, or skill change.
VALIDATION: RED before artifact: new acceleration/context test failed with FileNotFoundError. GREEN after artifact and registry update: Mirage plus tool-category lane 51 passed in 0.55s. `python scripts/check-tool-categories.py` rc=0.
BLOCKER: approved-in-principle gold benchmark cannot execute until the user supplies/approves a gold corpus and explicit acceleration/context requirements: latency budget, quality floor, input resolutions, OCR granularity, object taxonomy, thread count, `max_tokens` policy, resize policy, and oracle rules.

## Final closeout

Horário lido no computador antes do fechamento: 2026-12-10T11:29:17-03:00.

### Versioning integrity

| Commit | Atomic slice |
|---|---|
| `d4c4172` | LEO situational action menu, plan, ledger, manifest, routing docs, focused tests |
| `781dac4` | Devin CLI 3000.17.16 compatibility alignment |
| `2001c1d` | Trail-Code enlarged gold-corpus benchmark |
| `dad338c` | Sculta theoretical benchmark against blender-operator scope |
| `1d831a6` | raea offline local probe and scorecard |
| `7e2be88` | Mirage acceleration/context investigation and gold-benchmark blocker |
| `b87e5ae` | media OSINT evidence chain, 122 small evidence files plus one validation test |
| `1490b68` | workbench manifest and exact LEO seed contract artifacts |
| `3ba6913` | validation fixture isolation and relative-date hardening after full-suite RED |

Before this ledger edit, the tracked tree was clean at `3ba6913`, with the branch 8 commits ahead of upstream. Push was not executed. `git log --show-signature` reports good ED25519 signatures and `No principal matched` locally; `%G?` is therefore `U`. Cryptographic signing is present, but GitHub Verified status cannot be proven without push and key registration evidence.

### Final validation evidence

| Gate | Result |
|---|---|
| phase-zero | 10/10 probes ok; branch, remote, gh auth, repo capabilities, workflows, and rulesets visible |
| media scoped validation | `python -m pytest tests/validation/test_media_osint_20261210.py -q`: 3 passed |
| first closeout full suite | RED signal disclosed: 4 failed, 4985 passed, 78 skipped in 723.94s; failures were stale live-state/date coupling in validation tests |
| fixture validation after fix | 23 passed in 2.28s |
| final full suite | `python -m pytest -q`: 4989 passed, 78 skipped in 721.93s |
| final held-out lane | `python -m pytest tests/held-out -q -n auto --dist loadfile`: 1113 passed in 39.90s |
| audit | preclose rc=0, errors=0, warnings=1 legacy narrative-time warning group in older ledgers |
| managed reconcile | rc=0, residual drift empty, audit errors=0 after syncing the newly versioned plan |
| bash export dry-run | rc=0, 199 skills unchanged, config/data/docs export surface dry-run only |
| PowerShell export dry-run | rc=0, components 8/8 |
| session diff hygiene | `git diff --check d4c4172^..3ba6913` rc=0 |
| high-confidence secret scan | 0 hits for AWS/GitHub/Slack tokens, private keys, bearer tokens, credential assignments, and AI signatures over session added lines |
| media evidence scope | 122 small evidence files committed; external 219MB media cache, frame JPEGs, raw metadata JSON, logs, scratch runtimes, and model caches intentionally unversioned |

### Open-Minded Scrum self-evaluation

- Did the block produce the promised artifact? Yes. LEO behavior, CLI alignment, media evidence chain, four benchmark dispositions, validation fixes, and signed local commits exist with cited evidence.
- Which stage consumed the most time relative to value? Media acquisition/transcription and serial validation consumed the most time. The second full suite was high value because the first closeout suite exposed real validation coupling.
- Did secondary tasks displace the primary objective? No. Benchmarks and validation were explicit primary-scope items. No unapproved next-action implementation was started.
- Which tools underperformed or were missing? Instagram/ASR language detection needed forced-PT correction. Blender is absent. Mirage has no established Windows GPU inference path. raea short renders are dominated by initialization. No existing ASCII saga, ARTEMIS, or local inference benchmark harness was ready.
- What did the radar miss? The curation fixture's coupling to live arbitration state and calendar literals coupled to advancing review dates. The full suite caught both. External verification mattered more than reel copy for ARTEMIS and UNIPDS.
- What routine change would improve the next window? Run an early full-suite canary immediately after registry-shape changes, keep media binaries outside the repo from acquisition onward, and decide whether the strict 32-cycle protocol is required or explicitly waived before starting the workbench.
- Are the 32 cycles real verification events? No formal 32-cycle matrix exists. Count is 0, openly declared as a shortfall. The other gates are real but are not padded into cycle count.

### Pending human arbitrations

| Queue item | Options | Blocks |
|---|---|---|
| `trail-code-reference-or-reject-after-expanded-benchmark` | reject, keep_non_adopted_reference, approve_integration_spike | adoption, integration, incumbent replacement |
| `sculta-reference-or-complement-spike-after-theoretical-benchmark` | reject, keep_non_adopted_reference, approve_license_and_gold_corpus_spike | adoption, integration, benchmark priority |
| `raea-reference-or-optional-backend-after-local-probe` | reject, keep_non_adopted_reference, approve_optional_backend_spike | adoption, integration, Remotion replacement |
| `mirage-gold-corpus-and-acceleration-requirements` | supply_gold_corpus_and_requirements, keep_non_adopted_reference, reject | gold benchmark execution, adoption, computer-use integration |

### Next re-plan inputs

1. ASCII saga benchmark, using `ascii-art` first and explicit contact-sheet acceptance.
2. Change-comprehension prototype for layered dirty-diff review.
3. ARTEMIS emulator probe plan, blocked first on Android emulator/SDK inventory.
4. UNIPDS decision memo with price, workload, feedback loop, refund terms, and project evidence.
5. ASR benchmark against the fixed Portuguese reel subset.
6. Local inference benchmark ledger for Basalt/RDNA/Qwen claims, only where host hardware support exists.

### Close verdict

All user inputs have final dispositions. Mirage gold execution remains blocked only by missing user-approved corpus and explicit requirements. No benchmark alternative was adopted or integrated. No secrets were detected in the session diff scan. No destructive cleanup was performed. No push was executed.
