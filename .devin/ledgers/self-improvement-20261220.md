# Self-improvement ledger 2026-12-20

validated_by: none (ledger prose)

DELEGATION: authorized for researcher fan-out by standing session practice, but free-model rate limits observed this morning; prefer direct tool execution in this short window.
TIME BUDGET: hard stop 13:00 machine-local (E. South America Standard Time, UTC-3), user-selected via ask_user_question.
SUPERSEDING USER INSTRUCTIONS: local density commits authorized by today's /goal ("versionar corretamente" via git-github-adaptive-engineering); push NOT authorized; the loop's no-push default stands.
COMPRESSION DECLARED: window is ~2.5h versus 11h on 2026-12-18. FASE 0 runs in compressed form: each gate 0.1-0.7 gets one reproducible probe with fresh evidence, scoped to today's candidates, instead of exhaustive re-research. Prior-session verified reads are cited as accepted sources only where the artifact is in-repo and re-readable.

## INPUT_REGISTER

| ID | Input | Origin |
|---|---|---|
| IN1 | run today's planning + self-improvement until 13:00 sharp machine-local, version correctly with git-github-adaptive-engineering | user /goal 2026-12-20 10:2x |
| IN2 | auto-dub language blind spot: vsh0b4R8g8Q is a PT-BR podcast whose YouTube original caption track is en-orig (auto-dub); the asr-lang-map override mechanism cannot fire because the -orig track itself is internally consistent English; only signal is description-language vs ASR detected_lang mismatch | observed this morning, `.devin/research/media-osint-20261220-visualcited/cards/vsh0b4R8g8Q.md` + `asr-lang-map-evidence.md` |
| IN3 | 3 background researcher subagents failed with "Reached free model rate limit" during parallel fan-out of 6+ agents (ids 1480b970, 61b0e71f, b26ee231) | observed this morning, subagent completion notifications 13:19 UTC |
| IN4 | media-osint batch incomplete: 13 reels + 2 YouTube ids without cards, dossier unwritten | inventory probe 10:40 |

## SOURCE_REGISTER

| ID | Source | Decision |
|---|---|---|
| - | populated during FASE 0 | - |

## VFS

| ID | Change | Verify command | Expect | Evidence |
|---|---|---|---|---|
| - | populated per cycle | - | - | - |

## SCOPE

Authorized: scripts/, tests/ (validation), skills/, agents/, .devin/docs, hooks.v1.json, audit.py/checks, extensions/. Not authorized: tests/held-out EXCEPT isolation-strengthening fixes with documented justification (C48B precedent); no secrets display; no force-push/history rewrite; no push.

## FASE 0 gates

### 0.1 Devin CLI docs probe

OUTCOME: capability facts relevant to today's candidates confirmed against primary docs
CHECK: webfetch docs.devin.ai sections on subagents/model routing
EXPECT: URLs + read evidence or BLOCKED
EVIDENCE: pending

### 0.2 Doc vs disk

OUTCOME: media_osint pipeline language handling on disk matches/mismatches what cards assume
CHECK: read extensions/media-tools/media_osint.py language-related code; grep for asr-lang-map consumption
EXPECT: exact lines showing whether description-vs-ASR language audit exists
EVIDENCE: pending

### 0.3 Trusted sources

OUTCOME: claims used for candidates carry primary-source citations
CHECK: per-candidate source reads
EXPECT: SOURCE_REGISTER rows with accepted/rejected
EVIDENCE: pending

### 0.4 Best practices

OUTCOME: fan-out/rate-limit and language-audit practice mapped to decisions
CHECK: targeted reads (docs, prior ledgers, in-repo evidence)
EXPECT: practice -> source -> decision matrix
EVIDENCE: pending

### 0.5 Past errors (git history)

OUTCOME: fix/revert lessons relevant to candidates
CHECK: git log --oneline -30; git log --diff-filter=D --oneline -15
EXPECT: lessons list with hashes
EVIDENCE: pending

### 0.6 Current state

OUTCOME: reproducible baselines
CHECK: git status --short; python audit.py; python -m pytest tests -q -n auto --dist loadfile
EXPECT: counts captured before edits
EVIDENCE: pending (audit+pytest running in background since 10:40)

### 0.7 Synthesis

OUTCOME: prioritized candidate list C52+ with coverage matrix
CHECK: all INPUT_REGISTER ids have disposition
EXPECT: no input disappears
EVIDENCE: pending

## Cycles

(populated as they run)


## FASE 0 evidence (compressed)

- 0.1 scoped-out with justification: candidate is extension-internal Python logic; no Devin CLI capability constrains it. Prior-session verified capability tables remain in-repo (ledger 20261217/18, notes/extraction-3texts). Compressed-window decision logged per contract.
- 0.2 doc vs disk: SKILL.md prescribes canonical sequence asr -> language-audit -> reasr -> language-audit -> coverage with artifacts asr-language-audit.json/asr-reasr-report.json (lines 128-160). DISK: batch dir had ZERO audit/reasr artifacts before today; coverage is fail-closed on missing audit (load_stage_json required=True, media_osint_pipeline.py:414-431). Mismatch = operator sequence omission, plus code-level dub blind spot. Evidence: ls .devin/research/media-osint-20261220-visualcited (10:52).
- 0.3 sources: batch artifacts read directly (inventory.json, info.json files, asr-language-audit.json pre/post). Accepted. No web claims needed for this candidate.
- 0.4 practice matrix: fail-closed gates + destructive-overwrite refusal (atomic hardening matrix) -> decision: forced re-ASR must not fire when platform metadata confirms audio language. applied.
- 0.5 git history: 680ca6f8 isolation lesson (state poisoning), 17a09e6d matrix-gap lesson (single-host blind validation). Lessons applied: fixture isolation uses tmp_path; no test infra shared state.
- 0.6 baselines: audit.py exit 1 pre-change (CHANGELOG missing refs #762/#763/#768/#769/#771/#772, pre-existing debt); pytest tests 5803 passed 1 failed (test_audit_exits_zero, same pre-existing cause), 82 skipped, 222.87s. git status pre-change: clean except yt-dlp.conf untracked.
- 0.7 synthesis: C52A selected (dub-blind language audit). Deferred candidates documented below.

## Cycle C52A - dub-aware language audit

### Passo 1 OBSERVAR (evidence)

Reproduction commands on the real batch:
- `python extensions/media-tools/media_osint.py language-audit --out .devin/research/media-osint-20261220-visualcited` (pre-change): vsh0b4R8g8Q status auto-ok expected=unknown detected=en (heuristic too weak on URL-heavy PT description: metadata_language desc-only -> unknown pt=0 en=0 accents=1); EA2FNqWaDHM needs-review exp pt det es routing toward forced PT re-ASR of Spanish dub audio; etBc-b04Jyg needs-review exp en det de.
- info-json probe: EA2F language es-US, NjYI ar, 42RG ar, etBc de-DE, ruE1 bn, uxXW pt, vsh0b4R8g8Q en-US. Platform metadata agrees with ASR detection in every dub case - a reliable dub signature the audit never read.
- Failure chain: mismatch -> needs-review -> plan -> forced re-ASR in expected language -> forced transcript "valid" -> status corrected -> canonical becomes garbage transcription of dub audio, destroying the valid dub transcript. Structural, reproducible with fixtures.

### Passo 2 CRITICAR

- Regra violada: Rule 15/12 evidence standards (wrong-language garbage quoted as verbatim poisons research cards; vsh0b4R8g8Q card documents dub contamination manually).
- Comportamento atual: forced re-ASR fires on any metadata/ASR mismatch regardless of cause.
- Intencao positiva: correct genuine ASR misdetection (pt audio misdetected en) - legitimate and worth preserving.
- Por que falha apesar da intencao: no signal distinguishing misdetection from platform auto-dubbing; info-json language field unread.

### Passo 3 GERAR ALTERNATIVAS

| Alt | Descricao | Arquivos | Risco | Metrica/VF | Prob. |
|-----|-----------|----------|-------|------------|-------|
| 1 | inventory rows gain metadata_language field; audit consumes row | stages+pipeline+tests | inventory format migration, cache invalidation | same VFs | media |
| 2 | audit reads meta/<id>.info.json directly (language, audio_language fallback); dub-suspect status; title joins heuristic input | pipeline+tests+SKILL.md | heuristic shift can flip borderline rows | 5 new tests + 34 regression + real-batch rerun | alta |
| 3 | only suppress plan rows when info==detected, keep needs-review status | pipeline | smallest diff but misleading status persists | same | media |

Selected: Alt 2 - single-module change, no format migration, correct semantics (dub-suspect is informational, not an error).

### Passo 4 REVISAR

CHANGE_CLASS: script-behavior + doc.
Files: extensions/media-tools/media_osint_pipeline.py (base_language helper, title+desc heuristic input, info language read, dub-suspect branch, info_language row field, dub_suspect_count), tests/test_media_osint_asr_language.py (5 new tests), skills/media-osint/SKILL.md (audit contract documentation).
TDD evidence: RED `pytest tests/test_media_osint_asr_language.py -q -k 'dub or info_language or title_strengthens'` -> 4 failed 1 passed; GREEN after implementation -> 39 passed in 4.95s.

### Passo 5 VALIDAR

- Regression: 39/39 test_media_osint_asr_language.py green.
- End-to-end on real batch: post-change rerun -> dub-suspect=4 (EA2F exp pt/det es/info es-US; etBc en/de/de-DE; jLUd en/ar/ar; vsh0b4R8g8Q pt/en/en-US), needs_review 3->0, plan rows 0. Matches card-level manual analysis exactly, including jLUddrUzlf0 previously hand-overridden in asr-lang-map.json.
- held-out: running (background heldout-post).
- full suite: pending.

### Passo 6 FUTURE PACE

| Cenario | Resultado |
|---|---|
| all-original-language batch | info==detected==expected -> auto-ok unchanged; dub logic inert. beneficiado/neutro |
| dub-heavy batch (like today) | dub-suspect prevents garbage re-ASR, provenance explicit. beneficiado |
| genuine misdetection (pt audio detected en) | info pt != detected en -> legacy needs-review + forced re-ASR preserved. beneficiado |
3/3 beneficiados ou neutros.

### Passo 7 ECOLOGICAL CHECK

- coverage: dub-suspect not in bad_audit_statuses -> canonical valid -> green (suite confirms).
- reasr: empty plan is explicit no-op by design (test_reasr_empty_plan_noop).
- overrides: operator lang-map precedence unchanged.
- no held-out edits, no secrets, scope respected (extensions/, tests/, skills/).

### Passo 8 SIMULAR

- sync-manifest applied: {"ok": true, "applied": ["skill:media-osint"]} - hash drift repaired.
- audit.py post-change: exit 0, Errors 0 (baseline exit 1). Remaining warnings are environmental live-drift noise (data/tool-categories.json pre-existing, config.json ledger drift) plus expected pre-commit drift on the edited files.
- Auto-avaliacao: quando esta regra carrega, o audit passa a ler meta/*.info.json antes de rotular mismatch; um operador rodando a sequencia canonica em batch com dubs nao destroi mais transcripts validos. Conflito com comportamentos otimizados: nenhum - needs-review/forced re-ASR preservado para misdeteccao genuina.

### Passo 9 CLASSIFICAR

- baseline: pytest tests 5803 passed / 1 failed (test_audit_exits_zero, causa pre-existente CHANGELOG) / audit exit 1
- pos-estado: pytest tests 5809 passed / 0 failed / 82 skipped em 207.48s; held-out 1113 passed em 40.87s; audit exit 0 Errors 0
- metrica real do ciclo: needs-review misroutados no batch real 3 -> 0; dub-suspect provenance rows 0 -> 4 (EA2F, etBc, jLUd, vsh0b4R8g8Q); forced re-ASR garbage chain eliminada; regression file 39/39.
- delta: +5 testes novos +1 falha pre-existente eliminada pelo changelog backfill.
CLASSIFICACAO: MELHOROU (held-out passou, metrica real melhorou, sem efeitos colaterais)

### Passo 10 REPETIR OU CONVERGIR

- IN1 applied (planejamento + self-improvement executados na janela; versioning em andamento)
- IN2 applied via C52A
- IN3 deferred -> C52C com motivo registrado
- IN4 deferred (fora do escopo do loop; pendencia documentada na agenda)
- C52B/C52C deferred com evidencia. Janela residual insuficiente para novo loop completo antes do hard stop 13:00; convergencia do conjunto medido declarada para C52A.

ESTADO: validada | PUSH_COMMIT: commits locais autorizados pelo goal, push nao autorizado

## Deferred candidates (INPUT coverage)

- C52B (deferred): chained orchestration command for the canonical 9-step sequence - operator omission this morning is the root process failure; implementation exceeds the 2.5h window. Evidence: zero audit artifacts in batch pre-today.
- C52C (deferred): free-model rate-limit resilience in fan-out guidance (IN3) - external-dependent validation infeasible in window.
- IN4 (deferred, not improvement-loop scope): media batch card completion 66/75 + dossier.
