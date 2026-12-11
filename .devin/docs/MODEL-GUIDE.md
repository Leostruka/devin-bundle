# Model Guide

validated_by: tests/validation/test_model_pin_contract.py, tests/validation/test_context_pressure.py, tests/validation/test_model_account_pricing.py, tests/held-out/test_swe2_flash_contract.py

Política de modelos do bundle, nativa SWE-2. O roteamento é por **nível de esforço** (Medium/High/Max) mais a **fast lane** da família Flash, não por tamanho de modelo. Valores concretos estão em `data/bundle-models.json`; as variáveis de ambiente `BUNDLE_DEFAULT_MODEL`, `BUNDLE_MAX_MODEL`, `BUNDLE_MEDIUM_MODEL` e `BUNDLE_FAST_MODEL` podem sobrescrever os padrões. A versão validada do CLI está em `data/bundle-identity.json`.

## Precificação plano-dependente (correção verificada em 2026-12-09)

A política distingue três fatos que versões anteriores misturavam:

1. `free_until` preserva janelas promocionais de trial/free-plan. É um fato histórico, não a verdade de custo da conta atual.
2. `free_on_plans` registra inclusão gratuita por plano conforme documentação do vendor. Em 2026-12-09, SWE-2.1 consta como free sem data de fim no Desktop/CLI para Pro, Max e Teams.
3. `account_context` registra a conta verificada deste bundle: `Devin Pro`, comando `devin auth status`, verificado em `2026-12-09T09:27:14Z`. `devin models list` mostrou os pins operacionais SWE-2.1 como Free nessa conta.

Consequência operacional: para esta instalação, swe-2-1-medium e swe-2-1-max permanecem lanes gratuitas depois de 2026-12-08 porque a conta é Pro. Em trial/free-plan, a janela promocional e o pricing posterior continuam relevantes. O audit resolve custo contra o `account_context`; o resolver sem tier explícito mantém a semântica promocional legada usada pelo contrato held-out.

## Política de custo: free-only com alerta precoce (decisão do usuário, 2026-12-09)

D1 resolvido pelo usuário em 2026-12-09: **manter apenas free tier** em todos os pins operacionais e ser informado sobre qualquer troca o quanto antes. Verificação live no momento da decisão (`devin models list`): swe-2-1, swe-2 e swe-2-flash nos tiers padrão constavam Free nesta conta.

Mecânica do alerta precoce:

1. `scripts/probe-model-pricing.py` executa `devin models list`, classifica cada modelo como Free/pago e compara os pins operacionais (roles do registry + pins de config). Drift = pin pago, ou pin ausente da listagem.
2. O probe grava estado offline em `.devin/scratch/model-pricing-probe.json` (não versionado, estado local).
3. Audit check c31c lê esse estado: drift vira **erro** (política free-only violada na realidade), evidência com mais de 7 dias ou incompleta vira warning de re-probe.
4. Em drift: notificar o usuário imediatamente; nunca continuar silenciosamente num pin pago; re-pinar para modelo free ou aguardar decisão explícita.

O contrato da decisão está em `data/bundle-models.json` bloco `cost_policy`. c31b continua vigiando janelas promocionais declaradas; c31c cobre a verdade live da conta, que fatos estáticos não enxergam.

## Comparação técnica: SWE-2.1 vs SWE-2 vs SWE-2 Flash (2026-11-25)

Fonte primária: cognition.com/blog/swe-2-1 (2026-11-24) + `devin models list`.
Ressalva metodológica: benchmarks são vendor-run (Cognition), publicados há 1
dia, sem reprodução independente; porém SWE-2 foi re-executado no mesmo harness
e edição de benchmark, então os deltas são de modelo, não de edição. Rollback
de qualquer pin é trivial (1 linha), então o risco de adoção é baixo.

### Qualidade (mesma edição de benchmark, mesmo harness)

| Benchmark | SWE-2.1 | SWE-2 | delta |
|---|---|---|---|
| Terminal-Bench 4.1 | 50.0 | 24.2 | +25.8 (+107%) |
| FrontierCode 2.0 | 41.3 | 24.1 | +17.2 |
| ProgramBench | 44.0 | 17.0 | +27.0 |
| SWE-Atlas QA | 71.0 | 63.7 | +7.3 |
| SWE Marathon v1.2 | 54.9 | 32.5 | +22.4 |
| ExploitBench | 80.0 | 36.1 | +43.9 |

SWE-2 Flash não aparece nessas tabelas: é uma família diferente (post-train do
Inkling-Small 276B/12B MoE, Apache-2.0) otimizada para throughput, não para
teto de qualidade. Ordem de qualidade esperada: SWE-2.1 > SWE-2 > Flash.

### Velocidade, contexto, custo

| | SWE-2.1 | SWE-2 | SWE-2 Flash |
|---|---|---|---|
| Throughput | ~60 tok/s | ~60 tok/s | ~200 tok/s (3.3x) |
| Contexto | 262K | 262K | 262K |
| Effort tiers | low/medium/default/high/xhigh/max (6) | medium/high/max (3) | medium/high/max (3) |
| Free em Pro/Max/Teams | sem data de fim (vendor, 2026-12-09) | sem data de fim (vendor, 2026-12-09) | sem data de fim (vendor, 2026-12-09) |
| Promoção trial/free-plan | SWE-2.1 até 2026-12-08 Pacific, depois bridge pricing até 2027-01-30 | janela promocional encerrada em 2026-11-30 | janela high/max encerrada em 2026-12-04; flash-medium disponível no Free plan |
| Ultrafast | Cerebras 10x, pago ($5/$25 por 1M) | lightning pago | lightning pago |

Leitura-chave: SWE-2.1 **domina estritamente** SWE-2 - mesma velocidade, mesmo
contexto, mesma classe de custo na conta Pro, qualidade muito maior.
Não existe razão para pinar swe-2-* onde swe-2-1-* existe no mesmo esforço.
O tradeoff real é contra o Flash: 3.3x throughput vs teto de qualidade menor.

### Decisão por papel (análise de custo-de-falha, 2026-11-25)

**Julgamento / exploração profunda - 14 profiles -> `swe-2-1-max`** (architect,
product-manager, red-team-lead, researcher, reviewer, scrum-master,
security-auditor, sre, tech-lead, thermo-nuclear x2, ux-researcher, domain,
repo-reviewer): upgrade estritamente dominante. A qualidade de julgamento é o
produto inteiro desses papéis; velocidade é secundária. red-team-lead ganha
especialmente: ExploitBench 36.1 -> 80.0.

**Execução técnica correctness-critical - 5 profiles -> `swe-2-1-high`**
(implementer, debugger, qa-ci, performance-engineer, art-director): o custo de
falha domina a perda de 3.3x em throughput. implementer: uma implementação
errada custa um loop inteiro de retry (mais lento que a diferença de tok/s).
debugger: diagnóstico errado manda a investigação inteira pelo caminho errado -
e root-cause em terminal é exatamente o que o benchmark que mais subiu mede.
qa-ci: é o gate de verificação independente; falso passe/falha corrompe a
cadeia de confiança. performance-engineer: interpretação de profiling é
julgamento sobre medição. art-director: output é artefato final sem validação
por execução - não existe loop auto-corretivo, qualidade é tudo.

**`data-analyst` re-pinado para `swe-2-flash-medium`** (2026-12-01, decisão do usuário): throughput de ~200 tok/s e disponibilidade no Free plan sustentam a lane. SQL-first é auto-corretivo -
erros de query surfam imediatamente na execução, e o trabalho é iterativo por
natureza (exploração). Throughput de iteração domina; quando uma análise é
conclusiva e cara, o parent (2.1-max) revisa.

**Volume mecânico / triagem - 5 profiles permanecem `swe-2-flash-medium`**
(chief-of-staff, copywriter, issue-tracker, sentinel, triage-labels): trabalho
mecânico constrainado por template/contrato, teto de qualidade do flash
suficiente, e throughput alto. A justificativa de custo absoluto mudou em
2026-12-09: nesta conta Pro, SWE-2.1 também é free; flash-medium continua sendo
o fallback mais portátil para Free plan e a lane de maior velocidade. copywriter
é borderline (texto é artefato final), mas o trabalho é spec-constrainado com
claims traceability - mecânico por design.

**Parent/default -> `swe-2-1-max`**: mesmo raciocínio de dominância.

**Fast lane (`fast_role_model`) re-pinada para `swe-2-flash-medium`** (2026-12-01,
decisão do usuário): a lane existe para throughput em trabalho bounded.
flash-medium mantém a mesma velocidade do flash-high e é a variante Flash mais
portátil para Free plan. Nesta conta Pro, o custo não é mais o diferencial
principal, porque SWE-2.1 e Flash constam como Free; o diferencial operacional
é throughput. Trade-off aceito: esforço medium em vez de high na lane; trabalho
bounded auto-corretivo não depende do tier de esforço. `swe-2-flash-high` e
`swe-2-flash-max` continuam disponíveis via override `BUNDLE_FAST_MODEL` quando
o esforço maior justificar a lane.

**Novos tiers aproveitáveis**: `swe-2-1-xhigh` fica entre high e max - candidato
futuro para papéis que estão em max por completude mas não por profundidade
(ex.: scrum-master). `swe-2-1-low`/default: execução simples com qualidade de
geração atual. Nenhum pin usa ainda - adoção depende de evidência de que max
está overkill em algum papel (medir, não assumir).

## Effort levels

No SWE-2.1 (e legado SWE-2), esforço é o nível de raciocínio embutido no `model_uid`. Não é um campo separado na config - a variante escolhida define o esforço. A UI oferece `Alt+T` para alternar.

| Nível | model_uid | Quando usar | Custo |
|---|---|---|---|
| **Medium** | `swe-2-1-medium` | Tarefas simples, ajustes pontuais, scripts isolados, edições mecânicas. Spec claro; sucesso verificável por um teste/build. | Free nesta conta Pro; promoção trial terminou em 2026-12-08 |
| **High** | `swe-2-1-high` | Tarefas que atravessam múltiplos arquivos, debugging bounded, decisões com várias constraints. **Default geral.** | Free nesta conta Pro; promoção trial terminou em 2026-12-08 |
| **Max** | `swe-2-1-max` | Tarefas abertas, refatorações globais, long-horizon coding, decisão custosa/irreversível. | Free nesta conta Pro; promoção trial terminou em 2026-12-08 |
| legado | `swe-2-{medium,high,max}` | Geração anterior, dominada estritamente pela 2.1 (ver comparação no topo) - não pinar. | Free nesta conta Pro; promoção trial encerrada |
| **Fast** | `swe-2-flash-{medium,high,max}` | Fast lane Flash (~200 tok/s, 3x SWE-2): execução bounded, volume mecânico, coding rotineiro. | Free nesta conta Pro; flash-medium é a variante mais portátil para Free plan |

**Regra prática:** comece no nível que corresponde à forma da tarefa. Suba um nível quando a verificação falhar, não antes. Ver `context-hygiene` para a base empírica.

### Escalonamento pontual (one-turn max) e padrão advisor

Dois padrões da comunidade que o bundle já suporta:

- **"Ultrathink" (escalonamento de um turno):** para uma decisão pontual de alta exigência (arquitetura crítica, bug que resistiu a 2+ hipóteses), suba para `swe-2-1-max` naquele turno via `Alt+T` e volte ao nível normal em seguida. Não rode a sessão inteira em Max - é desperdício no resto do trabalho.
- **Advisor (consulta escalonada):** trabalho corrente em High/Medium; subagents rotineiros na fast lane (`swe-2-flash-high` execução bounded / `swe-2-flash-medium` volume); e quando aparece decisão difícil (arquitetura, bug estranho, julgamento irreversível), consulte o papel `advisor` (`advisor_role_model: swe-2-1-max` em `data/bundle-models.json`) - na prática, dispare um subagent `architect`/`reviewer` (Max, gratuito) como segunda opinião em vez de mudar o modelo do parent. O parent continua conversando e implementando; o advisor só decide.

### Cache affinity (evidência: routing de produção, 2026-11)

Roteadores de produção pinam modelo **por tarefa**, não por chamada: prompt cache é específico do modelo e input repetido custa ~90% menos, então trocar de modelo no meio de uma lane joga fora a cache quente - um modelo caro cache-quente pode sair mais barato que um barato cache-frio. O pinning do bundle por dispatch já é alinhado por construção (cada subagent é uma tarefa). Diretriz operacional: **mantenha o mesmo modelo nas rodadas de `resume` de uma lane** (fix rounds R1-R3 em dispatching-parallel-agents); troque de modelo só quando a lane está falhando por qualidade de modelo (R≥4, fresh implementer mais capaz), nunca por conveniência de throughput. Fonte: `research/articles-20261202/rag-memorag-routing-chawla.md`.

## Primary model (parent)

O modelo primário (parent) é definido por `BUNDLE_DEFAULT_MODEL` (ou `data/bundle-models.json.default_parent_model`). Default do bundle: **`swe-2-1-max`** (Max effort, 262K, Free nesta conta Pro verificada em 2026-12-09).

| Atributo | Valor | Fonte |
|---|---|---|
| model_uid | `swe-2-1-max` | `data/bundle-models.json` / `devin models list` |
| Context window | `context_window` do registro | `data/bundle-models.json` |
| Effort | definido pelo sufixo do `model_uid` | esta tabela |
| Tool use | nativo durante inferência | Devin docs |
| Custo | `cost_tier: free` para o default | `data/bundle-models.json` / `devin models list` |

### Implicações para o harness

1. **Raciocínio nativo**: SWE-2 planeja e raciocina sem instruções de
   chain-of-thought. Prompts, skills e profiles declaram O QUE deve ser feito
   e os critérios de aceitação, nunca COMO raciocinar ("pense passó a passo",
   "planeje antes de agir" são anti-padrões).

2. **Tool-use nativo**: o modelo decide quando invocar ferramentas durante
   inferência. O harness não deve over-specificar regras de tool-use —
   Rule 17 (verify with tools) alinha naturalmente.

3. **Prompt caching**: manter AGENTS.md e system prompt cache-stable. Regras pinned no topo = prefixo estável = cache hit. Não reordenar regras pinned frequentemente.

4. **Lost-in-the-middle (arXiv:2307.03172)**: curva U-shaped confirmada.
   Constraints críticas no início (pinned rules), contexto recente no fim,
   evitar dependência de informação no meio do contexto. Constraint-pinning
   (Rule 14) é a defesa correta.

5. **Budget**: porcentagens fixas da `context_window` em `data/bundle-models.json`
   são consumidas por AGENTS.md, SKILL-TIERS.md, skills invocadas e tool defs.
   O restante fica disponível para trabalho.

## Subagent models

Subagents usam os variantes SWE-2 e SWE-2 Flash, escolhidos por nível de esforço e pela fast lane:

| Campo | Descrição | Effort | Custo | Notas |
|---|---|---|---|---|
| `swe-2-1-max` | Parent + Subagent Max | max | Free nesta conta Pro | Default do bundle; julgamento, exploração, review |
| `swe-2-1-high` | Execução correctness-critical | high | Free nesta conta Pro | implementer/debugger/qa-ci/perf-engineer/art-director |
| `swe-2-1-medium` | Variante Medium (`BUNDLE_MEDIUM_MODEL`) | medium | Free nesta conta Pro | Nenhum profile pinado; disponível p/ overrides |
| `swe-2-1-{low,xhigh}` | Tiers novos sem pin ainda | low/xhigh | Free nesta conta Pro | Candidatos futuros; adoção exige evidência |
| `swe-2-{medium,high,max}` | Legado (geração anterior) | - | Free nesta conta Pro | Dominado pela 2.1; não pinar |
| `swe-2-flash-high` | Fast lane high (`fast_role_model`) | high | Free nesta conta Pro | Execução técnica bounded; custo fora dos planos incluídos segue pricing vendor |
| `swe-2-flash-medium` | Fast lane medium | medium | **Free permanente** (`free_tier_permanent: true`) | Volume mecânico, triagem; fallback mais portátil |
| `swe-2-flash-max` | Fast lane max | max | Free nesta conta Pro | Escalonamento de throughput dentro dos planos incluídos |

**⚠️ CRÍTICO**: aliases não canônicos podem apontar para um modelo pago - **não use** sem verificar `data/bundle-models.json`.
Os agents/ devem fazer pin com os variantes canônicos (`swe-2-1-max` / `swe-2-1-high` / `swe-2-flash-high` / `swe-2-flash-medium`) do bundle.

**Nota swe-2-flash (atualizada 2026-12-09):** familia `swe-2-flash-{medium,high,max}` (262K, `devin models list`) - lane rapida para volume: automacoes, code review mecanico, docs, feature dev simples. ~200 tok/s (3x SWE-2), post-train de Inkling-Small 276B/12B; benchmarks self-reported, sem API nem pesos publicos. Na conta Pro verificada, as variantes aparecem como Free. Fora dos planos incluídos, aplicam-se as janelas promocionais e o pricing vendor; `swe-2-flash-medium` permanece o fallback mais portátil. Prefira Flash para subagents de execucao bounded quando throughput dominar qualidade.

**⚠️ CRÍTICO - `subagent_explore` (built-in) pode ser pago**: o profile built-in
`subagent_explore` roda no default router do CLI, que pode cobrar por token.
Não há override local - apenas enterprise settings podem mudar isso.
**NUNCA dispatchar `subagent_explore`.** Usar o profile customizado `researcher`
(`agents/researcher.md`, pin `model: swe-2-1-max`, gratuito, veja `data/bundle-models.json`)
que tem as mesmas capacidades read-only. Fonte: docs.devin.ai/cli/subagents.

### Fusion (lead/sidekick) - cognition.com/blog/local-fusion

O runtime Fusion pareia um modelo frontier ("lead", plano+review) com um
cost-effective ("sidekick", execução). Decisões que mudam por par:

- **Brief prescriptive vs solto**: sidekick mais forte (SWE-2) permite ao lead
  deixar detalhes de implementação em aberto; sidekick fraco exige briefs
  prescritivos (mais tokens de lead, menos rodadas de correção).
- **Pushback**: sidekick forte -> encorajar challenge (pega erros do plano);
  fraco -> opinativo degrada custo/qualidade.
- **Custo total**: sidekick mais forte não sobe o custo na prática - cada erro
  evitado poupa rodadas de raciocínio do frontier model. Preço/token menor é
  menos útil que menos tentativas.

Implicação no bundle: pairing `swe-2-1-max` lead + `swe-2-1-max` sidekick é coerente
com a fonte; downgrade do sidekick só economiza se o brief subir de prescrição.

### Self-compaction (diferencial chave)

Os subagentes do bundle são treinados para:
1. Escrever summaries informativos e concisos do estado de trabalho.
2. Resumir a partir desses summaries eficientemente.

Isso significa que os subagentes preservam constraints melhor que modelos genéricos
durante compaction. Mas Governance Decay (arXiv:2606.22528v2) mostra que compaction
dropa constraints em TODOS os modelos testados - constraint-pinning ainda é necessário.

O hook `constraint-pinning.py` tem heuristic `summary_retains_constraints()` que
verifica se key phrases sobreviveram. Para subagentes treinados, o summary é mais
likely de reter constraints → pinning fires less often → comportamento correto
(pin só quando necessário).

### Implicações para subagent dispatch

1. **Context window**: a janela do subagent está em `data/bundle-models.json` (262K). Subagents podem fazer mais trabalho antes de precisar compaction. Fan-out econômico.
2. **Self-compaction**: subagents podem rodar mais tempo sem perda de contexto. Menos necessidade de `context-hygiene` em subagents.
3. **Conciso por design**: SWE-2 é treinado para output conciso. Não fightar com regras verbose. Rule 8 (telegraphic) alinha.
4. **Coding strength**: para tarefas de coding (implementação, debugging, refactoring), o parent deve delegar para subagentes em vez de implementar inline.

### Matriz de routing: parent inline vs subagent

| Task type | Best function | Como executar | Por quê |
|---|---|---|---|
| Implementação de código | Subagent Flash High | `implementer` subagent | Spec'd work, execução bounded, ~200 tok/s |
| Debugging de código | Subagent Flash High | `debugger` subagent (parent planeja) | Iteração de hipóteses rápida |
| Verificação de gates (QA/CI) | Subagent Flash High | `qa-ci` subagent | Re-execução mecânica de gates |
| Volume mecânico/triagem | Subagent Flash Medium | `sentinel`, `copywriter`, `issue-tracker`, `triage-labels` | Observação paralela, docs, labels; free permanente |
| Code review | Subagent Max | `reviewer` subagent | Julgamento independente |
| Research/exploração | Subagent Max | `researcher` subagent | Alto contexto, free |
| Arquitetura (routine) | Subagent Max | `architect` subagent | Trade-off analysis |
| Arquitetura (high-stakes) | Parent model | inline ou `subagent_general` | Needs parent reasoning |
| Final whole-branch review | Parent model | inline ou `subagent_general` | Judgment task, max capability |
| Reasoning diverso | Parent model | inline | Primary model for diverse reasoning |
| Fix-loop escalation (R4-5) | Parent model | `subagent_general` | Fresh eyes + parent reasoning |
| Coordenação/orquestração | Parent model | inline (parent) | Parent role, never delegate |

### Subagent vs compaction: quando usar cada um

Fonte: dreaming.press/posts/subagents-vs-compaction-isolate-context

| Resposta | Mecanismo | Custo | Sobrevive reset? | Quando usar |
|---|---|---|---|---|
| **Subagent** | Fresh window, só final message retorna | ~15x tokens, sem herança automática | N/A — parent nunca teve o lixo | Subtask separável com resultado sumarizável (research sweep, file exploration, parallel review) |
| **Compaction** | Sumariza transcript, dropa verbatim | Lossy: specifics omitidos gone for good | Não — summary ainda em-window | Thread contínua de raciocínio que deve ficar coerente |
| **Context editing** | Evicta tool results antigos, keep 3 | Invalida prompt cache prefix | Parcial — results re-fetchable | Loop vivo que precisa de tool results recentes |

**Regra de composição**: subagents mantêm o orchestrator lean; compaction
mantém cada loop long-lived sob seu cap. Use subagents para evitar que
trabalho bulk entre no parent window; use compaction quando o trabalho
já está no parent e precisa continuar coerente.

Para o parent (`swe-2-1-max`) despachando subagents:
- Pesquisa/exploração extensa → `researcher` (2.1 Max, retorna só síntese)
- Implementação bounded → `implementer` (2.1 High)
- Verificação mecânica de gates → `qa-ci` (2.1 High)
- Debugging iterativo que precisa de contexto acumulado → inline + compaction
- Arquitetura/decisão que precisa ver tudo → inline (parent, High)

## Estratégia de model pin em agents/

Geração migrada para SWE-2.1 em 2026-11-25 (dominância estrita sobre SWE-2 - ver comparação no topo). Julgamento fica em `swe-2-1-max`; execução correctness-critical em `swe-2-1-high`; loops auto-corrigíveis e volume mecânico permanecem na fast lane Flash (throughput 3.3x; flash-medium permanece free após a janela).

| Agent | model: pin | Lane | Racional |
|---|---|---|---|
| researcher | `swe-2-1-max` | Max | Read-only, alto contexto, exploração profunda |
| architect | `swe-2-1-max` | Max | Trade-off analysis |
| reviewer | `swe-2-1-max` | Max | Julgamento independente |
| repo-reviewer (.devin) | `swe-2-1-max` | Max | Review local two-axis |
| domain (.devin) | `swe-2-1-max` | Max | Interpretação de domínio/arquitetura |
| product-manager | `swe-2-1-max` | Max | Spec authoring, RICE/Kano |
| tech-lead | `swe-2-1-max` | Max | Architecture spec, ADRs |
| security-auditor | `swe-2-1-max` | Max | STRIDE/DPIA audit |
| scrum-master | `swe-2-1-max` | Max | Detecção de conflito de spec, verdicts de pipeline |
| red-team-lead | `swe-2-1-max` | Max | Planejamento de engagement, evidence discipline |
| sre | `swe-2-1-max` | Max | Incident response, rollback decisions |
| ux-researcher | `swe-2-1-max` | Max | Usability research, heuristic evaluation |
| thermo-nuclear-review-subagent | `swe-2-1-max` | Max | Branch audit profundo |
| thermo-nuclear-code-quality-review-subagent | `swe-2-1-max` | Max | Quality audit profundo |
| implementer | `swe-2-1-high` | 2.1 High | Bounded coding, spec'd work |
| debugger | `swe-2-1-high` | 2.1 High | Iteração de hipóteses, root cause |
| qa-ci | `swe-2-1-high` | 2.1 High | Re-execução mecânica de gates |
| data-analyst | `swe-2-flash-medium` | Fast Medium | SQL/viz bounded |
| performance-engineer | `swe-2-1-high` | 2.1 High | Profiling, measured optimization |
| art-director | `swe-2-1-high` | 2.1 High | Design spec authoring bounded |
| copywriter | `swe-2-flash-medium` | Fast Medium | Docs/marketing map, volume |
| sentinel | `swe-2-flash-medium` | Fast Medium | Observador paralelo, diff-checking |
| chief-of-staff | `swe-2-flash-medium` | Fast Medium | SysAdmin watchdog, AUTO-FIX whitelist |
| issue-tracker (.devin) | `swe-2-flash-medium` | Fast Medium | CRUD de issues Markdown |
| triage-labels (.devin) | `swe-2-flash-medium` | Fast Medium | Mapeamento de labels, mecânico |

Built-ins sem pin possível: `subagent_general` (herda parent), `subagent_explore` (router pago possível, **nunca dispatchar**, usar `researcher`), `watchdog`/`advisor` (sem arquivo de profile; o papel `advisor` resolve via `advisor_role_model: swe-2-1-max` no registro).

**Por que pin e não alias?** Aliases não canônicos podem apontar para um modelo pago.
Use os variantes canônicos do bundle (`swe-2-1-max` / `swe-2-1-high` / `swe-2-flash-high` / `swe-2-flash-medium`)
que são gratuitos e têm a maior `context_window`. Sem pin, o router pode
resolver para um modelo pago. Quando novas versões saírem, atualize os agents/
para os novos modelos listados em `data/bundle-models.json`.

O parent (`swe-2-1-max`) faz trabalho complexo inline. Para implementação
que precisa do parent, usar `subagent_general` (herda parent, **gratuito**
quando parent é free) ou pin `model: swe-2-1-max` no agent.

### Profiles built-in vs custom agents (custo)

| Profile | Modelo | Custo | Quando usar |
|---|---|---|---|
| `subagent_general` | Herda parent (`swe-2-1-max`) | **Gratuito** (quando parent é free) | Implementação que precisa do parent, contexto isolado |
| `subagent_explore` | Default router do CLI | **PAGO** (possível) | **EVITAR** — usar custom agent `researcher` (gratuito) em vez |
| Custom agents (researcher, architect, etc.) | `swe-2-1-max` / `swe-2-1-high` / `swe-2-flash-high` / `swe-2-flash-medium` (pin) | **Gratuito** (quando free no registro) | Pesquisa, arquitetura, review, debug, implementação |

**⚠️ Nunca usar `subagent_explore`** - ele pode resolver para um modelo pago.
Os custom agents com os pins canônicos são gratuitos e têm mais contexto.
Fonte: docs.devin.ai/cli/subagents.

**Nota de lifecycle:** o registro de profiles é lido no START da sessão.
Um `agents/*.md` instalado no meio da sessão aparece no `devin doctor` mas
`run_subagent` falha com "failed to start" até a próxima sessão (observado
com `sentinel` 2026-11-05; `chief-of-staff`/`researcher`, instalados antes,
spawnaram normalmente).

## Modelos pagos - política CONDICIONAL

**Gratuitos** na assinatura são definidos em `data/bundle-models.json`
com `cost_tier: free`:

- `swe-2-1-{low,medium,default,high,xhigh,max}`: geração atual - free **até 2026-12-08**, depois desconto até 2027-01-30
- `swe-2-{medium,high,max}`: legado, dominado - free **até 2026-11-30**
- `swe-2-flash-{high,max}`: fast lane - free **até 2026-12-04 18:00 UTC**
- `swe-2-flash-medium`: fast lane - free **permanente** (`free_tier_permanent`)

**Pagos**: quaisquer entradas com `cost_tier: paid` em `data/bundle-models.json`,
incluindo aliases/short names. Sempre verifique o registro antes de usar um
modelo não-canônico.

### Janelas gratuitas e a virada de custo (2026-11-30 / 12-04 / 12-08)

| Período | Free | Pago |
|---|---|---|
| Hoje → 2026-11-30 | tudo: `swe-2-1-*` + `swe-2-*` + `swe-2-flash-*` | aliases/paid |
| 2026-11-30 → 2026-12-04 18:00 UTC | `swe-2-1-*` + `swe-2-flash-*` | `swe-2-*` legado |
| 2026-12-04 → 2026-12-08 | `swe-2-1-*` + `swe-2-flash-medium` | legado + flash high/max |
| Após 2026-12-08 | só `swe-2-flash-medium` (`free_tier_permanent: true`) | tudo o resto; 2.1 com desconto até 2027-01-30 |

Leitura operacional: a migracao para SWE-2.1 estende a janela free da politica
atual em 8 dias alem do colapso do flash (12/04 -> 12/08). A virada real da
politica FREE-ONLY agora e 2026-12-08, nao 2026-12-04.

Os campos `free_until` e `free_tier_permanent` em `data/bundle-models.json`
registram essas datas; consulte o registro, não a memória.

### Matriz de decisão FREE-ONLY pós-2026-12-08

Quando `swe-2-1-*` sair do tier free, a política FREE-ONLY colapsa para
`swe-2-flash-medium` como único modelo gratuito permanente:

| Política | Parent | Subagents | Custo |
|---|---|---|---|
| Free puro (default) | `swe-2-flash-medium` | `swe-2-flash-medium` | $0 - aceita perda de esforço max/high |
| Plano pago, menor custo | `swe-2-flash-high` | `swe-2-flash-high` + `swe-2-flash-medium` | ~$0.10/1M in, $0.50/1M out (~1/5 do SWE-2) |
| Plano pago, máxima qualidade | `swe-2-1-max` | `swe-2-1-max` para julgamento | verificar pricing pos-janela |

Decisão pendente do usuário na virada (revisitar preços finais da Cognition);
até lá, dentro das janelas free, os pins atuais já são todos `cost_tier: free`.

### Runbook: execução da transição de janela

O tripwire automático: audit check [31b] avisa 7 dias antes de uma janela
operacional fechar e falha (erro) quando um pin operacional viola a política
free-primary; `test_config_uses_available_free_primary_model` fica vermelho no
mesmo dia. Quando disparar:

0. **Transição intermediária 2026-12-04 (fast lane)**: flash-high/max saem do
   free ANTES do colapso final. Como `swe-2-1-*` continua free até 12/8, as
   opções para `fast_role_model` nessa janela são: (a) flash-medium - mantém
   velocidade, perde quality ceiling; (b) `swe-2-1-high` - mantém qualidade,
   perde o throughput 3.3x que justifica a lane; (c) aceitar flash-high pago 4
   dias se a lane for crítica. Decisão de custo do usuário; default recomendado
   (b) por consistência com a política free-primary, re-avaliado em 12/8 quando
   tudo colapsa para flash-medium de qualquer forma.
1. **Decidir política com o usuário** (é decisão de custo, não técnica):
   free-only (colapsa para flash-medium, perde max/high), flash pago (~1/5 do
   custo SWE-2 legacy), ou 2.1 pago com desconto até 2027-01-30.
2. **Re-pinar conforme a matriz acima**: `config.json` (model + subagent_model),
   `data/bundle-models.json` (role mappings + `is_default_*` flags - exatamente
   um de cada, invariante pinado no held-out), profiles em `agents/` e
   `.devin/agents/` conforme a análise custo-de-falha por papel.
3. **Atualizar o registro**: flip `cost_tier` para `paid` nos ids cuja janela
   fechou (a data em `free_until` não muda - é registro histórico).
4. **Atualizar esta matriz** com os preços finais observados em
   `devin models list` / cognition.com/pricing.
5. **Verificar**: `python audit.py` (55 checks), foco em
   `test_config_uses_available_free_primary_model` +
   `test_swe2_flash_contract.py`, sync live (`install-ledger.py record-all`),
   entrada no ledger. Não editar nada durante o full suite.

### Plano de contingência pós-janela free (2026-12-08+)

Planejamento pedido pelo usuário: o 2.1 pode deixar de ser grátis. Três
políticas possíveis, matriz de fallback pré-computada para execução mecânica
no dia da virada. Decisão de custo é do usuário; este plano torna cada opção
concreta antes da pressão do deadline.

#### Âncoras de preço observadas (2026-11-25, `devin models list`)

| referência | input/1M | cached/1M | output/1M |
|---|---|---|---|
| swe-2 lightning (ultrafast, pago hoje) | $1 | $0.10 | $5 |
| gemini-3.8-flash | $0.75 | $0.08 | $3.75 |
| glm-5.3-flash | $0.15 | $0.03 | $0.50 |
| claude-sonnet-5.5 fusion (sidekick flash-max free) | $2 | $0.10 | $10 |

Preço pós-free do SWE-2.1 ainda não publicado; o blog promete desconto até
2027-01-30. Flash pós-janela: 1/5 do preço do SWE-2 legacy (nota do registry).
`free_tier_permanent` garante flash-medium free para sempre no Desktop+CLI.

#### Volume: gap honesto de telemetria

CLI local não loga tokens por chamada (verificado em 4.4MB de log de sessão
pesada: zero hits de input/output_tokens). Volume real vem do dashboard cloud.
Ordem de grandeza para modelo mental: um dia pesado de sessão interativa
consome ~2-5M tokens blended; com cache hit alto (harness re-lê contexto,
cached é 10x mais barato) o custo blended real fica bem abaixo do preço de
tabela. Fórmula: custo/dia ~= volume_in x $in + volume_out x $out, medir o
volume real no dashboard antes de decidir.

#### Matriz de fallback por política (25 profiles)

| papel atual | A: free-only | B: flash pago | C: 2.1 pago (desconto) |
|---|---|---|---|
| 14 julgamento (2.1-max) | flash-medium | flash-max | 2.1-max (inalterado) |
| 5 execução (2.1-high) | flash-medium | flash-high | 2.1-high (inalterado) |
| data-analyst (flash-high) | flash-medium | flash-high (inalterado) | flash-high (inalterado) |
| 5 mecânicos (flash-medium) | flash-medium (inalterado) | flash-medium (inalterado) | flash-medium (inalterado) |
| parent/subagent default | flash-medium | flash-max | 2.1-max (inalterado) |
| fast lane | flash-medium | flash-high | 2.1-high |

Leitura da tabela: política A degrada TODA a inteligência do bundle para o
tier mecânico (o delta de benchmark 2.1 vs flash é o produto inteiro);
política C é a única que preserva a matriz de decisão atual; política B é o
meio-termo em custo mas perde o quality ceiling nos papéis de julgamento,
exatamente onde o custo-de-falha é mais alto.

#### Política D recomendada (híbrida) - candidato default para 12/8

Custo de erro assimétrico justifica gastar onde errar é caro:

- julgamento (14 profiles + parent): 2.1-max pago. São poucas chamadas de
  alto valor; volume de tokens dominado por execução mecânica, não por elas.
- execução correctness-critical (5): 2.1-high pago OU flash-high conforme o
  preço final publicado. Decisão no dia com preço real.
- volume mecânico (5) + data-analyst: flash-medium free permanente /
  flash-high conforme necessidade medida.
- fast lane: flash-high pago (1/5 do legacy) se throughput importar,
  senão flash-medium free.

#### Alternativas externas no catálogo (56 famílias)

Para a conversa de custo, sem re-arquitetar o bundle agora:

- glm-5.3-flash a $0.15/$0.50 é 6-10x mais barato que a âncora SWE;
  qualidade para coding agentic não avaliada pelo bundle. Não há evidência
  held-out; tratar como hipótese a testar, não opção pronta.
- fusion sonnet-5.5 + sidekick flash-max free: frontier reasoning a $2/$10
  com mecânica free. Modelo de custo interessante se julgamento frontier
  superar 2.1-max em tarefas específicas; sem benchmark bundle-interno.
- gemini-3.8-flash: classe de preço similar ao lightning, contexto 1M.

Nenhuma alternativa externa tem contrato de esforço/QA verificado no harness
do bundle. Adotar qualquer uma exige validação held-out primeiro (Rule 15).

#### Instrumentação pendente (fechar antes de 12/8)

1. Medir volume real: dashboard cloud ou instrumentar metrics.jsonl com
   contagem aproximada de tokens por sessão. Sem isso toda decisão de custo
   é cega.
2. Quando o preço pós-desconto do 2.1 for publicado, atualizar as âncoras
   acima e computar o custo/dia projetado por política com o volume medido.
3. O tripwire [31b] dispara o runbook; este plano é o anexo de decisão.

### Política CONDICIONAL ao modelo do parent

**Caso 1 - Parent FREE (`cost_tier: free`): subagents DEVEM ser FREE.**

Protocolo FREE-ONLY:
1. Parent (`swe-2-1-max`, Max) - tentativa inicial
2. Subagent fan-out (`swe-2-1-max` para julgamento / `swe-2-1-high` execução / `swe-2-flash-high` loops auto-corrigíveis / `swe-2-flash-medium` volume) - paralelismo
3. Parent com esforço `max` (via `Alt+T` ou `/model swe-2-1-max`) - mais raciocínio, mesmo modelo gratuito
4. Repetir com contexto mais limpo (`clear` + recarregar apenas o necessário)
5. Se todos os gratuitos falharem: **parar e reportar ao usuário** - não escalar para pago

Neste caso: **NUNCA usar `subagent_explore`**, **NUNCA usar aliases pagos não verificados**
sem verificar `data/bundle-models.json`, **NUNCA usar modelos pagos** para subagents.

**Caso 2 - Parent PAGO (usuário escolheu um modelo pago): subagents podem usar pagos.**

O usuário já optou por pagar pelo parent. Neste caso:
- `subagent_explore` (default router, possivelmente pago) é permitido se for mais barato que o parent
- `subagent_general` herda o modelo pago do parent (já está pago)
- Custom profiles com os pins canônicos (`swe-2-1-max`, `swe-2-1-high`, `swe-2-flash-high`, `swe-2-flash-medium`) continuam FREE dentro das janelas - preferir quando possível
- Para reasoning pesado, pode-se usar o mesmo modelo do parent via `subagent_general`

**Como detectar o caso**: verificar o `cost_tier` do modelo ativo no parent em `data/bundle-models.json`. Se for `free`, é Caso 1 (FREE-ONLY). Qualquer outro modelo é Caso 2.

**Regra**: quando o parent está em modelo FREE (`cost_tier: free`), **NUNCA usar
modelos pagos** para subagents. Os modelos gratuitos canônicos cobrem 100% dos casos.
Se ambos falharem, reportar ao usuário. Quando o parent está em modelo PAGO
(usuário escolheu), subagents podem usar modelos pagos.

## Inferência local e batch fora do CLI (BitNet / TPU / offloading)

O routing principal do bundle é SWE-2 via CLI. Esta seção cobre motores
complementares para custos que o CLI não deve pagar.

### Anti-pattern: túnel Cloudflare sobre GPU T4 com layer split

Hospedar um LLM de agente numa GPU T4 dividida (layer split) atrás de um
túnel Cloudflare falha estruturalmente:

- **Prefill math**: o cenário fornecido cita 30k tokens em ~92s, equivalente
  a ~326 tok/s. Não é medição local nem propriedade universal da T4. Com
  timeout de 100s, a margem seria ~8s; a documentação atual do Cloudflare
  informa **125s** de Proxy Read Timeout padrão (margem aritmética ~33s).
  HTTP 524 depende do intervalo sem resposta do origin e da configuração,
  não apenas do total de tokens ou do número de turns.
- **Layer split em T4** troca compute por latência de transferência entre
  camadas; o pior caso é exatamente o prefill longo que agentes exigem.
- **Exposição**: um túnel público serve o endpoint a qualquer cliente que o
  alcance; código proprietário do usuário transita por um path que o bundle
  não controla.

Veredito: **não usar** para agentes. Se um endpoint remoto for necessário,
mínimo é GPU que processe 30k tokens de prefill em <30s com margem, auth no
endpoint, e nunca tráfego de código sensível por túnel público.

### Held-Out TPU Batch Recipe (opcional)

Para jobs em lote de validação held-out (Rule 15), não para o loop do agente:

- Kaggle **TPU v5e-8** + `vLLM`: ~**10.300 tok/s** é um número fornecido
  no briefing, ainda não reproduzido neste bundle. A essa taxa, 30k tokens
  levariam ~2,91s de prefill, excluindo filas, compilação e decode.
- Uso restrito a **batch offline**: avaliação de perfis Laya, replay de
  manifests congelados (`eval_decisions.py`), held-out suites.
- **Nunca** enviar código proprietário sensível: só fixtures, manifests e
  corpus público/anônimo. Não é path do agente online; sem daemon, sem hook.

Entry point implementado: `extensions/ai-tools/vllm_tpu_runner.py` -
dois caminhos, ambos honestos quanto a hardware:

- `run_tpu_batch(entries, model, ...)`: batch finito sobre manifest
  congelado validado por `heldout_batch.load_manifest` (bytes verificados
  vinculados no load), usando a API offline do vLLM
  (`from vllm import LLM, SamplingParams`; `llm.generate(prompts, sp)`).
  jax/vllm importados lazy; sem TPU retorna `backend_unavailable` real,
  nunca mock.
- `serve(model, ...)`: `vllm serve` sempre bound a `127.0.0.1` em porta
  limitada (1024-65535) - o default upstream é um listener publico sem
  auth, inaceitável; `--host`, `--port`, `--api-key`, origins/methods/
  headers em `extra_flags` são rejeitados.

Não submete cloud jobs nem cria VMs TPU. Nenhum hardware TPU foi testado
neste bundle - `--check-only` é o modo seguro.

### Local CPU-first: bitnet.cpp (1.58-bit)

`microsoft/BitNet` (`bitnet.cpp`) roda LLMs ternários 1.58-bit 100% em
CPU/RAM, sem consumir VRAM. Implementado:

- `extensions/ai-tools/bitnet_adapter.py`: subprocess do `llama-cli`
  compilado com `-ngl 0` (CPU puro), contrato upstream de
  `run_inference.py`. `run()` nunca levanta exceção - binary/GGUF ausente
  retorna `backend_unavailable`; saída passa por `_clean_output` (extrai
  só a cauda após o echo `> <prompt>`, remove o footer de timing do
  llama-cli); captura em UTF-8 com `errors="replace"`; em Windows recusa
  backend `.bat`/`.cmd` (batch roda via cmd.exe mesmo com shell=False -
  só executável nativo); `extra_flags` não pode sobrepor contrato
  CPU/modelo/prompt nem buscar remoto. `suggest()` devolve
  `{"type": "suggestion"|"abstain", "authority": false}` so quando o
  `choice` parseado é um candidate id valido. `--self-test` roda checagens
  de contrato offline.
- `extensions/ai-tools/heldout_batch.py`: batch runner sobre manifest
  congelado - `load_manifest` valida tipo dos campos, split `heldout`,
  sources `public`/`synthetic`, paths sensiveis, escape de root, tamanho
  por entrada (<=8192 B), sha256 e vincula os bytes verificados na entrada
  (`_data`); arquivo adulterado após o load não executa sob hash stale.
  Limites: `MAX_ENTRIES=1024`, `max_jobs=64`, manifest <=4 MiB. CLI exige
  `--binary` + `--model` reais. Records deterministicos (sha256 de
  input/output, sem timestamps). Nunca importado por hooks.
- Runtime caches ficam FORA do repo, em
  `C:/Users/leand/AppData/Local/devin-cache/egm-runtime-install/`
  (binary + GGUF) e `.../openui-browser/`. O antigo
  `.devin/scratch/egm-runtime-install/smoke.json` é histórico superseded.
- Evidência real: `devin-cache/egm-runtime-install/cli_proof2.json` - run
  nativo real do llama-cli retornou `ok: true` com output limpo, mas a
  completion estava semanticamente errada: o pipeline executa, a
  qualidade do modelo NÃO está estabelecida.

Candidato como motor local para `laya-tools` / decisões tipadas leves quando
o snapshot dedicado não estiver disponível (mantém o contrato
`suggestion`/`abstain` inalterado). Avaliação pendente: latência e qualidade
de decisão tipada vs snapshot Laya atual, medidos em held-out (G5) antes de
qualquer adoção. Fora do caminho crítico: hooks stdlib-only não podem
depender dele. Nenhuma adoção está feita: o adapter existe, nenhum perfil
Laya o consome ainda.

### Lookup / Expert Offloading (VRAM + System RAM)

Padrão para modelos grandes em hardware limitado: hot path (atenção, experts
ativos) em VRAM, pesos frios (experts inativos, embeddings de lookup) em
system RAM. Implementado: `extensions/ai-tools/offload_plan.py`
(`build_argv`), só flags reais verificadas contra upstream:

- `bitnet.cpp`: retorna `["-ngl", "0"]`; flags de expert offloading são
  rejeitadas (b1.58 é denso, sem MoE).
- `llama.cpp`: `-ngl N`, `--cpu-moe`, `--n-cpu-moe N`,
  `--override-tensor "regex=BUFFER"` (buffers `CPU`/`CUDA0..3`). Flags MoE
  exigem `model_is_moe=True`; `--cpu-moe` e `--n-cpu-moe` são mutuamente
  exclusivos.

É um construtor de argv, não um executor; nenhum kernel de offload foi
medido neste hardware. A métrica que decide adoção é prefill/decode real no
hardware do usuário, não o marketing do backend.

### AMD MoE: Avalon (avaliado, não adotado)

Fork MIT de `llama.cpp` (base Boone-llama.cpp + compressão e-llama.cpp +
ideias do strata), tuned para **um único modelo**: Qwen3-80B flash-next
(MoE ~125B ativos + 51B lookup; 48x512 experts, 480 ativos/token,
~1GB de pesos de experts tocados por token). Alvo: RX 7900XT/XTX +
Linux + >=32GB RAM.

- **Mecanismo** (documentado pelo autor, não medido aqui): todo byte
  livre de VRAM vira expert cache (buffers de compute emprestados entre
  fases, espaço não usado do KV cache, reserva fixa de 400MB); GPU
  computa experts em cache enquanto CPU resolve misses de RAM em
  paralelo; draft head MoE-ciente ~1.5GB compartilha o cache em vez de
  competir por VRAM e corta o vocabulário para os 65k tokens mais
  comuns.
- **Claims do autor**: 91 t/s num 7900XT usado vs ~62 t/s do strata
  0.1.43 na mesma máquina; arquivo 88GB (13% maior que o ISTA strata)
  com perplexity menor (1.443 vs 1.469 EN, 1.331 vs 1.338 code).
  Decomposição honesta: 1.27x cache+paralelismo x 1.15x drafting.
- **Caveats**: a comparação mistura engine E arquivo de modelo (não
  isola); ganho é específico desta carta/modelo -- em R9700 e Nvidia
  empata com strata; sem backend Windows/Vulkan genérico; projeto de
  um dev só, bugs early-stage corrigidos rápido (hang 2-GPU, contagem
  tripla do arquivo de experts).
- **Veredito**: não adotado -- não roda Windows, modelo único, fork
  1-dev. Registrado como referência de mecanismo: se `offload_plan`
  evoluir para MoE expert-cache (hoje emite só flags `-ngl`/`--cpu-moe`),
  estas são as ideias a verificar.

#### Checklist de leitura de benchmark (fonte: análise do vídeo)

Antes de aceitar qualquer headline de speedup (Rule 12/15):

1. Versão exata de cada engine testada?
2. Arquivos de modelo idênticos ou diferentes (engine + arquivo misturam)?
3. Hardware exato -- GPU, placa-mãe (PCIe gen), RAM (canais/bandwidth)?
4. Quem é o dono do hardware onde cada engine foi tunada?

### Local audio: LFM3 family (avaliado, não adotado)

`liquid-ai/LFM3` (open weights): família 1.7B-2B -- texto (`LFM3 1.7B`),
visão (`LFMVL 2B`), audio bidirecional (`LFM3 Audio 2B`: ouve, transcreve,
fala), omni (`LFM Omni 2B`), decisão (`D1 Omni 2B`). Formatos: FP8, NVFP4,
MLX, ONNX.

- **LFM3 Audio 2B** é o único candidato relevante ao bundle:
  speech-in/speech-out + STT + TTS num modelo só, streaming de voz com
  baixa latência, pt-BR suportado. Dois modos observados: streaming
  (responde rápido, pt sai com sotaque EN) vs sequencial (resposta pt
  correta, latência maior e escolha de voz/idioma explícita).
- **Limitações confirmadas em demo** (não medidas aqui): 2B se confunde
  em consultas complexas (LLM -> "lentes/molduras"), às vezes repete a
  pergunta, confiabilidade insuficiente para tool-calling sensível.
- **Licença**: LFM Open License -- uso comercial permitido até US$10M/ano
  de receita; NÃO é MIT/Apache. Checar threshold antes de distribuir.
- **Candidato a backend** para `extensions/voicebox/` (wrapper HTTP já
  existe, backend-swappable) e alternativa unificada a
  `extensions/asr/` (whisper.cpp segue mais leve para STT puro).
  Adoção exige runner local (llama.cpp-style/MLX/ONNX) + medição de
  latência e WER pt-BR em held-out -- nenhuma implementada.

## Context budget (parent model)

```
System prompt + tool defs    ~???? tok (Devin runtime, não mensurável aqui)
AGENTS.md                    ~???? tok (medir com context-budget.py)
SKILL-TIERS.md (se lido)     ~???? tok
Skills invocadas (1-3)       ~1000-9700 tok
MCP tool defs (configured)   ~???? tok (medir com mcp-governance)
─────────────────────────────────────────────
Disponível para trabalho     consulte `context_window` em `data/bundle-models.json`
```

> Nota: este arquivo (MODEL-GUIDE.md) é leitura opcional - não carrega automaticamente.

## Revisão de lineup (cadência)

`data/bundle-models.json` é uma tabela estática; eval #425 (Dropstone)
mostrou o valor de tratar slots de modelo como lineup revisável. Cadência:

- **Trimestral** (ou quando `devin models list` mostrar nova variante):
  revisar cada papel (parent, advisor, subagents) contra as variantes
  disponíveis; registrar promoções/rebaixamentos neste arquivo.
- Slots são positions, não modelos fixos - uma variante pode ser
  promovida a Max e outra rebaixada a Medium sem mudar o contrato.
- Segurança permanece **fora** do modelo (hooks.v1.json); nunca mover
  guardrails para dentro de prompts - lição registrada do eval #425.

## Verificação de fontes (Rule 12)

Especificações de modelos devem ser verificadas contra
`data/bundle-models.json`, `devin models list` e os sites dos providers.

| Citação | Status | URL primária |
|---|---|---|
| arXiv:2307.03172 (Lost in the Middle) | Verificado | aclanthology.org/2024.tacl-1.9 |
| arXiv:2606.22528v2 (Governance Decay) | Verificado | arxiv.org/abs/2606.22528v2 |
| arXiv:2607.13083 (Phantom Guardrails) | Verificado | arxiv.org/html/2607.13083 |
| arXiv:2606.30317 (MCP Patterns) | Verificado | arxiv.org/html/2606.30317 |
| arXiv:2607.25152 (Progress Mirage) | Verificado | arxiv.org/abs/2607.25152v1 |
| ICLR 2026 Workshop (Reward Hacking) | Verificado | iclr.cc/virtual/2026/10018648 |
| arXiv:2605.10039 (Instruction Adherence) | Verificado | arxiv.org/abs/2605.10039 |
| arXiv:2605.21384 (SpecBench) | Verificado | arxiv.org/abs/2605.21384 |
| arXiv:2603.15473 (ALTK) | Verificado | arxiv.org/abs/2603.15473 |
| arXiv:2607.07405 (Reason Less, Verify More) | Verificado | arxiv.org/abs/2607.07405 |
| arXiv:2605.09998 (Continual Harness) | Verificado | arxiv.org/abs/2605.09998 |
| arXiv:2607.17641 (VRR-Stop) | Verificado | arxiv.org/abs/2607.17641 |
| arXiv:2607.28802 (Model or Harness?) | Verificado | arxiv.org/abs/2607.28802 |
| arXiv:2512.24601 (Recursive Language Models) | Verificado | arxiv.org/abs/2512.24601 |
| arXiv:2602.03786 (AOrchestra) | Verificado | arxiv.org/abs/2602.03786 |
| arXiv:2603.02615 (RLM depth reproduction) | Verificado | arxiv.org/abs/2603.02615 |
| arXiv:2606.20629 (AgentCARD) | Verificado | arxiv.org/abs/2606.20629 |
| arXiv:2608.03535 (CodeAssay) | Verificado | arxiv.org/abs/2608.03535 |
| arXiv:2605.20251 (ProcCtrlBench) | Verificado | arxiv.org/abs/2605.20251 |
| arXiv:2607.20972 (Delivery, Not Storage) | Verificado | arxiv.org/abs/2607.20972 |
| arXiv:2608.15008 (Harness the Memory) | Verificado | arxiv.org/abs/2608.15008 |
| `swe-2-*` variantes e custo | Verificado | `devin models list` (262K, Free) |
| microsoft/BitNet (bitnet.cpp) | Repo primário | github.com/microsoft/BitNet |
| Cloudflare Proxy Read Timeout / 524 | Verificado: padrão 125s | https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-5xx-errors/error-524/ |
| Kaggle TPU v5e-8 + vLLM ~10.3k tok/s prefill | Fonte secundária (vídeo benchmark) | medir localmente antes de adoção |
