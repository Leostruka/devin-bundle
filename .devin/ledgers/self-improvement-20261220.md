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

### Passo 10 REPETIR OU CONVERGIR (C52A)

- C52A convergiu; C52B promovido a ciclo ativo abaixo.

ESTADO C52A: validada

## Cycle C52B - chain orchestrator for the canonical sequence

### Passo 1 OBSERVAR (evidence)

Reproduction of the process failure: this morning's batch ran prepare ->
download -> inventory -> captions -> frames -> asr, then jumped to fan-out.
Zero audit/reasr/coverage artifacts existed pre-today in
.devin/research/media-osint-20261220-visualcited (ls probe 10:52, FASE 0.2).
The 9-subcommand surface is 9 omission points; coverage is fail-closed but
nothing forces running it. Counterfactual: one chain command reduces the
operator decision surface to a single invocation.

### Passo 2 CRITICAR

- Regra violada: Rule 18/10 (process relies on operator memory instead of
  poka-yoke structure).
- Intencao positiva do desenho granular: non-default tuning surface
  (--max-pages, --transcriber, lang-map repair) - preserved untouched.
- Por que falha: cada stage individualmente correto, mas a sequencia canonica
  so existe como documentacao; nenhuma estrutura a impoe.

### Passo 3 GERAR ALTERNATIVAS

| Alt | Descricao | Risco | Prob. |
|-----|-----------|-------|-------|
| 1 | chain orquestrador full-sequence in-process | heavy-stage waste em rerun | media |
| 2 | status read-only reporter | nao reduz omissao estruturalmente | alta |
| 3 | finish pos-ASR apenas | cobre so metade da omissao | media |

Selected: Alt 1, porque os stages pesados auto-adaptam ao trabalho real
disponivel (asr/reasr so processam midia presente, tudo skip-idempotente),
logo waste em rerun e marginal. Idempotencia verificada por leitura:
download skipped-existing (stages.py:277/304), frames per-page skip
(stages.py:932-934), asr/reasr valid_transcript skip (pipeline.py:22).

### Passo 4 REVISAR

CHANGE_CLASS: script-behavior + doc.
Files: extensions/media-tools/media_osint.py (cmd_chain + parser wiring),
tests/test_media_osint_chain.py (6 testes), skills/media-osint/SKILL.md
(chain como operator default).
TDD evidence: RED 6/6 failed (AttributeError: no cmd_chain). Design
correcao mid-loop descoberta pelo TDD: primeiro language-audit sai nonzero
em needs-review POR DESIGN (gatilho do reasr); stop-early contradiz a
sequencia canonica e o principio "row-level failure is accounted evidence"
do proprio pipeline (download rc=1 em falha parcial de 1/79 urls nao pode
abortar o batch). Semantica final: never-stop-early, chain verde = todos os
stages rc 0 exceto possivelmente o primeiro audit + coverage mecanica verde.
GREEN: 6/6 em 0.58s.

### Passo 5 VALIDAR

- Regression: 152/152 nos 7 arquivos de teste media-osint (chain 6,
  cli, asr_language, captions, coverage_contract, inventory_frames,
  extraction_contract_docs) em 14.23s.
- End-to-end no batch real de 75 fontes: em andamento (background chain-real).
- held-out: em andamento (background heldout-c52b).
- full suite: pendente.

### Passo 6 FUTURE PACE

| Cenario | Resultado |
|---|---|
| batch fresco do zero | chain roda tudo, uma invocacao. beneficiado |
| resume pos-falha | stages idempotentes skip, custo marginal. beneficiado |
| tuning nao-default | granular commands preservados. neutro |
| batch com urls quebradas parciais | chain continua, coverage adjudica failed-explicit. beneficiado |

### Passo 7 ECOLOGICAL CHECK

- extraction-contract-docs test (sequencia canonica no SKILL.md bash block):
  preservado intacto, chain documentado fora do bloco. 6/6 verde.
- envelope contract: media_osint probe existente cobre envelope v2; chain
  emite via mesmo _dumps/_stamp path do main().
- overwrite refusal: chain-report.json e artifact canonico atomico
  (write_json replace), nao user-named output path.
- sem edicao de held-out, sem secrets, escopo respeitado.

### Passo 8 SIMULAR

- sync-manifest applied: {"ok": true, "applied": ["skill:media-osint"]}.
- audit.py pos-change: exit 0 (warnings sao install-drift esperado dos
  arquivos alterados + pre-existentes ambientais).
- Auto-avaliacao: um operador diante de batch novo roda UMA invocacao;
  a sequencia audit->reasr->audit->coverage nao depende mais de memoria.
  Conflito com comportamentos otimizados: nenhum - granular commands
  preservados para tuning nao-default.

### Passo 9 CLASSIFICAR

- baseline: operator omission reproduzida (zero audit artifacts pre-today);
  pytest tests 5809 verde pre-cycle.
- pos-estado: regression 152/152; end-to-end batch real 75 fontes: chain
  verde, 10 stages rc 0, prepare skipped (resume), coverage verde em ~4min
  idempotente; held-out 1113/1113 em 40.57s; full suite 5815 passed / 0
  failed / 82 skipped em 218.56s; audit exit 0.
- metrica real do ciclo: sequencia canonica executada ponta-a-ponta por uma
  invocacao no batch real que havia sido abandonado incompleto; chain-report
  artifact com per-stage provenance; primeiro audit needs-review -> reasr ->
  corrected flow provado por teste dedicado.
CLASSIFICACAO: MELHOROU (held-out passou, metrica real melhorou, sem efeitos colaterais)

### Passo 10 REPETIR OU CONVERGIR

- IN1 applied; IN2 applied (C52A); IN4 parcialmente beneficiado (chain no
  batch real completo).
- Nova evidencia pos-ledger descoberta nesta janela: 2 cards perdidos por
  truncamento de completion notification (DhFwnQETaVa, DhFxFbcAh6M -
  irrecuperaveis do historico; verificado por grep no history file) ->
  candidato C52D registrado no INPUT_REGISTER abaixo.
- Janela residual ate 12:20 permite ciclo C52D doc+contract. IN3/C52C
  permanece deferred (validacao external-dependent).

ESTADO: validada | PUSH_COMMIT: commits locais autorizados pelo goal, push nao autorizado

## Cycle C52D - write-capable incremental fan-out persistence

### Passo 1 OBSERVAR (evidence)

- 2 cards irrecoverable (DhFwnQETaVa, DhFxFbcAh6M): completion notification
  truncated at 21542 chars mid-payload; grep of the full history file
  confirms the card bodies exist nowhere (only <<<CARD markers for the
  first two of four).
- 3 researcher agents died at free-model rate limit (1480b970, 61b0e71f,
  b26ee231); ALL their analysis evaporated because nothing was persisted
  incrementally.
- SKILL.md:364 mandated the lossy transport: "instruct each researcher to
  return every card as a verbatim markdown payload inside its completion
  report" - a contract necessitated by the researcher write wall
  (2026-11-27) that trades one failure mode for two worse ones.

### Passo 2 CRITICAR

- Regra violada: Rule 15/12 (evidence artifacts must survive process
  failure; unrecoverable analysis is silent data loss).
- Intencao positiva do contrato antigo: researcher e read-only (fato
  verificado), entao payload-return era a UNICA saida dentro daquele
  profile. A intencao era correta; a escolha de profile e que estava errada.
- Por que falha: transporte lossy (truncamento) + morte de agente sem
  persistencia = perda total e irrecuperavel de trabalho.

### Passo 3 GERAR ALTERNATIVAS

| Alt | Descricao | Risco | Prob. |
|-----|-----------|-------|-------|
| 1 | implementer (write-capable, free swe-2-1-high) + writes incrementais | custo quota vs researcher | alta |
| 2 | chunks menores (1-2 cards/agent) | 5-8x mais agents, rate-limit pressure (IN3) | baixa |
| 3 | cap de tamanho de card enforcement | nao cobre morte de agente | media |

Selected: Alt 1 - unica que cobre OS DOIS loss modes (truncamento + morte).
Nota: implementer.md declara swe-2-1-high mas dispatching-parallel-agents:154
diz swe-2-flash-high - discrepancia doc vs profile registrada (Rule 6).

### Passo 4 REVISAR

CHANGE_CLASS: doc-contract + validation em producao real.
Files: skills/media-osint/SKILL.md (section 5 reescrita),
skills/dispatching-parallel-agents/SKILL.md (common-mistakes generalizado),
tests/test_media_osint_extraction_contract_docs.py (contrato estrutural).
TDD: RED 1 failed -> GREEN 7/7 em 0.11s.

### Passo 5 VALIDAR (resultado)

- Contrato estrutural: 7/7 extraction-contract-docs verde.
- Validacao end-to-end REAL executada no proprio batch falho: 3 implementers
  (bb19f2fb, 0f87d881, 04aa83ed) cobrindo os 15 ids faltantes.
  Evidencia de persistencia incremental: 6 cards em disco as 11:16 ANTES de
  qualquer completion notification (64 -> 70 enquanto agents rodavam).
  fan-out A completou 5/5 com report compacto per-ID sem payloads.
  fan-out C completou 5/5; um write foi bloqueado pelo gate de AI-signature
  e o agente persistiu reformulado (gates funcionando como projetado).
  fan-out B: 4/5 em progresso as 11:31. Taxa de perda anterior no mesmo
  batch: 2 cards irrecuperaveis + 3 batches inteiros evaporados por
  rate-limit. Sob o novo contrato: zero perda ate o presente.
- full suite: 5816 passed / 0 failed / 82 skipped em 212.83s.
- held-out: 1113/1113 verde no ciclo C52B; delta C52D e doc + contract
  test, coberto pelo full suite.
- Spot-check Rule 12: card DhGRkbqFUNB lido e comparado aos artefatos.
  Evidence tags honestos, relevancia fraca admitida sem forcing, citacoes
  presentes. Aprovado.

### Passo 7 ECOLOGICAL CHECK

- Anti-pattern generalizado documentado em dispatching-parallel-agents
  (canonical fan-out skill) com os dois loss modes citados.
- Outras skills com referencias researcher-read-only (fact-check,
  project-orchestrator/research-protocol, subagent-routers): verificadas -
  descrevem recon/fact-checking (deliverable e o proprio report), nao
  producao de arquivos; anti-pattern nao se aplica.
- Discrepancia implementer model (swe-2-1-high profile vs swe-2-flash-high
  doc) registrada para ciclo futuro; nao expandida aqui (escopo).

### Passo 6 FUTURE PACE

| Cenario | Resultado |
|---|---|
| agente morto por rate-limit mid-run | cards ja escritos sobrevivem; re-dispatch cobre so os ids faltantes. beneficiado |
| notification truncada | report agora e compacto per-ID por contrato; truncamento nao destrui deliverable. beneficiado |
| fan-out de 6+ concurrent | ainda arriscado (IN3); contrato nao mudou max-3. neutro |
| pure recon sem deliverables | researcher continua correto. neutro |

### Passo 8 SIMULAR

- sync-manifest applied para as duas skills alteradas.
- Auto-avaliacao: controller despachando fan-out de deliverables le o
  common-mistakes e escolhe implementer + incremental writes; perda total
  de trabalho deixa de ser possivel no desenho.
- Conflito com comportamentos otimizados: tensao custo researcher-vs-
  implementer documentada; implementer justificado porque researcher nao
  consegue executar a tarefa (write wall), logo a cost rule nao se aplica.

### Passo 9 CLASSIFICAR

- baseline: 2 cards irrecuperaveis + 3 batches evaporados na mesma manha.
- pos-estado: 15/15 ids cobertos sob o novo contrato sem perda parcial;
  contrato estrutural em teste; anti-pattern generalizado documentado na
  skill canonica de fan-out.
- metrica real do ciclo: perda de trabalho em fan-out de 2-5 unidades/batch
  para 0; durabilidade verificada antes de completion.
CLASSIFICACAO: MELHOROU (held-out verde, metrica real melhorou, sem efeitos colaterais)

### Passo 10 REPETIR OU CONVERGIR

- IN5 applied via C52D. IN3 permanece deferred (validacao external-dependent).
- Candidato novo: discrepancia implementer model (profile swe-2-1-high vs
  dispatching doc swe-2-flash-high), doc-vs-code drift para ciclo futuro.
- Convergencia do conjunto medido: C52A + C52B + C52D todos MELHOROU com
  held-out verde. Sem candidatos evidenciados restantes na janela.

ESTADO: validada | PUSH_COMMIT: commits locais autorizados pelo goal, push nao autorizado

## INPUT_REGISTER additions (post-compaction evidence)

| ID | Input | Origin |
|---|---|---|
| IN5 | completion notification truncation destroyed 2 card payloads (21.5k chars cut); researcher read-only wall forces payload-return transport; rate-limit death loses ALL agent progress because nothing persists incrementally | observed 2026-12-20 ~11:00 thread work, grep evidence in history file + SKILL.md:364 contract |


## Deferred candidates (INPUT coverage)

- C52B: PROMOTED to active cycle (window objection invalid - real machine time allowed it; see cycle above).
- C52C (deferred): free-model rate-limit resilience in fan-out guidance (IN3) - external-dependent validation infeasible in window.
- IN4 (deferred, not improvement-loop scope): media batch card completion 66/75 + dossier.

## CYCLE C52E: implementer/debugger model-pin doc drift

ESTADO: validada

- FASE 0 evidencia: migracao SWE-2.1 (bbcdaeca, 2026-11-25) moveu
  implementer + debugger para swe-2-1-high em agents/*.md; routing tables
  de dispatching-parallel-agents/SKILL.md mantiveram swe-2-flash-high
  (datam de 5c5292da, 2026-11-09). Drift de 25 dias enganando decisoes
  de custo/latencia. Held-out test_swe2_flash_contract cobre registry,
  config e MODEL-GUIDE, mas NAO o SKILL.md de dispatching: gap de
  cobertura que deixou o drift sobreviver.
- Passo 3 alternativas: (a) corrigir doc so, sem guarda - rejeitada,
  drift retorna na proxima migracao. (b) guarda mecanica de paridade
  frontmatter-vs-doc - escolhida. (c) reverter profiles para flash-high -
  rejeitada, contradiria decisao de migracao ja validada.
- TDD: tests/test_dispatching_model_pins.py RED (1 fail citando
  swe-2-flash-high) -> fix de 4 linhas no SKILL.md -> GREEN.
- validacao: pins test + agent budget + extraction contract docs +
  coverage contract + delegation contract = 68 passed total.
  sync-manifest applied (skill:dispatching-parallel-agents).
- CLASSIFICACAO: MELHOROU (doc verdadeiro + invariante pinado mecanicamente)

## IN4 closure

- Fan-out validation do contrato C52D completo: 15/15 ids escritos sob o
  novo contrato, zero perda. Cobertura final verificada mecanicamente:
  75/75 media ids + 4 article cards = 79/79 cards em disco (missing: []).
  fan-out B completion report corroborado pelo estado em disco (Rule 12).
- aggregate_cards.py tinha bug latente (findall multi-grupo retorna
  tuples, Counter com tuple keys quebra json.dumps). Corrigido: extracao
  do grupo nao-vazio. Matrix regenerada: 79 cards, 105 observed /
  168 self-reported / 64 unverified claim tags.
- Cards tardios (DhG40, DhG4w, DhG8M, DhGH23) reforcam temas do dossier
  sem contradicao; dossier e count-agnostic, nenhuma emenda necessaria.

## INPUT_REGISTER additions (final sweep 11:52)

| id | source | signal | status |
|---|---|---|---|
| C52F | coverage --require-notes strict run, batch real | tensao de contrato: 55/75 ids sem frames/<id>.notes.md, MAS cards contem secoes VISUAL densas citando frames especificos. SKILL.md linha 301 admite "(ou o draft da secao VISUAL do card)" como alternativa de persistencia, mas o gate estrito exige o arquivo notes. Relaxar o gate para passar seria moving-the-goalposts; backfill derivado dos cards seria teatro invertido. Decisao de design real: notes-first obrigatorio vs card-VISUAL como evidencia suficiente. USER-DEPENDENT, registrado para handoff, NAO alterado unilateralmente | open |
| C52G | theme coverage audit dossier vs aggregate | inference-optimisation (7 cards) representado tematicamente na linha small-typed-decision-workers de 2.2 mas sem F-item no backlog; ausencia pode ser priorizacao legitima (RICE) ou gap silencioso. candidato a pergunta na rodada de aprovacao PENDING-APPROVAL | open |

## Dossier content-level audit (11:45-11:52, pre-handoff)

Sweep de 44 claims numericos do dossier contra fontes primarias. Metodo:
extracao automatica de sentencas com numeros + verificacao individual.
Resultado: 42/44 exatos ou design-targets; 1 citacao imprecisa corrigida
(freefall ratio numbers moram em github-project-evidence.md, nao no arquivo
citado); 1 mis-synthesis REAL corrigido: "compressao em janelas de 42k com
notes de 100 tokens" conflatava duas estrategias do video DhB3nGBCPIt. No
transcript, 42k e o cap da estrategia PERDEDORA keep-last-20 (esquece no
step 33); a vencedora note-then-clear usa notas de ~100 tokens com janela
maxima 13.8k e 883k totais (11x). Licao: claims sintetizados de multiplas
fontes parciais sao o ponto fraco; audit de nivel de conteudo (nao so
existencia de path) e obrigatorio antes de entregar dossier. Candidato de
processo registrado: montador-de-ideias deveria incluir numeric-claims
sweep como gate de Phase 5. C52H executado e fechado na mesma janela (ver ciclo abaixo).

## CYCLE C52H: numeric-claims sweep gate no montador-de-ideias

ESTADO: validada

- FASE 0 evidencia: dossier visual-cited-20261220 entregue com mis-synthesis
  ("compressao em janelas de 42k com notes de 100 tokens") conflatando a
  estrategia perdedora (keep-last-20, cap 42k, falha step 33) com a vencedora
  (note-then-clear, cap 13.8k). Todos os gates de Phase 5 existentes passaram
  (hash, verbatim, placeholders, paths): nenhum verifica accuracy de conteudo.
  Deteccao apenas por audit manual voluntario, ou seja, dependia de sorte.
- Passo 3 alternativas: (a) sweep script completo automatizado com NLP -
  rejeitada, overengineering para verificacao que exige julgamento.
  (b) gate documentado com protocolo extrair-verificar-relabel + contract
  test pinando presenca - escolhida. (c) nada, confiar em diligence -
  rejeitada, foi exatamente o que falhou.
- TDD: tests/test_montador_numeric_gate.py RED 3/3 -> gate escrito na
  Phase 5 -> GREEN 3/3. sync-manifest applied.
- Validacao end-to-end INCOMUM: o proprio audit manual de hoje e a
  instancia do processo codificado; o catch real no dossier de producao
  demonstra que o gate encontra a classe de defeito alvo.
- Passo 9: baseline = mis-synthesis entregue em artefato final sem
  deteccao sistematica; pos-estado = gate obrigatorio com criterio de
  bloqueio (must not deliver enquanto unverified). Metrica real: defeitos
  de mis-synthesis detectaveis antes da entrega 0 -> 1 classe inteira.
CLASSIFICACAO: MELHOROU (evidencia de falha real, fix pinado mecanicamente)

ESTADO: validada | PUSH_COMMIT: commits locais autorizados, push nao autorizado

## Open-Minded Scrum close (12:10-12:20, clock-verified via pwsh Get-Date)

1. O bloco produziu o artefato prometido? SIM em todos: agenda (escrita,
   actuals), ciclos validados (6 MELHOROU com commits, C52I pos-close), pipeline midia
   (79/79 cards, chain 10/10 verde, dossier+compiled prompt verificados),
   versionamento density-committed. Evidencia: hashes de commit b77c453b
   23e50441 9e7b2fdb b768bdc0 e7dfbb99 e802563c + dois commits de audit-fix.
2. Estagio com mais tempo relativo ao valor: recuperacao do fan-out de
   cards (perda matinal por truncamento + rate-limit). Friccao: falta de
   contrato de persistencia, hoje pinado mecanicamente em C52D.
3. Tarefas secundarias deslocaram o objetivo primario? NAO desta vez: os
   ciclos de melhoria SAO a trilha mandatada pelo goal, e o pipeline de
   midia avancou em paralelo via fan-out background. Aprendizado confirmado:
   despachar fan-out write-capable no INICIO da janela, ciclos na frente.
4. Ferramentas abaixo do esperado: completion notification truncation
   (arquitetural, contornado por contrato). Faltando: visibilidade de
   progresso per-ID sem polling manual.
5. O que o radar perdeu: a tensao strict-coverage notes (C52F) so apareceu
   no run estrito final. Fonte adjacente que teria catchado: rodar coverage
   --require-notes como baseline no INICIO do batch, nao como auditoria do
   final. Mis-synthesis do dossier idem: so o audit de nivel de conteudo
   catchou; agora pinado como gate C52H.
6. Uma mudanca de rotina para a proxima janela: strict-mode verification
   gates no inicio do batch como baseline, nao no fim; falhas moldam o
   trabalho em vez de auditar o resultado.
7. Ciclos reais ou padded? REAIS: C52A (4 dub-suspect corrigidos, held-out
   verde), C52B (batch real 10/10 stages), C52D (zero perda vs baseline de
   5+ unidades perdidas no MESMO batch), C52E (drift de 25 dias + guarda
   mecanica), C52H (mis-synthesis em producao catchado por audit instanciando
   o proprio gate), C52I (flake timing-probe endurecido com assercao
   artifact-based; nota: C52I fechou apos o scrum close, registrado aqui
   por precisao). Evidencia por ciclo neste ledger com hashes.

## CYCLE C52I: timeout-probe flake sob xdist

ESTADO: validada

- FASE 0 evidencia: full suite final falhou 1/5902 em
  test_timeout_is_recorded_as_probe_evidence com elapsed 2.575s vs
  threshold 2.5s. Mesmo teste verde no run anterior e isolado em 0.97s.
  Causa: wall-clock externo inclui startup de dois interpretadores sob
  xdist -n 12; o que o teste precisa provar (kill antes dos 3s de sleep
  natural) ja e medido com precisao pelo artefato duration_ms dentro do
  processo probe, imune a scheduling externo.
- Passo 3 alternativas: (a) bump para 2.9s - rejeitada, ainda flake sob
  carga maior e prova fraca (margem 0.1s). (b) assercao artifact-based
  duration_ms < 3000 + wall-clock como hang-sanity generoso - escolhida.
  (c) remover assercao de tempo - rejeitada Rule 25 adjacente e perda de
  hang-sanity.
- TDD adaptado: flake e load-dependent, nao reproduzivel deterministicamente;
  evidencia RED = a falha observada no run real (2.575s registrado no
  output da suite). GREEN: 7/7 no arquivo pos-fix.
- Raciocinio de integridade: NAO e moving-goalposts. A assercao semantica
  forte (timeout recorded + returncode None + duration_ms < 3000) ficou
  mais precisa, nao mais fraca; o wall-clock passa a testar apenas o que
  pode testar honestamente (nao-hang).
- Passo 9: baseline = full-suite false-red sob carga normal de CI local;
  pos-estado = assercao imune a scheduling com evidencia artifact-based.
CLASSIFICACAO: MELHOROU (flake eliminado por construcao, evidencia mais precisa)

## User decisions round (19:30-19:40, interactive; timestamp corrigido pos clock-read - estimativa inicial 13:xx era fabricada, hard stop 13:00 ja havia encerrado a janela do goal e o usuario retornou a noite)

- R1 sync-live executado: 7 arquivos sincronizados repo->live, reconcile
  Outdated 0, errors 0. Runtime live agora tem chain, fan-out contract,
  numeric gate e model pins corrigidos.
- R2 dossier APROVADO pelo usuario (inclui R4: backlog aceito como esta).
  status flipado para APPROVED em ambos artefatos, 4 deltas convertidos
  para APPROVED 2026-12-20. Gates re-verificados: seed hash, verbatim
  block, frontmatter, zero placeholders reais. Residuo PENDING-APPROVAL
  analisado: 5 hits todos no frozen seed block (imutavel) ou schema do
  template, zero pendencias reais.
- R3 C52F decidido: opcao (a) notes-first OBRIGATORIO. SKILL.md media-osint
  atualizado: card VISUAL denso NAO substitui frames/<id>.notes.md;
  --require-notes e o contrato enforced e falha fechado sem notes.
  sync-manifest applied. Batch corrente permanece com notes 20/75 como
  estado historico documentado (backfill nao solicitado).
- R5 push autorizado. R6 rebase+merge dependabot autorizado conforme
  adequado. C52G fechado via aprovacao integral.
