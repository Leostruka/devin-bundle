---
schema_version: 1
artifact: .devin/specs/visual-cited-20261220-bundle-refinement-compiled-prompt.md
dossier_ref: .devin/specs/visual-cited-20261220-bundle-refinement-idea-dossier.md
original_prompt_sha256: 4a4776e2cbe7f1f1e2018d9bb3f6948274cc7397174e1a7141edbfd63faa93c9
status: APPROVED
date: 2026-12-20
---

# Super-Prompt Compilado: Refinamento Evidence-First do Devin Bundle (batch 2026-12-20)

## 1. Prompt Original (Preservado Intacto)

> SHA-256: `4a4776e2cbe7f1f1e2018d9bb3f6948274cc7397174e1a7141edbfd63faa93c9`

```text
# Montador de Ideias

## Overview

Transform any seed project idea or raw prompt into two verified, traceable artifacts (MACRO track; MICRO seeds skip artifacts, see Scope Triage):
1. **Investigative & First-Principles Dossier** (`.devin/specs/<slug>-idea-dossier.md`)
2. **Compiled Master Prompt** (`.devin/specs/<slug>-compiled-prompt.md`)

Every proposal is grounded in the fundamental axioms of each involved discipline (physical/compute limits, cognitive psychology, economics, software architecture, security, UX) and competitive OSINT or adjacent-pattern evidence proving why and how the design outperforms incumbents and prior art across every axis.

Detail playbooks (load on demand):
- `reference/journalistic-osint-protocol.md` - investigative journalism, public/semi-public leak/fragment mining, competitor teardown, PRISMA-lite + lateral reading.
- `reference/first-principles-justification.md` - first-principles derivation + Ex-FAANG PM (JTBD/RICE/Kano) + Principal Tech Lead/Architect (Deep Modules, ADRs with kill criteria, NFR budgets) + bundle philosophies.
- `reference/atomic-modular-hardening.md` - atomic-level and modular-level hardening and optimization matrices.
- `reference/contact-surfaces-excellence.md` - contact surface design bar: **Facilitar, Resolver, Impressionar, Ser Intuitivo**.
- `templates/idea-dossier.md` and `templates/compiled-prompt.md` - mandatory output schemas.

## Scope Triage (run BEFORE the pipeline)

Size the seed like `task-sizer`; wrong sizing is the main way this skill wastes effort:

| Track | Trigger | What Runs | Output |
|---|---|---|---|
| **MICRO** | Bugfix, single-feature change, copy/design tweak inside an existing codebase | Phase 0 verbatim capture + first-principles justification inline; skip Phases 1-5 | The design rationale lands directly in code/commit. NO dossier artifacts |
| **MACRO** | New product/tool/agent, multi-system capability, "turn this idea into a spec" | All phases 0-5 | Both `.devin/specs/` artifacts |

Never run the MACRO pipeline on a MICRO seed: a dossier for a one-file fix is token waste and process theater.

<HARD-GATE>
1. ORIGINAL PROMPT IMMUTABILITY: Write the verbatim seed to `.devin/specs/<slug>-seed.txt`, then compute `original_prompt_sha256` over LF-normalized file bytes (exact command below). NEVER alter, delete, dilute, or silently reinterpret any requirement from the original prompt.
   - `python -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read().replace(b'\r\n', b'\n')).hexdigest())" .devin/specs/<slug>-seed.txt`
   - LF-normalized means CRLF bytes are canonicalized before hashing. Text artifacts in this bundle are committed with `eol=lf`, so a CRLF working-copy capture must reproduce the same hash after commit or checkout.
2. GUIDANCE BEFORE ANY PROMPT CHANGE: Before adding, modifying, or reframing any part of the original prompt, you MUST ask the user via `ask_user_question` (1-4 questions per call, 2-4 concrete options with trade-offs + recommended stance) to align on the tool's philosophy, the core problem it solves, the acute pain point it heals, and which proposed expansions they approve.
   - BATCH: collect ALL Phase-0 questions into the fewest `ask_user_question` calls possible (max 4 questions/call is a ceiling, not a quota). Same for Phase 5: one Prompt Evolution Table round, not a drip-feed.
   - AFK/AUTONOMOUS (`/goal`, `afk-loop`, unattended): user gates cannot block. Mark the dossier `status: DRAFT-AUTO`, record every unapproved delta in section 2 of the compiled prompt as `PENDING-APPROVAL`, and proceed with the option you recommend. The next interactive session converts PENDING rows via a single `ask_user_question` round.
3. NO DEDUCTION WITHOUT EVIDENCE: Competitor weaknesses, technical limits, and architectural trade-offs must be verified with tools (`researcher` subagent, `agent-reach`, `scrape-tools`, `web_search`, `webfetch`, `grep`, `read`) before being stated as fact (Rule 12).
4. IDEMPOTENT RESUME: before Phase 1, if `.devin/specs/<slug>-idea-dossier.md` exists, hash the current seed and compare with `original_prompt_sha256` inside it. Same hash -> resume from the last incomplete phase (don't re-run OSINT). Different hash -> archive the old dossier (`-vN` suffix) and restart.
</HARD-GATE>

## Pipeline (6 Atomic Phases)

### Phase 0: Anchor & Philosophy Alignment (`ask_user_question`)

1. Write the verbatim seed to `.devin/specs/<slug>-seed.txt` and compute `original_prompt_sha256` over that file (HARD-GATE command).
2. Extract what is already explicit vs. what is underspecified across four axes:
   - **Filosofia da Ferramenta**: worldview, non-negotiable principles, identity.
   - **Problema Raiz**: structural cause vs. symptom.
   - **Dor Real (Pain Point)**: who suffers, how often, cost of inaction, why current workarounds fail.
   - **Restrições Inegociáveis**: stack, privacy/local-first, latency, budget, platform.
3. Run ONE batched frontier round with `ask_user_question` (up to 4 questions, 2-4 options + recommendation). Do not proceed until the user confirms the philosophy and pain-point anchor. AFK/unattended: proceed with recommended options, mark deltas `PENDING-APPROVAL`, dossier `status: DRAFT-AUTO`.

### Phase 1: Journalistic OSINT & Competitor Teardown

**SKIP-GATE**: for internal/personal tools with no market axis (private automations, single-user companions, internal CLIs), replace competitor teardown with *adjacent-pattern recon*: mine the local codebase (`grep`/`glob`), public repos solving the same sub-problem, and postmortems of similar architectures. Still cite sources; still fill the matrix with at least 3 adjacent implementations or prior-art approaches.

Read `reference/journalistic-osint-protocol.md`. Dispatch `researcher` (`model: swe-2-1-max`, free) and/or run `agent-reach`, `scrape-tools`, `web_search`, and `webfetch` to investigate the problem space like an investigative journalist:

- **Direct & Adjacent Competitors**: map market leaders, open-source challengers, and abandoned tools.
- **Furos, Fragmentos & Sinais Semi-Públicos (OSINT)**:
  - GitHub issues/PRs/commits sorted by reactions, bug labels, and unresolved architectural bottlenecks.
  - Job postings & engineering blogs of closed competitors (exposing internal tech debt, scaling ceilings, and stack dependencies).
  - Changelogs, postmortems, CVE advisories, Wayback Machine diffs, public API payloads, and package manifests.
  - User frustration mining (1-3 star reviews, Reddit/HN/X migration threads, "why I quit X" posts) to capture exact pain vocabulary.
  - Local binary/package inspection via `binary-triage` when authorized local artifacts exist.
- **Coverage strata (mandatory before synthesis)** - walk all five; each stratum is either cited or explicitly declared absent, no silent gaps:
  1. **Mainstream** sources (official docs, major publications, top repos/forums).
  2. **Academic / papers** (arXiv, conference sources, papers-with-code).
  3. **Surface-web long-tail** (blogs, Tumblr, Reddit, GitHub issues, changelogs, forums).
  4. **Multilingual / non-English** (at least one non-English pass when the topic has global uptake).
  5. **Diagonal synthesis** separating *evidence* (cited, observed) from *inference* (labeled as such).
  Self-quiz: every stratum cited or declared absent before synthesis.
- **Output**: Competitor Weakness & Opportunity Matrix with primary-source citations.

### Phase 2: First-Principles Truth & Master Architecture Justification

Read `reference/first-principles-justification.md`. Justify every feature and architectural choice from universal fundamentals down to concrete implementation:

1. **Axiomas & Limites Fundamentais da Área**:
   - Compute/hardware physics (CPU cache, RAM footprint, disk IOPS, network RTT, token/context entropy).
   - Human cognitive bounds (Doherty threshold <400ms, Hick's Law, Fitts's Law, Miller's Law, zero-manual mental model).
   - Domain-specific mathematical/economic laws.
2. **Product Master Layer (Ex-FAANG PM / Staff Product Architect)**:
   - JTBD job stories (`When <situation>, I want to <motivation>, so I can <outcome>`).
   - Feature table with explicit **RICE** scores (`Reach * Impact * Confidence / Effort`) and **Kano** class (`Basic`, `Performance`, `Delighter`).
   - North Star Metric + Counter-Metric (to prevent gaming).
   - Aggressive Non-Goals (what the tool refuses to be).
   - **Why Better Than Every Market Alternative**: per-feature proof linking competitor failure mode -> first-principles insight -> our structural advantage -> measurable superiority metric.
3. **Tech Lead & Senior/Principal Software Architect Layer**:
   - Deep Modules (Ousterhout): maximum power behind minimal interface surface.
   - Bounded contexts, data ownership, state machine, and error taxonomy.
   - ADRs with **Top-2 Debate**, **Rejected Alternative**, and explicit **Kill Criterion** (what measurement would force revisiting the decision).
   - Numeric NFR budgets (p50/p95/p99 latency, memory ceiling, cold-start time, failure recovery time).

### Phase 3: Atomic & Modular Hardening + Optimization

Read `reference/atomic-modular-hardening.md`. Specify concrete engineering controls at both granularities:

| Granularity | Hardening (Security, Resilience, Invariants) | Optimization (Latency, Memory, Throughput, Lean Code) |
|---|---|---|
| **Atomic Level** (functions, parsers, queries, I/O calls, prompts, state transitions) | Parse-don't-validate at boundaries; strict schema types; explicit timeouts on all I/O; idempotency keys; overwrite refusal (`--out` guard / `O_EXCL`); constant-time secret checks; UTF-8 pinning; zero secret logging; deterministic exit/error codes. | Algorithmic floor ($O(1)$ / $O(n)$); zero redundant allocations/serialization; streaming over full-file buffering; stdlib-first minimal deps; Rust PyO3 `abi3` core (ADR-003) when CPU/memory-tight. |
| **Modular Level** (modules, seams, IPC/APIs, subagent DAGs, storage layers) | Narrow module seams; contract tests at boundaries; blast-radius isolation (bulkheads/worktrees); fail-closed gates; Envelope v2 provenance (`api_version: 2`, `meta.answered_by`); append-only ledgers; zero circular dependencies. | Critical-path minimization; lazy loading / progressive disclosure; batch perceive-act-verify cycles; zero N+1 queries or chatty IPC; bounded concurrency with backpressure. |

### Phase 4: Contact Surfaces Excellence

Read `reference/contact-surfaces-excellence.md`. Enumerate every surface where a human or agent interacts with the system (CLI, UI/UX, API/SDK, Onboarding/Setup, Error/Recovery messages, Documentation) and design each surface against the 4 mandatory imperatives:

1. **Facilitar**: minimize Time-to-Value (TTV), step count, and cognitive load; zero-config sensible defaults; one-command or one-click happy path.
2. **Resolver**: close the user's loop end-to-end without leaving manual glue steps; errors state exact cause + copy-pasteable fix command.
3. **Impressionar**: sub-100ms feedback where possible, distinctive intentional craft (`impeccable` / `frontend-design`), high-signal telemetry/output that feels 10x sharper than incumbents.
4. **Ser Intuitivo**: zero-manual discoverability, Nielsen heuristics compliance, poka-yoke guardrails that make the wrong action hard and the right action obvious.

### Phase 5: Prompt Delta Approval & Artifact Materialization

1. Present a **Prompt Evolution Table** to the user via `ask_user_question` (one batched round; AFK mode: mark `PENDING-APPROVAL`, proceed with recommendation):
   - Show each proposed addition, refinement, or structural expansion relative to the original prompt.
   - Let the user approve, amend, or reject each delta while guaranteeing 100% fidelity to the original philosophy.
2. Write `.devin/specs/<slug>-idea-dossier.md` using `templates/idea-dossier.md`.
3. Write `.devin/specs/<slug>-compiled-prompt.md` using `templates/compiled-prompt.md` (containing the verbatim original prompt + `original_prompt_sha256` + approved delta log + the self-contained Master Prompt).
4. Verify with commands, not inspection (Rule 15):
   - Recompute the LF-normalized seed hash and prove the verbatim block inside the compiled prompt matches the frozen seed:
     `python -c "import hashlib;print(hashlib.sha256(open('.devin/specs/<slug>-seed.txt','rb').read().replace(b'\r\n', b'\n')).hexdigest())"`
     must equal `original_prompt_sha256` in both artifact frontmatters.
   - `rg -n "TBD|TODO|<[A-Z_]+>" .devin/specs/<slug>-*.md` must return nothing outside the frozen original prompt block.
   - Both files exist and are non-empty; `status:` reflects reality (`APPROVED` only after user approval; `DRAFT-AUTO` if AFK).
5. Offer the downstream handoff (`project-orchestrator`, `planning`, or `grilling`).

## Cross-Skills

- Upstream entry: `/leo` or `ask-bundle` routes raw ideas and prompt-elevation requests here.
- During execution: invokes `research` / `agent-reach` / `scrape-tools` / `binary-triage` for Phase 1 OSINT; applies `architecture`, `security`, `performance`, `lean-code`, and `impeccable` principles in Phases 2-4.
- Downstream handoff: feeds `.devin/specs/<slug>-idea-dossier.md` and `.devin/specs/<slug>-compiled-prompt.md` into `project-orchestrator` (skips P0 Analyst if vision is complete), `planning` (Spec / Plan-doc / Tickets), or the 7-persona Agency Pipeline (`product-manager` -> `tech-lead` -> `art-director` -> `security-auditor` -> `scrum-master` -> `copywriter`). para pesquisa profunda de tudo que aparece visualmente ou e citado, e analise de tudo contra o devin-bundle para gerar insights, ideias de melhoria e refinamento.
https://www.instagram.com/artyomita/reel/DhBQHvBR1G_/
https://www.instagram.com/nothingcyber_/reel/DhAr-xYBoHe/
https://www.instagram.com/algomindapp/reel/DhB3nGBCPIt/
https://www.instagram.com/genius_artificial_inteligence_/reel/DhBKTJ2Mef0/
https://www.instagram.com/olaf.bobryk/reel/DhBhD_Psz4m/
https://www.instagram.com/bennett.spooner/reel/DhBo_0IxBqW/
https://www.instagram.com/scalingwithsoltane/reel/DhA4F5es_9k/
https://www.instagram.com/orcdev/reel/DhCuT_jNdpm/
https://www.instagram.com/githubprojects/reel/DhDOIp4Pz5T/
https://www.instagram.com/rammcodes_/p/DhAxdRRomvV/
https://www.instagram.com/tysn.dev/reel/DhC2vTnBVUG/
https://www.instagram.com/loyal.ai_/reel/DhBZ6CJzpx8/
https://www.instagram.com/cristiancruz/reel/DhEAv9sO-B2/
https://www.instagram.com/theecommguy/reel/DhB18uut7Kn/
https://www.instagram.com/rfa.eletronica/reel/DhEGeLCBJeA/
https://www.instagram.com/salome.business/reel/DhDx1n7IiI0/
https://www.instagram.com/georainbolt/reel/DhBhqJCyvZV/ (metods for find anything by one image)
https://www.instagram.com/alisterfelix/reel/DhDjwFWhNsr/
https://www.instagram.com/devjuniors7/reel/DhCfAjCPLD5/
https://www.instagram.com/the.wisepup/reel/DhEIMu8JmqL/
https://www.instagram.com/coachspitz.ai/reel/DhENERKqp_v/
https://www.instagram.com/lostandlucky/reel/DhERd7aIqvk/
https://www.instagram.com/lostandlucky/reel/DhEUBVqCgBA/
https://www.instagram.com/builtbynus/reel/DhEW__6ycK-/
https://www.instagram.com/cristiancruz/reel/DhEHnxHTqQO/
https://www.instagram.com/avaloniastudio/reel/DhEHvcZzFls/
https://www.instagram.com/euluccapolizeli/reel/DhEXbqQgmuW/
https://www.instagram.com/lostandlucky/reel/DhDrX7fNUbL/
https://www.instagram.com/chiefgyk3d/reel/Dd6YYpVjYss/
https://www.instagram.com/vibecoding.news/reel/DhDPLFDKarR/
https://www.instagram.com/cody.engineering/reel/DhEQQSqCqfR/
https://www.instagram.com/youraveragetechbro/reel/DesEIfyTofn/
https://www.instagram.com/adriansec__/reel/DhENaRrMP80/
https://www.instagram.com/cindiezhu/reel/DhES5o-vmzG/
https://www.instagram.com/robpumpa/reel/DhEM36EyLdU/
https://www.instagram.com/gitfordesign/reel/DhDZaSmtUWk/
https://www.instagram.com/rayfernando1337/reel/Df-rrGbOiaa/
https://www.instagram.com/alex_prompter/reel/DhEWUn2BH34/
https://www.instagram.com/wxll.hx/reel/Dg73tQkAd5m/
https://www.instagram.com/creatingwithdani/reel/DhEMG7CsoOX/
https://www.instagram.com/yoismaell/reel/DhD4WR8QwEe/
https://www.instagram.com/lucianosilva.dev/reel/DhEXQtDPkFn/
https://www.instagram.com/dr.james.utley/reel/DhDU4WTJ2DJ/
https://www.instagram.com/hamza.japan/reel/DhEITKeo_cz/
https://www.instagram.com/sitehunt_ai/reel/DhDzVH4k9vd/
https://www.instagram.com/visiebr/reel/DhGRkbqFUNB/
https://www.instagram.com/art.frames.ai/reel/DhDdwXzzyiJ/
https://www.instagram.com/dspshow/reel/DhDkiIWgZjj/
https://www.instagram.com/joao.escala1p1/reel/DhF2ktcRlce/
https://www.instagram.com/v3rnolo/reel/DhFGF7fh8XK/
https://www.instagram.com/githubsignals/reel/DhHosKMu6iO/
https://www.instagram.com/dr.james.utley/reel/DhG8MlpJKEj/
https://www.instagram.com/aadit.yaai/reel/DhFrKvaCv0E/
https://www.instagram.com/pedromppinto/reel/DhIOnMPBAIm/
https://www.instagram.com/brmetaverso/reel/DhFwnQETaVa/
https://www.instagram.com/artyomita/reel/DhGZrbDxwhu/
https://www.instagram.com/pulseaisolutions/reel/DhG4wbNoEiW/
https://www.instagram.com/ufd_tech/reel/DhFs_5mz154/
https://www.instagram.com/jackk_flick/reel/DhGH23ouh_f/
https://www.instagram.com/chiefgyk3d/reel/DhG40QlJ5ir/
https://www.instagram.com/sekplus/reel/Df5SjNrpDCT/
https://www.instagram.com/victorcalazans.tech/reel/DhFxFbcAh6M/
https://www.instagram.com/chiefgyk3d/reel/DhJc4AgBmW-/
https://www.instagram.com/reel/DedRqLkNQl8/?knvt=cnhuNHFpaGVkbG82
https://www.youtube.com/watch?v=MF3P7i-QHWs
https://www.youtube.com/watch?v=vsh0b4R8g8Q
https://www.youtube.com/watch?v=EA2FNqWaDHM
https://www.youtube.com/watch?v=42RGDIcHfAs
https://www.youtube.com/watch?v=etBc-b04Jyg
https://www.youtube.com/watch?v=NjYIQEp_hS8
https://www.youtube.com/watch?v=uxXWZcJx8vU
https://www.youtube.com/watch?v=ruE12tnSDI8
https://www.youtube.com/watch?v=jLUddrUzlf0
https://www.youtube.com/watch?v=NmNaphX84vk
https://www.youtube.com/watch?v=Yph0Qjvo2ZA
https://www.freecodecamp.org/news/how-to-build-an-ai-agent-with-encryption-and-cryptographic-authorization?via=dailydev
https://daily.dev/posts/aksyaudk4?userid=WCcMvXCpZRneSwXwW3u6q&cid=share_post
https://realpython.com/quizzes/build-llm-rag-chatbot-with-langchain/?via=dailydev
https://daily.dev/posts/rag-explained-how-ai-can-answer-questions-from-your-own-documents-r9ita3n6h?userid=WCcMvXCpZRneSwXwW3u6q&cid=share_post

```

## 2. Registro de Mudancas Aprovadas pelo Usuario

Execucao AFK (goal autonomo ate 13:00 machine-local). Todas as expansoes foram aprovadas pelo usuario em 2026-12-20 (rodada unica). Nenhum requisito do prompt original foi alterado, diluido ou removido; os deltas abaixo sao aditivos.

| ID | Trecho / Ideia Original | Expansao / Refinamento Proposto | Opcao (ou PENDING-APPROVAL) | Justificativa |
|---|---|---|---|---|
| D1 | "analise de tudo contra o devin-bundle" | Analise ancora em evidencia medida local (frame-redundancy, ASR bench, cost-quota verification) alem de leitura dos cards | APPROVED 2026-12-20 | Medicao local reproduzivel vale mais que inferencia de card (filosofia evidence-first do proprio seed) |
| D2 | "pesquisa profunda de tudo que aparece visualmente ou e citado" | Citacoes externas verificadas com fonte primaria quando numerica/legal (Kitesurf, PL 2338, GPT-6.2 metering, repos) | APPROVED 2026-12-20 | Rule 12: deducao proibida; claims fortes exigem fonte primaria |
| D3 | gerar "insights, ideias de melhoria e refinamento" | Refinamentos que ja viraram ciclos validados no proprio dia (C52A dub-aware audit, C52B chain, C52D fan-out persistence) sao marcados done em vez de propostos | APPROVED 2026-12-20 | Honestidade de estado: propor o que ja esta implementado seria fraudulento; o dossier distingue backlog de entregue |
| D4 | formato de entrega livre | Dois artefatos MACRO do montador-de-ideias (dossier + compiled prompt) com status DRAFT-AUTO | APPROVED 2026-12-20 | O seed invoca o proprio skill montador-de-ideias como envelope de execucao |

## 3. Super-Prompt Compilado (Pronto para Execucao)

```markdown
# Nivel de Esforco Obrigatorio: MAX
# Perfil Operacional: Staff Product Architect + Principal Tech Lead + Security & Performance Engineer
# Referencia de Dossie: .devin/specs/visual-cited-20261220-bundle-refinement-idea-dossier.md

## 1. Missao, Filosofia Inegociavel e Dor a Sanar

Executar o refinamento evidence-first do devin-bundle a partir do batch media-osint-20261220-visualcited (75 fontes media + 4 artigos, 79/79 cards verificados mecanicamente, 8 dossies externos). Filosofia: nada entra por hype, stars ou demo; toda proposta nasce de dor medida, declara evidencia versus inferencia, termina em teste reproduzivel. North Star: >= 90% das afirmacoes aceitas verdes em held-out independente. Counter-metric: custo por tarefa verificada e retrabalho <= 5%. Non-goals: stealth browser, cloud perception, harness2-style recursion sem controle, reuso de codigo shoulder/AiSOC, predictor de quota, jurisdicao hard-coded, tratamento de PL 2338/2023 como lei vigente.

## 2. Superioridade de Mercado e Evidencia OSINT

Armadilhas de mercado a evitar (provadas no batch): marketing com numeros incoerentes entre frames (stealth browser 40,151 vs 41,602 stars); hype velocity sem capacidade (freefall 35k stars/57 commits); benchmark leakage e sandbox off (harness2); economia de tokens sem baseline (DedRqLkNQl8 90%); licencas que bloqueiam reuso (shoulder sem LICENSE, AiSOC AGPL, open-iov-rs alpha unaudited). Vantagens estruturais a impor: medicao de custo no harness boundary com known/estimated/unknown; confirmacao fora do prompt space (padrao DeskDive); cheapest-first evidence ladder; persistencia incremental em fan-out; held-out obrigatorio em todo claim de melhoria.

## 3. Arquitetura de Primeiros Principios, Modulos Profundos e NFR Budgets

Implementar o backlog RICE do dossier na ordem: F1 captions-first (28.8), F2 adaptive visual sampling (14.4), F4 cost-ledger (10.7), F3 OCR lane (9.6), F8 confirm-substrate (6.0), F9 mcp tool-count criteria (5.6), F10 compliance-readiness (1.8). F5/F6/F7 ja entregues em 2026-12-20 (C52D/C52B/C52A) com held-out 1113/1113 verde. NFR: zero GPU-seconds em fonte com track -orig; padding < 1% p50; duplicatas < 2% p50; wall-clock 75-fonte < 30 min p50; zero cards perdidos; zero campos de custo ocultos.

## 4. Hardening Atomico Obrigatorio

Quotes verbatim copiados mecanicamente por codigo (padrao vidsum), nunca model-retype. OCR ingestion sanitizada em envelope untrusted. Cost metering no harness edge com tres estados explicitos. Confirm gate com synthetic-event detection e HUD pixel exclusion. Parse-don't-validate em captions com valid language codes.

## 5. Hardening Modular Obrigatorio

Chain orchestrator fail-closed com provenance per-stage (entregue). Fan-out DAG com write-capable profiles, persistencia incremental, verificacao per-ID, max 3 concurrent (entregue como contrato). ASR backend seam com capability probe e fallback ladder. SSRF guard para expansao de plataformas. Policy pack de compliance isolado do core.

## 6. Superficies de Contato

CLI chain: uma invocacao, caminho certo unico. Cards: 6 secoes, uncited card = defeito. Cost report: tres estados por linha, custo por tarefa verificada. Confirm UX: um clique fisico, ausencia = bloqueio, Escape takeover instantaneo. Artefatos de spec: status nunca mente, PENDING-APPROVAL visivel.

## 7. Criterios de Aceite e Verification Functions

VF1: `python extensions/media-tools/media_osint.py chain --out <batch> --media-cache <cache>` verde end-to-end em batch novo sem intervencao (ja demonstrado no batch 20261220).
VF2: `python -m pytest tests/held-out -q -n auto --dist loadfile` 100% verde antes de qualquer push.
VF3: frame-redundancy-report mostra padding < 3% e duplicatas < 3% no primeiro batch pos-F2.
VF4: nenhum card em cards/ sem CITATIONS; `rg -L "CITATIONS" cards/` vazio.
VF5: zero status needs-review misroutado para re-ASR em batch com dubs (regressao C52A).
VF6: todo claim de economia de custo carrega baseline paired ou rotulo unverified.
```
