---
schema_version: 1
artifact: .devin/specs/visual-cited-20261220-bundle-refinement-idea-dossier.md
skill: montador-de-ideias
slug: visual-cited-20261220-bundle-refinement
original_prompt_sha256: 4a4776e2cbe7f1f1e2018d9bb3f6948274cc7397174e1a7141edbfd63faa93c9
seed_file: .devin/specs/visual-cited-20261220-bundle-refinement-seed.txt
status: DRAFT-AUTO
date: 2026-12-20
---

<!-- AFK run: deltas in the compiled prompt are PENDING-APPROVAL until the
     next interactive round. Evidence base: 75-source batch
     .devin/research/media-osint-20261220-visualcited (64 Instagram reels,
     11 YouTube videos, 4 web articles), source cards, 8 external
     verification dossiers, pipeline self-measurements. -->

# Dossie Mestre da Ideia: Refinamento Evidence-First do Devin Bundle (batch 2026-12-20)
validated_by: none (prose-only)

## 1. Filosofia, Problema Raiz e Dor (Alinhado com o Usuario)

- **Filosofia Central e Visao de Mundo**: evidencia primeiro, herdada do dossier aprovado 2026-12-14 e reconfirmada pelo seed. Nada entra no bundle por hype, stars ou demo visual. Toda proposta nasce de dor real medida, declara evidencia versus inferencia, e termina em teste reproduzivel. Este batch adiciona uma segunda filosofia observada na pratica: o proprio pipeline de pesquisa e objeto de medicao. 13.35% dos tiles gerados eram padding vazio e 13.03% dos pares eram quase-duplicatas (`frame-redundancy-report.json`), ou seja, a instrumentacao da propria ferramenta de evidencia e parte da evidencia.
- **Problema Raiz (Causa Estrutural vs. Sintoma)**: tres causas estruturais novas emergem deste batch, alem das ja mapeadas em 2026-12-14. (1) Opacidade de custo: provedores mudam medicao sem unidades comparaveis (correcao de metering GPT-6.2 corroborada por BleepingComputer/heise/InfoWorld; aritmetica de limites semanais Claude 150->125), e o bundle nao tem telemetria real-time de custo, pois `skills/agent-cost-guard` enforcement e so no dispatch. (2) Amostragem visual fixa: `fps=1/3,tile=4x4` desperdica contexto em talking heads e subamostra screen-capture denso, tornando screenshots ilegiveis exatamente onde a evidencia e numerica. (3) Transporte lossy entre agentes: completion notifications truncam em ~21.5k chars e morte por rate-limit apaga trabalho nao persistido; dois cards foram perdidos irrecuperavelmente neste batch.
- **Dor Aguda a Sanar (Quem sofre, frequencia, custo atual)**: o mantenedor decide quais sinais externos adotar sob custo opaco, contexto finito e evidencia fragmentada. Dor vocalizada nas fontes: "your understanding and intent is really the bottleneck now" (Df-rrGbOiaa), "it dies on the very last step after reading 10.1 million tokens" (DhB3nGBCPIt), "voces ja sabem que isso aqui nao e barato" (DedRqLkNQl8), "it can spend hours building the wrong thing" (DhA4F5es_9k). Custo medido neste batch: 228 sheets, 29.1 MB de imagem para 158 minutos de video; job ASR mais lento 451.7 s; faster-whisper CUDA 3.4x mais rapido que whisper.cpp CPU em microbenchmark local reproduzivel.
- **North Star Metric**: taxa de afirmacoes de refinamento que permanecem verdes em validacao held-out reproduzivel, meta >= 90%, herdada e ja instrumentada (C52A/C52B/C52D deste ciclo passaram 1113/1113 held-out).
- **Counter-Metric**: custo total por tarefa verificada (tokens + wall-clock + retrabalho). Falha se overhead de evidencia subir sem reduzir falso positivo, ou retrabalho > 5% nos lotes medidos. Nova sub-metrica deste batch: razao de tiles uteis por minuto de video processado.
- **Non-Goals (O que a ferramenta se recusa a ser)**:
  - Nao adotar stealth/fingerprint rotation de browser em nenhum lane (o proprio caption do reel admite falha contra bot-checks fortes; posture refuse-undetectable ja correta em `skills/scrape-tools`).
  - Nao repetir como fato a alegacao de que Cloudflare portou repo oculto no Kitesurf, contradita pela fonte primaria (blog.cloudflare.com/kitesurf descreve decisao interna).
  - Nao adotar freefall/opensky/altitude como dependencia; a categoria tem dias de vida e seguranca nao provada, servindo apenas como material de teardown.
  - Nao adotar harness2-style recursive optimization sem isolamento de benchmark e controle de custo (o proprio README admite network irrestrita e sandbox desabilitado).
  - Nao reusar codigo shoulder (LICENSE/COPYING ausentes no root, verificado) nem AiSOC (AGPL) alem de inspiracao arquitetural.
  - Nao tratar PL 2338/2023 como lei vigente; e watchlist de compliance, com voto marcado para 2026-12-21 ainda nao ocorrido na captura.
  - Nao construir predictor universal de quota de provedor; medicao honesta sim, adivinhacao nao.
  - Nao depender de cloud perception backends (postura local/credential-free).
  - Nao hard-codificar licoes juridicas no runtime; jurisdiction pack separado.

## 2. Dossie Investigativo & OSINT de Mercado ("Olhar de Jornalista")

### 2.1 Fontes Primarias, Fragmentos e Furos Investigados

Cobertura dos cinco estratos: mainstream (repos oficiais, blogs de vendor), academico (ausente declarado: o batch e dominado por reels/video, sem papers citados diretamente exceto referencias indiretas em DhBKTJ2Mef0), long-tail (theagentecosystem.com review, VideoRAG reproducibility gap), multilingua (PT-BR, es, de, ar, bn, incluindo evidencia de auto-dub), sintese diagonal (evidencia vs inferencia separadas em todos os cards).

| Fonte / Canal OSINT | Tipo | Evidencia Verificada | O que Revela |
|---|---|---|---|
| EA2FNqWaDHM + imprensa | Video es + BleepingComputer/heise/InfoWorld | `external/cost-and-quota-evidence.md` | Erro de metering GPT-6.2 corroborado: usuarios atingem limite 40%/25% mais rapido; custo e opaco e mutavel sem aviso comparavel. |
| DedRqLkNQl8 | Reel PT-BR, handheld screen footage | `cards/DedRqLkNQl8.md` | Demanda por economia de tokens (overlay "ate 90% de economia") sem baseline/bill/controlled comparison: numeros de marketing, nao medicao. |
| DeskDive repo | README Rust desktop agent | `external/github-project-evidence.md` | Confirmacao enforced no substrate local (MCP callers nao podem aprovar), physical takeover, fail-closed. Melhor referencia de seguranca do batch. |
| freefall/opensky/altitude repos + review | Repos + theagentecosystem.com | `external/skydive-alternatives-evidence.md` + `external/github-project-evidence.md` (ratio numbers) | Convergencia de padrao: approval por risco, local-model option, model-agnostic planner. freefall 35k stars/57 commits/1.8k PRs indica hype velocity, nao capacidade. |
| harness2 (google-research) | README + paper claims | `external/github-project-evidence.md` | Recursive harness optimization conceitualmente alinhado; network irrestrita + sandbox off + benchmark leakage risk tornam adocao prematura. |
| AiSOC | Repo AGPL, 9.2k stars | `external/github-project-evidence.md` | Replayable decision ledger por step de agente, alinhado a evidence-first; AGPL limita reuso a inspiracao. |
| GhostFrame/video-watch/mcp-video-analyzer/vidsum | Repos MIT adjacent-pattern | `external/adjacent-video-osint-evidence.md` | Scene-cut sampling, dHash dedupe, frame budget, timestamp burn-in, OCR deterministico, cheapest-first ladder: prior art direto para o gap medido do pipeline. |
| DhFxFbcAh6M + Camara/Senado | Reel + votacao oficial | `external/brazil-ai-law-evidence.md` | PL 2338/2023 com urgencia aprovada 2026-12-16, voto esperado 2026-12-21: disclosure de IA, incident logs, human review. Compliance-readiness, nao lei ainda. |
| DhES5o-vmzG | Reel token-saving tools | `cards/DhES5o-vmzG.md` | Graphify/RTK/Ponytail com inconsistencias de star-count nos frames: fabrication red flag em marketing de ferramentas. |
| DhB3nGBCPIt | Reel context compression | `cards/DhB3nGBCPIt.md` + pain-vocab | Agente morre no ultimo step apos 10.1M tokens; a estrategia vencedora do video e note-then-clear: notas de ~100 tokens (1/20 de um resultado), janela maxima 13.8k (vs 42k do keep-last-20, que falha no step 33), 883k tokens totais (11x menos), 100/100 steps completos: demanda por context-folding medido. |
| Pipeline self-measurement | Artefatos locais reproduziveis | `external/pipeline-self-measurement-evidence.md` | 13.35% tiles padding, 13.03% duplicatas, ASR CUDA 3.4x, captions-first teria evitado os jobs mais lentos, empty-transcript+high-confidence e assinatura de falha detectavel. |
| vidsum quote discipline | Repo MIT | `external/adjacent-video-osint-evidence.md` | Quotes copiados mecanicamente por codigo em vez de model-retyped: licao direta para verbatim discipline dos cards. |
| DhFrKvaCv0E + Cloudflare blog | Reel stealth browser + fonte primaria | `cards/DhFrKvaCv0E.md` | Kitesurf existe (stateless, V8 isolates, 3-7x menos CPU/mem) mas nao negocia TLS fingerprint de bot-challenge; claim de porte contradito pela fonte. |
| open-iov-rs | Reel + repos + matrix | `cards/DhFs_5mz154.md` | vGPU consumer-card splitting real mas alpha, unaudited isolation, hardware matrix contested: watchlist de custo single-tenant apenas. |
| DhD4WR8QwEe / DhBQHvBR1G_ | Reels small models | cards + pain-vocab | Small model especialista 100-1000x mais barato na sua unica tarefa (alegado); Swift card alega 54% menos thinking tokens: demanda por typed decision workers. |
| 4 web articles | freecodecamp/daily.dev/realpython | `external/article-evidence-notes.md` | RAG + crypto authorization patterns; adjacent-pattern recon para agentic-rag lane. |
| DhEWUn2BH34 / DhEW__6ycK- | Reels voice assistants | `cards/` batch | Open Ultron/OpenJarvis e Nus: ambient voice surfaces com retro-marketing; demanda por contact surfaces de voz locais. |
| DhIOnMPBAIm | Reel PT-BR design | `cards/DhIOnMPBAIm.md` | "20 sinais de design feito por IA": demanda vocabulario anti-slop, match direto com skills/de-slop. |

### 2.2 Teardown Competitivo e Matriz de Superioridade Absoluta

| Concorrente / Alternativa | Arquitetura Real Observada | Falha Estrutural / Gargalo Provado | Dor Gerada | Nossa Vantagem Estrutural + Metrica |
|---|---|---|---|---|
| OpenAI/Anthropic quota metering | Unidades nao comparaveis, baselines moveis, cache treatment opaco | Usuario nao consegue medir custo por tarefa; 40%/25% mais rapido ao limite sem aviso previo comparavel | "isso aqui nao e barato"; desconfianca generalizada | Bundle mede no harness boundary: known/estimated/unknown separados, cost per verified task. Metrica: zero claims de saving sem baseline paired; 100% dos batch reports com custo conhecido/incognita explicito. |
| GhostFrame/video-watch/mcp-video-analyzer | Scene-cut + dHash + budget + OCR + timestamps | Nenhum integra captions-first ladder completa nem audit de lingua dub-aware; cobertura de plataforma varia | Evidencia visual ou cara ou incompleta | Pipeline do bundle ja tem captions digest + dub-aware audit + chain orchestrator (C52A/C52B hoje). Adicionar adaptive sampling + OCR lane medidos. Metrica: tiles uteis/minuto de video > 2x baseline fixo; zero re-ASR destrutivo em batch dub. |
| freefall (35k stars) | Voice+screen agent, any-model, 4 input modes | 57 commits/1.8k PRs/372 issues com ratio anomalo; reviewer: "I'd give it a month"; seguranca nao provada | Hype induz adocao prematura de desktop control | computer-use do bundle ja tem audit trail + pinned-target isolation. Metrica: superficie de execucao remota zero em canary; task-level held-out antes de qualquer feature parity claim. |
| DeskDive | Rust daemon, 5-role router, substrate-enforced confirm | Numeros de performance project-reported; sem evidencia de held-out independente | Aprovacao por prompt e contornavel | Adotar o padrao (confirmacao fora do prompt space), nao o codigo. Metrica: 100% das acoes destrutivas com gate fisico/local em teste canary. |
| harness2 | Propose-Probe-Compose recursivo, 8 componentes editaveis | Benchmark leakage possivel, network irrestrita, custo multi-run, sandbox off | Ilusao de auto-melhoria sem controle | Continuous-improvement do bundle ja exige held-out + ledger + baseline. Metrica: toda afirmacao MELHOROU com held-out verde e metrica real nomeada (como C52A/B/D hoje). |
| shoulder | Shared terminal/browser observation via CDP | Sem LICENSE root; "implementation is vibe-coded" (proprio README) | Observacao compartilhada util mas unreusable | Implementacao independente da lane least-privilege observation. Metrica: zero acesso a perfil primario do browser em teste. |
| Stealth-browser marketing | Fingerprint rotation, navigator.webdriver=false | Caption admite falha em bot-checks fortes; metricas incoerentes entre frames (40,151 vs 41,602 stars) | Promessa de undetectable quebra em producao | scrape-tools ja recusa undetectable; posture validada. Metrica: zero stealth claims em qualquer skill doc. |
| Archetype token-economy (DedRqLkNQl8) | "Sistema arquitetonico" nao especificado | Sem baseline, bill ou controlled comparison; token counts visiveis nao provam trabalho util | Falsa sensacao de economia medida | agent-cost-guard honesto: enforcement no dispatch + unknown declarado. Metrica: 100% dos claims de economia com metodologia publicada ou rotulados unverified. |

## 3. Justificativa por Primeiros Principios (Verdade Fundamental de Cada Area)

| Decisao / Pilar | Axioma Fundamental | Derivacao | Por que Vence Convencional |
|---|---|---|---|
| Captions-first cheapest evidence ladder | Custo marginal de leitura de metadata/captions e ~zero vs ASR GPU-bound; a informacao ja existe na plataforma | YouTube serve tracks `-orig`; 6 videos do batch tem track original nao-ingles; jobs mais lentos (451.7/390.4/213.1 s) eram desnecessarios com captions-first | ASR-first queima GPU por evidencia ja disponivel gratis. Metrica: segundos de GPU por fonte YouTube com track original -> ~0. |
| Adaptive visual sampling | Entropia visual nao e uniforme no tempo; amostragem fixa aloca bits onde nao ha informacao | 13.35% padding + 13.03% duplicatas medidos; reels estaticos ate 100% pares duplicados; screen-capture denso ilegivel em 360px | Fixed-fps e simplicity bias. Metrica: razao tiles unicos uteis/minuto; taxa de cards citando "ilegivel" (hoje > 3, alvo 0 via second-pass full-res). |
| OCR deterministico como evidence lane | Digitos pequenos sao destruidos por downscale; OCR e deterministico e barato vs model-squinting | diegocamara89 skill documenta que downscale corrompe digitos; mcp-video-analyzer funde OCR em timeline | Squinting e probabilistico e caro. Metrica: numeros citados com fonte OCR vs estimativa visual. |
| Medicao de custo no harness boundary | Nao se controla o que nao se mede; provider billing e externo e mutavel | Tokens/bytes no boundary sao observaveis localmente mesmo com billing opaco; known/estimated/unknown separado preserva honestidade | Provider dashboards chegam tarde e sem task attribution. Metrica: custo conhecido/estimado/desconhecido por tarefa em 100% dos batch reports. |
| Confirmacao no substrate local, nao no prompt | Prompt text e input adversarial-modificavel; controle real vive fora do espaco de instrucao | DeskDive: MCP callers nao podem aprovar; physical input pausa; HUD excluido de screenshots | Warning-only falha sob pressao de completar tarefa. Metrica: canary block rate 100% sem aprovacao explicita. |
| Incremental persistence em fan-out | Transporte lossy (truncamento ~21.5k) + morte de processo = perda total do nao persistido | Implementado hoje (C52D): writes incrementais, cards recuperados com 3 implementers, evidencia duravel em disco antes de completion | Payload-return perde tudo no pior caso. Metrica: cards em disco antes de completion notification (observado hoje). |
| Small typed decision workers | Geracao autoregressive cobra custo/latencia por token; decisao estreita nao precisa de prosa | 100-1000x mais barato alegado (unverified) mas direcao suportada por economia de compute; calibration + abstencao auditaveis | Modelo grande generalista para classificacao e desperdicio. Metrica: tokens/decisao, calibration error em held-out. |
| Dub-aware verbatim discipline | Plataforma localiza audio independente de titulo/descricao; transcript de dub nao e voz original | 4 dub-suspect confirmados no batch (pt->en, en->de, en->ar, pt->es); re-ASR forcado destruiria transcript valido, corrigido em C52A hoje | Heuristica metadata-only produz garbage transcripts. Metrica: zero canonical overwritten em batch dub (verde hoje). |
| Chain orchestration fail-closed | N decisoes sequenciais sao N pontos de omissao (Hick); poka-yoke estrutural vence documentacao | Sequencia canonica omitida na pratica neste batch; chain de uma invocacao validado end-to-end verde no batch real (C52B hoje) | Skill docs sozinhos nao impedem omissao. Metrica: batches completos mecanicamente sem catch-up manual (1/1 hoje). |
| Compliance-readiness arquitetural | Regulacao de IA converge para disclosure + provenance + human review | PL 2338/2023 duties mapeados: disclosure em artefatos, incident/decision logs com provenance, contestation hooks | Retrofit pos-lei custa ordem de magnitude mais. Metrica: superficies com disclosure representavel, logs com provenance (cu_audit ja existe). |

## 4. Arquitetura Master (Product Manager + Tech Lead + Staff Architect)

### 4.1 JTBD & Backlog Priorizado (RICE + Kano)

Reach em fluxos/mes dentro do bundle. Impact 0.25-3. Confidence = probabilidade de evidencia. Effort em agente-semana. Scores sao decisao de planejamento, nao fatos empiricos.

| ID | Job Story | Kano | Reach | Impact | Confidence | Effort | RICE | Criterio de Sucesso |
|---|---|---|---|---|---|---|---|---|
| F1 | `When running a media batch, I want captions-first evidence, so I can skip GPU ASR for YouTube sources with original tracks` | Performance | 8 | 2 | 0.9 | 0.5 | 28.8 | GPU-seconds/fonte com -orig track ~0; verde em held-out |
| F2 | `When extracting frames, I want scene-aware adaptive sampling + dedupe + timestamps, so I can stop paying for padding tiles` | Performance | 8 | 2 | 0.9 | 1.0 | 14.4 | tiles padding < 3%; duplicatas < 3%; timestamps machine-readable por tile |
| F3 | `When reading dense screenshots, I want OCR deterministic lane + full-res second pass, so I can cite numeros sem squinting` | Performance | 6 | 2 | 0.8 | 1.0 | 9.6 | zero cards "ilegivel" em batch de regressao; numeros com fonte OCR |
| F4 | `When running any batch, I want cost per verified task com known/estimated/unknown, so I can decide adocao com honestidade` | Basic | 10 | 2 | 0.8 | 1.5 | 10.7 | 100% batch reports com tres estados de custo explicitos |
| F5 | `When an agent fans out file deliverables, I want incremental persistence enforced, so I can survive truncation e rate-limit death` | Basic | 6 | 3 | 1.0 | 0.0 | done | IMPLEMENTADO C52D hoje: evidencia cards em disco antes de completion |
| F6 | `When mechanical sequence runs, I want one chain command, so I can never omit pos-ASR stages` | Basic | 8 | 2 | 1.0 | 0.0 | done | IMPLEMENTADO C52B hoje: batch real verde em uma invocacao |
| F7 | `When audio e auto-dub, I want dub-suspect provenance, so I can nunca destruir transcript valido nem quotar dub como voz original` | Basic | 4 | 3 | 1.0 | 0.0 | done | IMPLEMENTADO C52A hoje: 4 dub-suspect corretos |
| F8 | `When desktop automation acts, I want confirmacao no substrate local + physical takeover, so I can ficar seguro mesmo com prompt comprometido` | Basic | 5 | 3 | 0.8 | 2.0 | 6.0 | canary block rate 100%; MCP-nao-aprova testado |
| F9 | `When auditando MCP servers, I want tool-count tax evidence no mcp-governance, so I can alertar menus de 100+ tools` | Performance | 4 | 1 | 0.7 | 0.5 | 5.6 | criterio documentado com o caso 117-tool como referencia |
| F10 | `When gerando artefatos user-facing, I want AI-disclosure representavel + provenance logs, so I can estar pronto para regulacao classe PL 2338` | Basic | 3 | 2 | 0.6 | 2.0 | 1.8 | policy pack separado; disclosure em artefato de teste |

### 4.2 Deep Modules, Fronteiras e Contratos

| Modulo | Interface Publica Minima | Complexidade Encapsulada | Invariantes |
|---|---|---|---|
| media_osint chain (done) | `chain --out --media-cache [--links --lang-map --model --workers]` | 10 stages, idempotencia, dub logic, coverage adjudication | nunca para cedo; falhas row-level sao evidencia; chain-report.json sempre |
| captions-ladder (F1) | `download`/`captions` consomem preferencia `-orig`; ASR skip quando track original existe | track selection, language matching, fallback rules | ASR nao roda quando evidencia gratis existe; decisao logada |
| visual-sampler (F2/F3) | `frames` com scene-detect + budget + manifest de timestamps | ffmpeg scene scores, dHash dedupe, allocation | tile count <= budget; timestamps machine-readable; padding nao emitido |
| ocr-lane (F3) | `frames --ocr` ou stage separado; second-pass full-res por timestamp | OCR engine, merge com timeline | numeros citados tem fonte; sem downscale corruption |
| cost-ledger (F4) | boundary metering + batch report fields | provider adapters, estimation honesty | unknown nunca reportado como zero nem como known |
| confirm-substrate (F8) | local confirm applet + physical input hooks fora do prompt space | OS input monitoring, HUD isolation | MCP/synthetic events nunca aprovam; ausencia = fail-closed |

### 4.3 ADRs com Alternativa Rejeitada e Kill Criterion

- **ADR-01: Captions-first sobre ASR-first para YouTube**
  - Contexto: ASR GPU-bound e o gargalo medido do batch (451.7 s pior job); captions `-orig` existem e sao gratis.
  - Decisao: preferir track original; ASR visa captionless (todos os 64 reels) ou fallback de falha.
  - Alternativa rejeitada: ASR-always com CUDA adapter. O speedup 3.4x medido e util, mas continua infinitamente mais caro que gratis.
  - Kill criterion: se captions originais provarem erro de conteudo > 5% vs ASR em amostra auditada de 20 videos, reverter.
- **ADR-02: Adaptive sampling com dedupe sobre fixed-fps**
  - Contexto: 13.35% padding + 13.03% duplicatas medidos; ilegibilidade de texto denso documentada em multiplos cards.
  - Decisao: scene-cut + uniform fallback + budget + timestamp manifest, com prior art MIT disponivel (GhostFrame/video-watch).
  - Alternativa rejeitada: aumentar fps fixo, que multiplica custo de contexto linearmente sem resolver padding.
  - Kill criterion: se scene-detect perder > 10% de transicoes visualmente evidentes em regression batch, revisitar.
- **ADR-03: implementer write-capable fan-out sobre researcher payload-return** (decidido e implementado em C52D)
  - Contexto: truncamento de notification e rate-limit death destruiram trabalho real neste batch.
  - Kill criterion: se custo de quota de implementer inviabilizar fan-out de 3 concurrent em 2 runs consecutivos, avaliar fast lane.
- **ADR-04: Confirmacao fora do prompt space para desktop automation**
  - Contexto: DeskDive prova o padrao; review de freefall alerta seguranca; enforcement do bundle e parcialmente prompt-level.
  - Decisao: substrate-enforced confirm para acoes destrutivas/privilegiadas.
  - Alternativa rejeitada: warning-only UX, que falha sob pressao de completar tarefa.
  - Kill criterion: se friction medida de confirmacao exceder 5 s/acao em p95 em fluxos reais, redesenhar a superficie, nunca remover o gate.
- **ADR-05: Stealth-browser features rejeitadas permanente**
  - Contexto: marketing de stealth incoerente e o proprio caption admite falha; posture atual correta.
  - Kill criterion: nao se aplica, non-goal permanente. Revisitar apenas se use-case legitimo de teste interno com alvo proprio emergir.

### 4.4 NFR Budgets

| Eixo | Meta (p50) | Teto (p95) | Medicao |
|---|---|---|---|
| GPU-seconds por fonte YouTube com -orig | 0 | 0 | batch report comparison |
| Tiles padding por batch | < 1% | < 3% | frame-redundancy-report |
| Tiles duplicados por batch | < 2% | < 3% | frame-redundancy-report |
| Wall-clock pipeline 75-fonte | < 30 min | < 45 min | chain-report timestamps |
| Campos de custo ocultos por batch report | 0 | 0 | audit dos campos known/estimated/unknown |
| Cards perdidos por fan-out | 0 | 0 | coverage --require-cards |

## 5. Hardening e Otimizacao (Nivel Atomico e Modular)

### 5.1 Nivel Atomico

| Componente | Hardening | Otimizacao | Gate |
|---|---|---|---|
| transcript verbatim quotes | copia mecanica por codigo (padrao vidsum), nunca model-retype | zero re-serializacao | diff quote vs source segment |
| caption track parser | valid language codes, track kind typed | single-pass parse | test_media_osint_captions |
| OCR ingestion | texto sanitizado, untrusted envelope, sem execucao de conteudo | batch tiles, cache content-addressed | OCR output schema test |
| cost metering boundary | contagem no harness edge, tres estados explicitos | zero overhead quando desabilitado | unit test com fixture de envelope |
| confirm gate | synthetic-event detection, HUD pixel exclusion | input hook nativo baixa latencia | canary injection test |

### 5.2 Nivel Modular

| Fronteira | Hardening | Otimizacao | Gate |
|---|---|---|---|
| chain orchestrator | fail-closed envelope, per-stage provenance, atomic artifacts | skip idempotente em todos os stages | test_media_osint_chain 6/6 |
| fan-out DAG | write-capable profile, incremental persistence, per-ID verification | max 3 concurrent (rate-limit evidence) | cards/ count == inventory count |
| ASR backend seam | capability probe, fallback ladder CUDA->CPU | adapter pattern, model cache | microbench reproducivel |
| external verification lane | SSRF guard para expansao de plataformas, untrusted propagation | cache webfetch, single light check por card | trust tags em 100% dos cards |
| policy pack (compliance) | jurisdiction isolada, nao-core | lazy load | pack separado passa em audit |

## 6. Superficies de Contato (Facilitar, Resolver, Impressionar, Ser Intuitivo)

| Superficie | Ator | Facilitar | Resolver | Impressionar | Ser Intuitivo |
|---|---|---|---|---|---|
| `media_osint chain` CLI | agent | uma invocacao, zero sequencing | stage failures nomeadas com evidencia, coverage adjudica | batch completo verde em uma passada (provado hoje) | o caminho certo e o unico caminho; granular disponivel para tuning |
| cards/ artifacts | agent analista | formato 6-secoes fixo, citacoes mecanicas | dub-suspect/legibilidade explicitos, nunca inventar | quotes verbatim copiados por codigo | uncited card e defeito visivel no coverage |
| batch cost report | mantenedor | tres estados de custo por linha | decisao de adocao com baseline paired | desconhecido honestamente rotulado | custo por tarefa verificada, nunca por geracao |
| confirm gate UX | humano | um clique fisico, ausencia = bloqueio | acao executa so apos confirm local | takeover instantaneo (Escape fisico) | aprovacao sintetica impossivel por construcao |
| dossier/compiled prompt | mantenedor | pipeline idempotente com seed hash | PENDING-APPROVAL visivel em AFK | trace completo seed->evidencia->delta | status nunca mente (DRAFT-AUTO honesto) |
