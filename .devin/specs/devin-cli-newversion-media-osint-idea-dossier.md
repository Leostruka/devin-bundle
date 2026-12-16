---
schema_version: 1
artifact: .devin/specs/devin-cli-newversion-media-osint-idea-dossier.md
skill: montador-de-ideias
slug: devin-cli-newversion-media-osint
original_prompt_sha256: 0e8cef083491ffe9d72e69cd675bcbc250e64d30d771ffaae8961fb259e2774c
seed_file: .devin/specs/devin-cli-newversion-media-osint-seed.txt
status: DRAFT-AUTO
date: 2026-12-16
---

# Dossie Mestre da Ideia: Evolucao evidence-led do devin-bundle para a nova geracao de agentes e Devin CLI 3000.17.20
validated_by: none (prose-only research synthesis)

## 1. Filosofia, Problema Raiz e Dor (Alinhado com o Usuario)

- **Filosofia Central e Visao de Mundo**: o bundle evolui por alavanca verificada, nao por hype. Midia, repositorios, changelogs, benchmarks e podcasts sao pistas. So viram verdade operacional depois de fonte primaria, reproducao local, ou rotulagem explicita como self-reported/unverified. A filosofia aprovada na sessao foi: extracao mecanica separada de julgamento, full visual+ASR dentro de limites explicitos, alinhamento formal da CLI, e pin/evidencia antes de mudanca.
- **Problema Raiz (Causa Estrutural vs. Sintoma)**: o gargalo de agentes deixou de ser apenas capacidade de modelo. O gargalo estrutural e harness: contexto finito e caro, ferramentas que devolvem dados demais, trabalho paralelo sem isolamento, ausencia de gates executaveis, seguranca baseada em aviso educado, observacao visual ineficiente, e aprendizado institucional sem memoria verificavel.
- **Dor Aguda a Sanar (Quem sofre, frequencia, custo atual)**: o mantenedor do bundle e o agente Devin CLI perdem tokens, tempo e confianca quando outputs grandes entram no contexto, skills nao medem uplift, agentes paralelos pisam em estado compartilhado, testes nao viram regressao permanente, e releases de CLI sao interpretados por changelog incompleto. O custo aparece como loops longos, context-pressure, retrabalho, validacao ambigua e decisoes baseadas em marketing.
- **North Star Metric**: numero de refinamentos adotados com evidencia reproduzivel e melhoria medida em baseline-vs-guided ou antes/depois, por ciclo.
- **Counter-Metric (Guardrail de Qualidade)**: zero claims adotados apenas por estrelas, leaderboard, benchmark de vendor, ou video; zero regressao em `tests/held-out`; zero hook critical-path regression sem justificacao medida.
- **Non-Goals (O que a ferramenta se recusa a ser)**:
  - Nao vira distro copiada de Firstmate, Decepticon, context-mode, AXI ou qualquer outro projeto.
  - Nao adota workflows ofensivos de seguranca; extrai apenas licoes defensivas de harness, escopo, rastreio e isolamento.
  - Nao troca a politica de modelos SWE-2/free-primary por benchmark de vendor.
  - Nao implementa marketplace/intake de modelos locais sem supply-chain scanning, hash pinning e sandbox.
  - Nao transforma podcasts ou reels em verdade cientifica, medica, criptografica ou geopolitica sem literatura primaria.
  - Nao faz push nem altera releases neste ciclo; o dossie orienta trabalho local verificado.

## 2. Dossie Investigativo & OSINT de Mercado ("Olhar de Jornalista")

Metodo executado: 32 URLs congeladas no seed -> `media_osint.py prepare/download/inventory/captions/frames/asr/language-audit/coverage` -> 178 contact sheets -> captions/ASR com falhas explicitas -> source cards por evidencia -> verificacao externa -> sintese contra o bundle. `0niAU07t8cc` usou reuso de card aprovado; `DgZgaiIg2iI` ficou como falha explicita image-only/no-video; 30 videos foram adquiridos. Detalhes em `.devin/research/media-osint-20261215-devincli/bundle-implications.md` e `researcher-verification-051afdbc.md`.

### Cobertura por estratos

1. **Mainstream/oficial**: GitHub repos e docs de Firstmate, AXI, context-mode, Modern Web Guidance, Decepticon, Qwen open-computer-use, EasyEDA; changelog/binarios/docs embutidos do Devin CLI.
2. **Academico/papers**: MiMiMo/arXiv, Qwen-SVG/arXiv, weight-editing model card, PACT/args-provenance como sinal adjacente, e o preprint medRxiv do Walk Again/Xuanwu. Nenhum paper virou validacao sem reproducao.
3. **Surface-web long-tail**: YouTube, Instagram reels, Reddit citado no video Decepticon, GitHub issues/PRs/changelogs, blogs e release notes.
4. **Multilingue/nao-ingles**: fontes PT-BR (Akita, Nicolelis, reels), EasyEDA bilingue, captions arabe/inglesas auditadas, discussao de China/DeepSeek no podcast. Nem toda fonte foi semanticamente relevante; a cobertura existe no corpus.
5. **Sintese diagonal**: evidencia observada foi separada de inferencia. Benchmarks nao replicados ficam self-reported; podcasts ficam opiniao/self-report; repos verificados apenas provam existencia/licenca/arquitetura declarada, nao performance.

### 2.1 Fontes Primarias, Fragmentos e Furos Investigados

| Fonte / Canal OSINT | Tipo | Evidencia Verificada | O que Revela sobre o Mercado |
|---|---|---|---|
| `kunchenguid/firstmate` | Repo primario + video `-uInP6T3Bt4` | Repo MIT real, ~9.7k stars na inspecao, tagline "Talk to one agent. Ship with a crew.", 1.3k commits; transcript lines 15-20, 30-36, 67-77 | Agent distro empacota instrucoes, skills, policies, estado e helpers como produto; mercado converge para um liaison + workers isolados |
| `kunchenguid/axi` | Repo primario + video | Repo MIT real, design principles for agent ergonomics; transcript lines 221-233, 236-249 | CLIs orientados a agente competem em tokens, success rate e recuperacao de erro, nao so completude de API |
| `mksglu/context-mode` | Repo primario + reel `Dg0NVoZI3Hj` | Repo real, Elastic License 2.0, descreve local plugin, SQLite FTS5, 99% fewer bytes como claim vendor | Externalizacao de output antes do contexto virou padrao de mercado; economia real precisa medicao independente |
| `GoogleChrome/modern-web-guidance` | Repo primario + reel `Dg8bgaZKQHl` | Repo Apache-2.0 real; release/eval evidence reproduzida no digest externo; uplift 54->93 etc self-run vendor | Skills maduras serao avaliadas por uplift guiado-vs-nao-guiado, nao por existencia ou stars |
| `BitterSecurity/Decepticon` | Repo primario + video `qzQT1K8Z0yM` | Repo Apache-2.0 real, autonomous red-team agent; transcript lines 34-54, 91-107, 124-156 | Multiagentes especializados com fresh context, ferramentas interativas persistentes, skills lazy-loaded e traces publicos estao mainstream; benchmark saturado nao prova superioridade |
| `QwenLM/open-computer-use` | Repo primario + video `sQ_IhUV3O7E` | Repo Apache-2.0 real; numeros de leak corrigidos no digest, benchmark nao replicado | Computer-use evolui para accessibility trees, batching, diffs compactos, spill de arvores grandes e menos screenshots |
| `easyeda/using-easyeda-cli-to-design-pcb-with-ai` | Repo primario + video `yGmqbB6E7vc` | Repo real com fluxo completo e reproducao; video mostra prompts/gates/export | Ferramentas profissionais agent-ready expoem CLI/MCP uniforme, doctor, prompts, verificacao e artefatos exportaveis |
| `vyShQ2Mt4WI` | Video PT-BR, transcript captions-primary | Lines 1-15 e 522-535: testes antes de subir; lines 389-405: logica errada apesar de compilar; lines 631-650: seguranca/esquecimento | A dor central e velocidade sem harness: testes automatizados, seguranca, escalabilidade e incident feedback loops |
| `PJL9FWYUaD4` | Podcast PT-BR, transcript captions-primary | Lines 663-665: consciencia nao computavel como opiniao; lines 1358-1398: estudo de aprendizagem citado; lines 3389-3393: LLMs como concatenadores estatisticos | Contrapeso cognitivo: automacao sem compreensao degrada agencia humana; harness deve aumentar legibilidade e julgamento |
| `0niAU07t8cc` | YouTube + prior card reuse | Card reutilizado com citations para captions/frames do batch 20261214 | Ambicao humana, acceptance criteria, learnings e test-author-first sao gargalos antes da capacidade bruta do agente |
| `Dgw5QeGxrec` | Reel + verificacao externa | Malicious GGUF chain verificada; scanner e template injection documentados | Model artifacts viraram supply chain: metadata/template/pesos exigem scanning e provenance |
| `DgzN3YjCLvu` | Reel + verificacao externa | academic-research-skills CC BY-NC; citation-existence gate real como pattern | Pesquisa agentica precisa verificar existencia de citacao deterministicamente antes de sintese |
| `2moKxAZjwCE` | YouTube + verificacao externa | HyperFrames/Remotion/Higgsfield existem; claims de pricing nao verificados | Geracao de midia profissional usa contrato, critic loop, render deterministico e acceptance shots, nao prompt magico |
| Devin CLI `3000.17.20` | Binario instalado + docs embutidos + probes | `.devin/scratch/cli-3000.17.20-probe/`; binary hashes diferem apesar de tags convergirem; hooks/CLI surface estaveis | Compatibilidade exige probes empiricos; release notes e tags publicos nao bastam |

### 2.2 Matriz de Fraquezas e Oportunidades (Competitor/Padrao Adjacente)

| Incumbente / padrao | Failure mode verificado ou reportado | Insight de primeira ordem | Vantagem estrutural proposta para o bundle | Metrica de superioridade | Status |
|---|---|---|---|---|---|
| context-mode / outputs verbosos | Contexto principal absorve bytes que deveriam ser evidencia externa | Contexto e memoria cara e seletiva; disco e barato e enderecavel | store content-addressed + recall key + FTS + redacao antes de persistir | bytes injetados por bytes originais; recall success; p95 hook latency | parcialmente implementado e hardened nas batteries 2/5/6/9/10 |
| Firstmate / crews | Instrucoes soltas e workers paralelos podem divergir ou compartilhar estado | Coordenacao multiagente e problema de isolamento, nao de carisma de liaison | liaison unico + worktrees + DAG + gates executaveis + evidence handoff | task success sem conflito; tempo de merge; retrabalho | proposta, nao adotar por estrelas |
| modern-web-guidance / skills | Skill existe mas nao prova melhoria guiada | Skills sao tratamentos experimentais; precisam de baseline e held-out | harness de uplift com baseline-vs-guided e ledger append-only | uplift percentual, cost delta, regressions | gap principal do bundle |
| AXI / CLIs tradicionais | CLIs retornam texto humano grande, inconsistente e sem proximo passo | Agentes consomem tokens como custo marginal e erros como supervision signal | envelope v3 com byte budget, counts upfront, truncamento estruturado, recovery hints | p95 bytes/resposta, success rate, token cost, error recovery | proposta forte |
| Decepticon / agentes monoliticos | Contexto longo acumula contaminacao e objetivos mistos | Fresh context reduz interferencia; ferramentas persistentes preservam estado externo | subagents one-job, ferramentas interativas com handle, traces auditaveis | task success, context tokens, incident trace completeness | extrair defensivamente, sem workflow ofensivo |
| Qwen open-computer-use | Screenshot-only e caro, frágil e pouco estrutural | UI e arvore de estados; observar delta estrutural antes de pixels | accessibility snapshot/diff com fallback visual | tokens por acao, success por tarefa, false-negative visual | spike futuro |
| EasyEDA agent-ready CLI | Ferramentas profissionais exigem cola manual quando nao expoem contratos agent-ready | Usuarios compram fechamento de loop, nao comandos individuais | CLIs do bundle devem ter doctor, dry-run, overwrite guard, artefato verificavel | time-to-first-verified-artifact, passos manuais | direcao de contrato |
| Devin CLI releases | Changelog/tag publico pode divergir do binario real | Compatibilidade e propriedade empirica de artefato instalado | probe matrix versionada, testes de compatibilidade, pin manual | false positive/negative de compatibilidade, cobertura de comandos | validado para 3000.17.20 |
| Podcasts/reels como research | Embalagem e titulo podem divergir do conteudo, claims numericos nao sao fonte | Midia e sinal não verdade; conteudo extraido vence metadata | cards com observed/self-reported/unverified e citacoes line-level | percentual de claims com fonte primaria; mismatches detectados | aplicado neste batch |

## 3. Justificativa de Primeiros Principios ("Verdade")

### Axiomas e limites fundamentais

1. **Contexto e recurso escasso, nao buffer infinito**: tokens custam latencia, dinheiro e atencao. Informacao nao observada nao pode guiar decisao; informacao excessiva reduz recuperacao e aumenta lost-in-the-middle. Logo, outputs grandes devem viver fora do contexto e entrar por recorte content-addressed.
2. **Computacao fisica**: I/O, serializacao JSON, process spawn e filesystem writes dominam hooks de baixa latencia. CPU cache e memoria favorecem streaming, deduplicacao e evitar serializacao repetida. Toda decisao de performance exige medicao local, nao intuicao.
3. **Limites cognitivos humanos**: Doherty <400ms para sensacao interativa, Hick/Hyman para escolhas, Miller para memoria de trabalho, e atencao finita para auditoria. O bundle deve comprimir estado em contagens, next actions e artefatos navegaveis, nao em logs brutos.
4. **Lei economica do harness**: quando o custo marginal de gerar codigo cai, o custo marginal de verificar vira o gargalo. Testes, gates, evidence ledgers e acceptance criteria sao o ativo escasso.
5. **Seguranca e boundary property**: conteudo externo, midia, transcripts, webpages, outputs e tool results sao untrusted. Seguranca depende de parse estrito, provenance, minimizacao, redaction, sandboxing e fail-closed gates.
6. **Sistemas socio-tecnicos**: automacao que remove compreensao humana aumenta risco de deskilling. O objetivo nao e maximizar automacao; e maximizar alavanca verificada preservando legibilidade, reversibilidade e julgamento.
7. **Compatibilidade e empirica**: uma interface e o comportamento observado do artefato instalado, nao a intencao do changelog. Hash, help, schemas e probes versionados vencem documentacao secundaria.

### Cadeia causal

Se o bundle externaliza evidencia, mede uplift, isola trabalho paralelo, contrata CLIs com orcamento de saida e valida compatibilidade por probes, entao reduz tokens e retrabalho sem sacrificar controle. Se nao mede, vira copia superficial de tendencias. Se automatiza demais sem gates, acumula divida tecnica e risco de seguranca. Portanto a vantagem nao e "mais agente"; e harness mensuravelmente melhor por unidade de contexto, custo e risco.

## 4. Camada de Produto & Arquitetura Master

### Jobs do usuario e priorizacao

| Job story | Feature | RICE | Kano |
|---|---|---:|---|
| When tool output overflows, I want deterministic recall, so I can inspect evidence without context loss. | Output evidence completion | 9*3*0.8/2 = 10.8 | Basic |
| When evaluating a skill, I want baseline-vs-guided uplift, so I can reject placebo instructions. | Skill uplift harness | 9*3*0.7/4 = 4.7 | Performance |
| When a CLI emits data, I want bounded structured output, so I can act without token blowup. | CLI contract v3 output budgets | 8*2.5*0.75/3 = 5.0 | Performance |
| When several agents work, I want isolated writable state, so I can merge without collisions. | Crew/worktree isolation policy | 7*2.5*0.7/2 = 6.1 | Basic |
| When Devin CLI changes, I want empirical compatibility probes, so I can pin only what is proven. | Release probe matrix | 8*2*0.85/2 = 6.8 | Basic |
| When operating GUI tasks, I want compact state diffs, so I can reduce observation cost. | Accessibility-diff observation spike | 5*2.5*0.6/4 = 1.9 | Delighter |
| When reviewing agent work, I want readable evidence traces, so I can trust or reject quickly. | Human-legible traces and cards | 8*2*0.65/3 = 3.5 | Performance |

### Por que melhor que alternativas de mercado

O bundle nao vence por ter mais skills, mais estrelas ou mais automacao. Ele vence se cada capacidade tiver contrato local, teste executavel, ledgers auditáveis, custo medido e kill criteria. Firstmate prova demanda por distro/crew; context-mode prova demanda por external memory; modern-web-guidance prova demanda por skill uplift; AXI prova demanda por agent ergonomics; Qwen prova demanda por observacao estrutural. A oportunidade do bundle e integrar essas licoes sem copiar implementacao ou licenca incompativel, com governanca mais forte que os exemplos publicos.

### Deep Modules e fronteiras

| Modulo profundo | Interface minima | Invariantes |
|---|---|---|
| `output-evidence` | `archive_output`, `recall`, `search` | bytes persistidos com sha256; redaction antes de durabilidade; recall deterministico; sem delecao automatica |
| `skill-eval` | `run_case`, `compare`, `append_ledger` | baseline e guided executam mesmo prompt; held-out separado; resultado append-only; sem claim sem comando |
| `cli-contract` | `_dumps`, `_stamp`, `emit_budgeted` | api_version estavel; UTF-8; overwrite refusal; `ok:false` implica exit nonzero; truncamento declarado |
| `crew-isolation` | `dispatch`, `merge_report`, `conflict_scan` | um writable owner por caminho; liaison nao edita workers; conflitos explicitos; no fanout writes |
| `compatibility-probe` | `probe`, `snapshot`, `compare_baseline` | nao muta instalacao; registra hash/versao/comando; falha vira evidencia, nao excecao oculta |
| `observation-budget` | `snapshot`, `diff`, `spill` | observacao compacta por default; screenshot apenas fallback; arvore grande vai para artefato externo |

### ADRs essenciais

1. **ADR: content-addressed output evidence vs. manter overflow no contexto**
   - Top-2 debate: guardar tudo no contexto simplifica raciocinio imediato, mas explode custo e lost-in-the-middle. Store externo exige recall discipline, mas preserva evidencia completa.
   - Rejected alternative: resumo como unica evidencia, porque perde reprodutibilidade.
   - Kill criterion: se recall p95 exceder budget ou recall success cair abaixo do minimo medido em held-out, revisar UX/indexacao.
2. **ADR: measured skill uplift vs. `validated_by` estatico**
   - Top-2 debate: validacao estatica e barata, mas confunde existencia de teste com efeito causal. Harness custa compute, mas expõe placebo.
   - Rejected alternative: confiar em stars/benchmarks de vendor.
   - Kill criterion: se o harness for ruidoso demais para distinguir tratamentos repetidos, simplificar para smoke validation e declarar limite.
3. **ADR: end-gated autonomy vs. approval a cada passo**
   - Top-2 debate: approval por passo maximiza controle local, mas torna loops longos inviaveis e treina cliques sem atencao. Gates finais preservam throughput e auditabilidade.
   - Rejected alternative: autonomia sem ledger/gates.
   - Kill criterion: escaped defects, destructive near-misses ou reversao cara acima do budget forcam apertar gates.
4. **ADR: empirical CLI compatibility probes vs. changelog-first**
   - Top-2 debate: changelog-first e rapido, mas binarios e docs podem divergir. Probes sao trabalhosos, porém medem artefato real.
   - Rejected alternative: auto-bump de pin apos testes superficiais.
   - Kill criterion: probes com falsos positivos/negativos recorrentes deixam de ser fonte confiavel e exigem redesign.
5. **ADR: structured observation diffs vs. screenshots always-on**
   - Top-2 debate: screenshots sao universais, mas caros e dificeis de diffear. Accessibility trees sao estruturais, porém incompletos em canvas/cross-platform.
   - Rejected alternative: abandonar fallback visual.
   - Kill criterion: se success de tarefas GUI cair ou diffs omitirem estados decisivos, voltar a visual-first.

### NFR budgets propostos

| NFR | Budget inicial |
|---|---|
| Hook fast path sem overflow | p95 <2ms overhead por evento |
| Overflow archive 2MB | p95 <150ms acima do caminho base |
| Evidence recall 1MB/blob indexado | p95 <100ms em disco local quente |
| CLI default response | <=4KB ou truncamento estruturado explicito |
| Compatibility probe batch | <=5min sem rede mutavel ou side effects |
| Full validation antes de push | audit + pytest + held-out verdes; sem skip sem aprovacao |
| Skill uplift experiment | seed fixa, prompt fixo, repeticao suficiente para estimar variancia antes de claim |
| GUI observation | reduzir tokens por observacao vs screenshot baseline; sem regressao de task success |

## 5. Hardening & Otimizacao Atomica e Modular

### Nivel atomico

| Superficie atomica | Hardening | Otimizacao |
|---|---|---|
| URL/seed parsing | parse allowlist de hosts/esquemas; nunca executar texto untrusted | regex simples ou parser stdlib; sem deps novas |
| Output persistence | redacao antes de escrita; sha256; append atomic; UTF-8 pinned | streaming/chunked writes; dedupe por hash; zero re-serializacao |
| SQLite/FTS | parameterized queries; timeouts; schema migrations explicitas | indice minimo; consultas cobertas; transacao unica por batch |
| Hook payloads | schema estrito, tipos minimos, session id opcional nunca spoofado | serializar uma vez por batch; spawn apenas contratos necessarios |
| CLI emitters | `ok:false` exit nonzero; overwrite guard; errors estruturados | counts upfront; compact JSON; pagination por cursor |
| Test execution | failing test antes de fix; incident link; sem delecao de teste | paralelismo controlado; isolamento por tmpdir/worktree |
| External research | trust label; citation line/path; self-report tag | cache local explicitamente descartavel; evitar refetch |

### Nivel modular

| Modulo/fronteira | Hardening | Otimizacao |
|---|---|---|
| Hooks chain | fail-closed para gates de seguranca; fail-open apenas onde documentado e medido | consolidar processos; medir p95; sem observability extra sem skill |
| Output evidence | blast radius local; sem secrets; recall auditavel | retrieval por recorte; nao reidratar blob inteiro por default |
| Skill eval | held-out imutavel; ledger append-only; prompts versionados | batch independente; free-model routing dentro da policy |
| Crew/worktrees | writable owner por path; merge scan; subagent contracts | parallel apenas tarefas disjuntas; max fanout por cost guard |
| CLI compatibility | probes read-only; hash evidence; sem auto-bump | cache por versao instalada; diff incremental |
| Computer-use | untrusted screen text nao vira instrucao; confirmation para ações destrutivas | snapshot diff; batch actions; screenshots sob demanda |

## 6. Superficies de Contato Excelencia

### CLI e envelopes JSON

1. **Facilitar**: comandos com defaults seguros, `--help` conciso, dry-run onde ha mutacao, saida estruturada com counts e next action.
2. **Resolver**: erro diz causa exata, artefato afetado e comando copy-pasteable de recuperacao. `ok:false` nunca finge sucesso.
3. **Impressionar**: respostas compactas, deterministicas, com provenance `api_version`/bundle/wrapper e latencia baixa.
4. **Ser Intuitivo**: overwrite impossivel por default, nomes consistentes, zero modo interativo escondido, pagination previsivel.

### Onboarding/setup

- Um comando deve produzir smoke verification e apontar o primeiro artefato util.
- Dependencias externas exigem `doctor` com presenca/ausencia e versao, sem stack trace como primeira experiencia.
- Nenhuma feature deve exigir leitura de historico de conversa para ser descoberta.

### Hooks e automacao

- Hook output deve ser silencioso quando nominal e acionavel quando anomalo.
- Fast path nao pode penalizar cada shell command por uma feature rara.
- Qualquer hook que persista evidencia deve declarar path, hash e politica de redacao.

### Agent/subagent contact surface

- Contratos de subagente devem declarar read-only vs write, outputs esperados, fontes primarias e limite de escopo.
- O controller nunca persiste payload sem reabrir fonte primaria amostrada ou completa conforme risco.
- Fanout apenas para tarefas independentes; shared state exige owner explicito.

### Documentacao e cartoes de evidencia

- Documentos novos levam `validated_by` honesto.
- Cards e dossies distinguem observed, self-reported e unverified.
- Nenhum benchmark de vendor vira claim de bundle sem reproducao local.

### Erros e recovery

- Toda falha recorrente vira teste de regressao ou entrada de ledger.
- Erros de UX devem incluir proximo comando seguro.
- Falhas de aquisicao de midia nao sao escondidas: entram em dl_errors/coverage e no relatorio final.

## Rastreabilidade de evidencia e gaps abertos

- Evidencia principal deste dossie: `.devin/research/media-osint-20261215-devincli/` cards, frames notes, captions digest, ASR report, external verification digest, `bundle-implications.md` e probes `.devin/scratch/cli-3000.17.20-probe/`.
- Claims de benchmark de Firstmate/AXI/context-mode/Qwen/Modern Web Guidance permanecem vendor/self-reported ate reproducao.
- O episodio Nicolelis e predominante opinao/self-report; seu valor para o bundle e epistemico e cognitivo, nao roadmap tecnico literal.
- O dossie nao autoriza implementacao direta. Ele prioriza direcoes para ciclos evidence-backed subsequentes.
