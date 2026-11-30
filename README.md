# devin-bundle

[![CI](https://github.com/Leostruka/devin-bundle/actions/workflows/ci.yml/badge.svg)](https://github.com/Leostruka/devin-bundle/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Skills](https://img.shields.io/badge/skills-195-blue.svg)](#2-skills)
[![Rules](https://img.shields.io/badge/rules-21-green.svg)](#1-regras-globais)
[![Version](https://img.shields.io/badge/version-3.24.1-orange.svg)](CHANGELOG.md)
[![Atlas](https://img.shields.io/badge/atlas-github%20pages-33ff66.svg)](https://leostruka.github.io/devin-bundle/)

Ecossistema versionado para o Devin CLI. O bundle sincroniza entre máquinas as regras, skills, perfis de subagentes, hooks, scripts, configuração e metadados que governam todo o ciclo de trabalho: da ideia ao planejamento, implementação, revisão, memória e entrega.

## Quick start (English)

```powershell
git clone https://github.com/Leostruka/devin-bundle.git
cd devin-bundle
.\install.ps1 -DryRun    # preview what would change
.\install.ps1            # fresh install (merges and skips existing config)
```

Linux, macOS or WSL: use `./install.sh --dry-run` then `./install.sh`.

Foreign agents (Claude Code, Codex, OpenCode, Cline, Copilot +15) can
also consume individual skills via the open skills spec:

```bash
npx skills add Leostruka/devin-bundle              # all skills
npx skills add Leostruka/devin-bundle --skill leo  # one skill
```

Use `-Force` / `--force` only to overwrite an existing Devin CLI setup,
preferably together with `--backup` (`.\install.ps1 -Force -Backup` /
`./install.sh --force --backup`). Force bypasses the merge-and-skip
safety that protects your live `config.json` and `mcp_config.json`.

## Início rápido

```powershell
git clone https://github.com/Leostruka/devin-bundle.git
cd devin-bundle
.\install.ps1 -DryRun    # pré-visualiza as mudanças
.\install.ps1            # instalação nova (mescla e preserva config existente)
```

Linux, macOS ou WSL: `./install.sh --dry-run` e depois `./install.sh`.

> Use `-Force` / `--force` apenas para sobrescrever uma instalação
> existente, de preferência com `--backup`. O modo force desativa a
> proteção de merge-and-skip sobre a configuração viva.

> O instalador renderiza os hooks globais a partir de `hooks.v1.json` (fonte única) para o `$DEVIN_HOME` real via `scripts/render-user-hooks.py`; os hooks apontam automaticamente para o diretório `scripts/` instalado.

Depois da instalação, abra o Devin CLI no repositório em que deseja trabalhar. O runtime carregará as regras globais, descobrirá as skills conforme a tarefa e executará os hooks automaticamente.

## Pré-requisitos

| Requisito | Finalidade | Verificação |
|---|---|---|
| [Devin CLI](https://devin.ai) | Runtime do agente | `devin --version` |
| Python 3.8+ | Hooks, auditoria e testes | `python --version` |
| Git | Versionamento, branches e worktrees | `git --version` |
| Windows, Linux, macOS ou WSL | Ambiente suportado | — |

A versão validada do Devin CLI é `3000.15.14`. Consulte [.devin/docs/DEVIN-CLI-COMPATIBILITY.md](.devin/docs/DEVIN-CLI-COMPATIBILITY.md).

## Como o ecossistema funciona

O repositório é a **fonte versionada e distribuível**. A instalação copia ou mescla seus recursos na **configuração viva** do Devin CLI. Durante uma sessão, cada camada tem uma responsabilidade diferente:

### Postura padrão: engenharia de software, não taxonomia

O bundle oferece orquestração multi-agente, loops de refinamento, folding de
contexto e spec-driven development — mas esses são **ferramentas para nichos
específicos**, não o caminho padrão. O caminho padrão é um agente capaz com
testes, revisão e memória de projeto. A orquestração pesada só se paga em
trabalho genuinamente paralelo e independente; a spec pesada só se paga em
times grandes e assíncronos; o folding só se paga quando o contexto realmente
excede a janela.

Esta postura é alinhada com a tese de Fabio Akita ("Hot take: Harness, Loop
Engineering, Graph Engineering são Bullshit", 2026-08-18,
<https://akitaonrails.github.io/2026/08/18/hot-take-harness-loop-engineering-graph-engineering-sao-bullshit/>)
e verificada contra fontes primárias:

| Alegação | Fonte primária | Status |
|---|---|---|
| Cadeia de 10 agentes a 90% cada acerta ~35% (0.9^10) | Matemática | 0.3487 |
| "Actions carry implicit decisions"; não construir multi-agentes | Cognition, 2025-06-12 | Verificado |
| Multi-agentente usa ~15x mais tokens; 80% da variância vem de tokens; coding é domínio ruim | Anthropic, 2025-06-13 | Verificado |
| 68% de 86 agentes em produção executam ≤10 passos antes de intervenção humana | arXiv:2512.04123 (ICML 2026 oral) | Verificado |
| SDD no anel "Assess"; "relearning a bitter lesson — handcrafting detailed rules for AI doesn't scale" | Thoughtworks Radar, Nov 2025 | Verificado |
| 40% dos projetos de AI agêntica cancelados até 2027; "agent washing"; ~130 de milhares de vendors reais | Gartner, 2025-06-25 | Verificado |

Os números de benchmark próprios do Akita (MiniMax M3 24→91, Fable 5 96 pts,
Grok 4.6 5x mais barato) são autorrelatados e não independentemente
verificáveis — registrados como tal.

As skills de orquestração (`self-improvement`, `dispatching-parallel-agents`),
folding (`context-hygiene`) e spec (`planning`) trazem caveats
explícitos dessa postura em seus respectivos `SKILL.md`.

```mermaid
flowchart TD
    U[Pedido do usuário] --> R[AGENTS.md<br/>regras sempre ativas]
    R --> D[Descoberta de skills]
    D --> W[Workflow especializado]
    W --> T[Ferramentas e MCP]
    W --> A[Subagentes especializados]
    T --> H[Hooks de ciclo de vida<br/>8 events]
    A --> H
    H --> V[Verificação e evidências]
    V --> M[Memória e artefatos do projeto]
    V --> O[Resposta, commit ou entrega]

    B[Bundle versionado] -->|install| L[Configuração viva]
    L -->|export com secrets mascarados| B
```

1. **O usuário descreve o resultado desejado.**
2. **As regras globais delimitam o comportamento.** Elas exigem descoberta de skills, execução objetiva, uso de ferramentas para verificar fatos, planejamento proporcional e evidência antes da conclusão.
3. **Uma ou mais skills definem o processo.** Skills não ficam todas no contexto: são carregadas somente quando o gatilho da tarefa corresponde.
4. **O agente usa ferramentas diretamente ou delega trabalho independente.** Perfis customizados separam arquitetura, pesquisa, implementação, debugging e revisão.
5. **Hooks inspecionam o ciclo automaticamente.** Eles validam argumentos, bloqueiam operações perigosas, detectam assinaturas de IA, protegem pushes, monitoram pressão de contexto e recuperam memória relevante.
6. **A conclusão depende de verificação real.** Audit, testes, lint, build ou checks específicos precisam ser executados antes de qualquer declaração de sucesso.
7. **Conhecimento durável pode ser registrado.** Decisões, regras de negócio e abordagens fracassadas podem virar memória auditável em `.devin/memory/`, sempre com aprovação do usuário.
8. **Install e export fecham o ciclo entre máquinas.** O install leva o bundle ao runtime; o export traz a configuração viva de volta ao Git, mascarando segredos por padrão.

## Camadas do ecossistema

### 1. Regras globais

`AGENTS.md` (~11KB) é carregado em toda sessão e contém 20 entradas de regra - formuladas principalmente como restrições e complementadas por procedimentos verificáveis. As regras centrais determinam que o agente:

- descubra e invoque skills antes de ações não triviais;
- execute pedidos claros sem reformular ou oferecer opinião não solicitada;
- responda de forma telegráfica;
- use `read`, `exec`, `grep`, glob ou ferramentas equivalentes em vez de deduzir o estado real;
- planeje tarefas com três ou mais etapas;
- não declare conclusão sem checks recentes;
- não faça push sem estado verde;
- não exponha segredos nem adicione assinaturas de IA;
- mantenha o contexto enxuto e preserve constraints após compactação;
- valide melhorias contra testes held-out para evitar ganhos ilusórios.

O arquivo de projeto `.devin/global_rules.md` complementa as regras globais para este repositório. Regras específicas de um projeto consumidor devem ficar em sua própria pasta `.devin/`.

### 2. Skills

As 195 skills são workflows invocáveis em `skills/<nome>/SKILL.md`. O `manifest.json` mantém nome, origem e finalidade, enquanto o diretório em disco é a fonte descoberta pelo exportador.

As skills são carregadas sob demanda. A forma recomendada de escolher é:

1. invocar `skill-discovery` no início;
2. usar `ask-bundle` quando o fluxo completo estiver incerto;
3. usar `skill-discovery` quando nenhuma skill conhecida corresponder;
4. consultar [.devin/docs/SKILL-TIERS.md](.devin/docs/SKILL-TIERS.md) para descoberta por domínio e custo de contexto;
5. carregar apenas as 1–3 skills necessárias para a tarefa.

Principais grupos:

| Grupo | Skills principais | Uso |
|---|---|---|
| Ideação e decisão | `grilling`, `planning`, `prototype`, `research` | Tornar uma ideia precisa antes de construir |
| Planejamento | `planning`, `execution`, `adaptive-agenda-calendar-routine-engine` | Gerar PRD, tickets verticais, plano detalhado ou agenda temporal |
| Implementação | `execution`, `testing`, `architecture` | Construir comportamento test-first em módulos profundos |
| Execução autônoma | `execution`, `gates` | Trabalhar sem supervisão contínua com gates verificáveis |
| Qualidade | `code-review`, `testing`, `gates` | Revisar spec, padrões, testes e evidências |
| Diagnóstico | `debugging` | Reproduzir, localizar causa raiz e corrigir regressões |
| Arquitetura | `architecture` | Aprofundar módulos e reduzir dependências rasas |
| Pesquisa e varredura | `research`, `scan`, `context7`, `ai-coding-dictionary` | Investigar com fontes ou varrer o codebase por objetivo |
| Contexto e memória | `context-hygiene`, `memory-management`, `handoff` | Controlar contexto e preservar conhecimento útil |
| Git e entrega | `git-github-adaptive-engineering`, `git-workflows`, `gh`, `code-review`, `finishing-a-development-branch`, `deploy` | Isolar, revisar, integrar e publicar trabalho |
| Infra e especialidades | `security`, `a11y-audit`, `api-spec`, `database`, `e2e-testing`, `i18n`, `docker`, `performance`, `observability-quality` | Aplicar processos especializados |
| Extensão do harness | `project-bootstrap`, `devin-config`, `self-improvement` | Configurar e evoluir o ecossistema |
| Desktop e dados | `computer-use`, `system-control`, `data-analyst`, `ai-tools`, `brag` | GUI/terminal/browser, análise de dados, ML local, vídeo de lançamento |

### 3. Perfis de subagentes

O parent coordena o trabalho e pode delegar subtarefas independentes. Cada subagente recebe contexto próprio, evitando poluir a janela principal.

| Perfil | Responsabilidade | Escrita |
|---|---|---|
| `architect` | Decisões arquiteturais e trade-offs | Não |
| `researcher` | Reconhecimento de codebase e fontes externas | Não |
| `debugger` | Reprodução e análise sistemática de falhas | Execução controlada |
| `implementer` | Código, testes e verificação de uma tarefa delimitada | Sim |
| `reviewer` | Revisão independente de Standards e Spec | Não |
| `qa-ci` | Verificacao independente de testes, build e lint | Execucao controlada |
| `subagent_explore` | Exploração built-in | Não |
| `subagent_general` | Trabalho geral built-in | Sim |

Com o parent gratuito em `swe-2-1-max`, prefira o perfil customizado `researcher`: `subagent_explore` pode resolver para um modelo pago no router padrão. Use `subagent_general` quando a subtarefa realmente precisar herdar o modelo e as ferramentas gerais do parent.

O bundle roteia por **nível de esforço SWE-2.1** mais a **fast lane Flash**: `swe-2-1-max` (parent default, julgamento, exploração profunda, auditoria), `swe-2-1-high` (execução multi-arquivo), `swe-2-flash-high` (loops bounded auto-corrigíveis, ~200 tok/s) e `swe-2-flash-medium` (volume mecânico, free permanente). Os vinte e um perfis customizados estão em `agents/` com pin nesses ids. O parent usa `swe-2-1-max` (migrado 2026-11-25; SWE-2.1 é estritamente dominante sobre SWE-2 a mesma velocidade e custo). Janelas free: SWE-2.1 até 2026-12-08, flash high/max até 2026-12-04 18:00 UTC, e só `swe-2-flash-medium` permanece free depois. Consulte [.devin/docs/MODEL-GUIDE.md](.devin/docs/MODEL-GUIDE.md).

### 4. Ferramentas e MCP

O agente opera arquivos, shell, busca, notebooks, browser, subagentes, tarefas e integrações por ferramentas estruturadas. `validate-tool-args.py` valida as chamadas não triviais antes da execução.

O MCP configurado é `atlassian`, usado para Jira e Confluence quando autenticado. Antes de chamar um MCP, o agente lista os servidores e ferramentas disponíveis; definições MCP desnecessárias devem permanecer desabilitadas para não consumir contexto. O mapa completo está em [.devin/docs/TOOLS-MAP.md](.devin/docs/TOOLS-MAP.md).

### 5. Hooks

Os hooks são controles determinísticos ao redor do modelo. Eles recebem JSON pelo `stdin`; hooks bloqueadores retornam exit code `2` com `decision: block` e o motivo.

| Evento | Função no ecossistema |
|---|---|
| `SessionStart` | Limpa markers antigos e informa o orçamento de contexto |
| `UserPromptSubmit` | Reinjeta constraints, aplica o self-check comportamental e busca memórias por cues |
| `PreToolUse` | Valida argumentos e bloqueia operações destrutivas, assinaturas de IA, Mermaid inválido e push sem green |
| `PostToolUse` | Detecta erro silencioso, mede pressão de contexto e recupera memória relacionada ao comando ou arquivo |
| `PostCompaction` | Registra constraints que precisam ser reinjetadas após compactação |
| `Stop` | Verifica assinatura, revisão de refinement e estado da memória |
| `SessionEnd` | Salva artefatos e registra o estado da memória |
| `PermissionRequest` | Evento suportado, atualmente sem handler ativo |

Há 67 scripts Python em `scripts/`: 16 entry points de hooks (6 consolidados que executam módulos de check in-process via `_hookrun`, 10 diretos), mais utilitários (`render-user-hooks.py`, `validate-*`, `spec-consistency.py`, `audit.py` auxiliares) e 1 helper JavaScript para Mermaid.

### 6. Configuração e distribuição

| Artefato | Responsabilidade |
|---|---|
| `config.json` | Modelo, UI, comportamento do shell; hooks globais são renderizados no install |
| `hooks.v1.json` | Fonte única de hooks; também template para `.devin/` no escopo do projeto |
| `mcp_config.json` | Servidores MCP distribuíveis |
| `credentials.toml` | Arquivo local opcional gerado pelo export; mascarado por padrão e não versionado |
| `manifest.json` | Inventário e metadados das skills |
| `install.ps1` / `install.sh` | Bundle → configuração viva |
| `export.ps1` / `export.sh` | Configuração viva → bundle |
| `audit.py` | Consistência estrutural, segurança e sincronização |

### 7. Extensões

Ferramentas locais em `extensions/`, invocadas pelas skills homônimas:

| Extensão | O que faz |
|---|---|
| [`devin-memory`](extensions/devin-memory/README.md) | Memória local global e por projeto, com busca manual e união de acervos sob aprovação |
| `computer-use` | Automação de GUI (screenshot, mouse, teclado, hints UIA), leitura/controle de terminais (WT/conhost/mintty) e browser via CDP/BiDi |
| `system-control` | Controle autorizado do OS (processos, serviços, exec one-shot, sessões, eventos, cópias verificadas) — APIs de sistema em vez de GUI |
| `ai-tools` | Ferramentas ML locais offline-first (abliteration PoC), JSON stdout |
| `media-tools` | Utilitários de mídia |
| `diagram-tools` | Render PlantUML serverless (Deflate + Base64 modificado → API pública), sem Java |
| `laya-tools` | CLI sobre o motor de decisão `laya` (triage/guardrails/moderation, typed questions, JSON stdout) |
| `scrape-tools` | Scraping/parse de HTML (parser offline, Fetcher com TLS impersonation, tier browser opt-in), JSON stdout |
| `rust-core` | Extensão híbrida PyO3 (`fast_math.pyd`) — build no install |
| `asr` | Transcrição local (yt-dlp fetch + whisper.cpp) — usada no pipeline de reels |
| `agent-reach` | Wrapper do agent-reach CLI (pesquisa credential-free: YouTube, RSS, web) |
| `voicebox` | Wrapper do backend TTS jamiepine/voicebox |
| `remotion-render` | Render Remotion com plan_check do scene-plan v2 |
| `stock-footage` | Fetcher Pexels + Pixabay para b-roll |
| `hyperframes` | Wrapper do CLI de animação HTML hyperframes |
| `ppisp-prep` | Preparação de frames/calibração de câmera para pipelines 3D/visão |
| `image-forensics` | Proveniência de imagem: EXIF/XMP/C2PA |
| `mesh-utils` | Inspect/convert/clean de meshes e cenas 3D |
| `offsec-tools` | Dispatcher seguro de ferramentas offsec open-source |
| `rea-ops` | Wrapper do CLI de reverse-engineering morluto/rea |
| `rz-ops` | Wrapper estruturado da toolchain rizin |
| `api-bridge` | API OpenAI-compatible local sobre o devin CLI (serve loopback/LAN com token) |
| `busybar` | Busy Bar como superfície física de controle (eventos do device → ações focus/agent) |
| `blender-operator` | exec server dentro do Blender |
| `comfyui-operator` | Cliente HTTP stdlib para ComfyUI local (gen 3D/imagem) |
| `code-graph` | Índice estrutural SQLite FTS5 (símbolos/refs/outline/incremental), fallback rg/glob |
| `harness-tree` | Árvore de componentes do harness (c1..c8 via SurfaceSpec): snapshot/diff/apply/validate + runs namespaced em `.devin/runs/` |
| `design-intelligence` | Motor BM25 local (stdlib) sobre corpus de design: 34 domínios CSV + 22 stacks + frontend-rules vercel; search.py auto-detect, design_system.py fan-out MASTER.md/pages, validate_csv.py |
| `laya-compactor` | CLI de pruning de transcript dirigido pelo laya |
| `ppisp-prep` | Pré-check fotométrico barato em sets de imagem |
| `gcal` | Google Calendar free/busy + roteiro planner + event write (`add`/`apply` gated by `--confirm`, dedicated `AGdevin` calendar find-or-create, needs `calendar.events` scope) + `--ics` dev mode (OAuth refresh via urllib, sem deps) |

### 8. Atlas público (GitHub Pages)

<https://leostruka.github.io/devin-bundle/> - atlas gerado de `site/build.py`
a cada push na `main` que toca os inputs (skills, agents, hooks, ADRs, docs,
manifest, changelog, issues). Terminal CRT navegável:

- `~/skills` `~/agents` `~/hooks` `~/scripts` `~/adr` `~/docs` `~/changelog` renderizados das fontes do repo;
- `~/issues` board: 144 issues de `.devin/scratch/*/issues/` agrupadas por ledger com status resolvido/aberto;
- REPL real no footer: `cd ls cat open grep doctor install version history`, Tab-completion, `Ctrl+K`/`/` paleta.

## Fluxo operacional completo

### Preparação única de um projeto

Em um projeto ainda não preparado:

1. abra o Devin CLI na raiz;
2. peça para executar `project-bootstrap` (modo setup) para a configuração geral ou `project-bootstrap` (modo eng-skills) para o fluxo de engenharia baseado em spec, tickets e triagem;
3. revise os arquivos criados em `.devin/`;
4. execute os checks de baseline do projeto;
5. versione apenas configuração não sensível.

### Fluxo principal: ideia → entrega

```mermaid
flowchart LR
    I[Ideia] --> G[grilling]
    G --> P[planning: Spec]
    P --> Q[planning: Tickets]
    Q --> E[execution + testing]
    E --> C[code-review]
    C --> V[gates]
    V --> F[finishing-a-development-branch / PR / deploy]
```

#### 1. Alinhar a ideia com `grilling`

`grilling` entrevista o usuário em rodadas de frontier. Cada pergunta deve ser assertiva e incluir uma recomendação do agente, reduzindo turnos vazios. Ao final, produz um **shared design concept** estruturado como PRD. Em repositórios, o modo With-docs preserva contexto em `.devin/CONTEXT.md` e decisões em `.devin/adr/`; fora de um repositório, use o modo Stateless.

Use quando o resultado ainda contém decisões. Para alterações pequenas e óbvias, `execution` pode autorizar ir diretamente à implementação.

#### 2. Produzir o PRD com `planning` Spec

O PRD é um **destination document**, não um resumo descartável. Ele registra:

- problema e solução do ponto de vista do usuário;
- histórias de usuário;
- módulos e interfaces propostos;
- contratos, schema e APIs afetados;
- decisões de teste;
- ativos vivos e ativos prototype/disposable;
- escopo excluído.

#### 3. Dividir em tickets verticais

O modo Tickets gera **tracer bullets**: cada ticket entrega um caminho estreito, completo e demonstrável através das camadas necessárias. Não dividir horizontalmente em “schema”, “API” e “UI” quando o comportamento puder ser entregue como uma fatia end-to-end.

Cada ticket declara `Blocked by:`. Isso forma um DAG; qualquer ticket aberto cujos blockers estejam resolvidos pertence à frontier e pode ser executado. Para tracker local, os arquivos ficam em `.devin/scratch/<feature>/issues/*.md`.

Para um trabalho focado de uma sessão, a alternativa é `planning` → `execution`, com passos pequenos e checkpoints explícitos.

#### 4. Implementar com TDD

`execution` usa `testing` para cada comportamento:

1. **RED** — escrever primeiro um teste que representa comportamento ausente;
2. **verify RED** — executar e confirmar que falha pelo motivo correto;
3. **GREEN** — escrever a implementação mínima;
4. **verify GREEN** — executar e confirmar que o teste passa;
5. **REFLECT** — verificar se uma implementação errada, hardcoded ou tautológica passaria;
6. **REFACTOR** — melhorar o design somente com a suíte verde.

O feedback loop do projeto — testes, typecheck, lint ou build — define o teto de qualidade. Não escrever testes apenas depois da implementação e chamá-lo de TDD.

#### 5. Revisar com Push/Pull

`code-review` executa dois eixos independentes:

- **Spec:** o diff entrega o comportamento e os critérios aprovados?
- **Standards:** o diff respeita regras, arquitetura, segurança, testes e convenções?

Padrões **push** são colocados explicitamente no contexto do reviewer: spec, critérios e regras locais que precisam ser julgados. Padrões **pull** são responsabilidades que o implementer deve buscar e aplicar, como `testing`, convenções do projeto e verification; o reviewer faz spot-check sem duplicar todo esse contexto. `code-review` usa a mesma distinção para decidir se o feedback revela ausência no prompt/review ou falha do implementer em consultar um padrão existente.

O Sand Castle é apenas um modelo mental para planner → implementers → merger/reviewer; o bundle não instala a biblioteca nem exige Docker.

#### 6. Verificar e finalizar

Antes de concluir:

1. executar os checks diretamente relacionados;
2. executar a suíte mais ampla apropriada;
3. revisar o diff e o status do Git;
4. confirmar que não há segredos, artefatos descartáveis ou assinaturas de IA;
5. usar `gates`;
6. usar `finishing-a-development-branch` para escolher merge, PR ou manutenção da branch;
7. usar `gh`/`code-review` para GitHub e `deploy` apenas quando a publicação for solicitada.

### Fluxo autônomo: `execution`

Use quando tickets locais já estão aprovados e o agente deve trabalhar sem direção a cada etapa.

Pré-condições:

- issues em `.devin/scratch/<feature>/issues/*.md`;
- spec em `.devin/scratch/<feature>/spec.md`;
- status e `Blocked by:` preenchidos;
- worktree isolado e ignorado;
- baseline verde;
- autorização explícita para trabalho autônomo.

O loop:

1. lê spec e issues;
2. constrói o DAG;
3. escolhe o issue ready com menor número;
4. marca como claimed;
5. executa TDD e checks;
6. registra a resposta e marca resolved;
7. recalcula a frontier;
8. termina quando tudo está resolvido ou quando encontra blocker, decisão humana, baseline vermelho ou operação proibida.

O loop não faz push sem autorização e não trabalha diretamente em `main`/`master`. Ao terminar, use `finishing-a-development-branch`.

### Fluxos de entrada alternativos

| Situação | Entrada correta | Próximo passo |
|---|---|---|
| Bug difícil ou intermitente | `debugging` | Reproduzir → causa raiz → teste de regressão → TDD |
| CI falhando | `debugging` | Isolar job/ambiente → corrigir → verificar |
| Issues externos brutos | `intake` | Transformar em issue agent-ready → `execution` |
| Projeto grande e nebuloso | `planning` | Resolver decision tickets → PRD → tickets |
| Dúvida que precisa de código executável | `prototype` | Preservar aprendizado → voltar ao PRD |
| Pergunta factual extensa | `research` | Gerar evidência citada → alimentar decisão |
| Informação depende de outra pessoa | `planning` Questionnaire | Coletar respostas → Spec/Grilling |
| Conflito Git em andamento | `git-workflows` | Resolver por intenção → verificar operação |

## Arquitetura: módulos profundos

O ecossistema segue a heurística de John Ousterhout: um módulo deve esconder muita complexidade atrás de uma interface pequena. `architecture` procura módulos rasos, pass-throughs, fan-out de dependências, wrappers sem abstração e contratos espalhados, e ajuda a redesenhar a seam escolhida.

Uso recomendado:

1. executar `architecture` para encontrar oportunidades;
2. selecionar uma oportunidade com evidência;
3. usar `grilling` para delimitar o resultado;
4. declarar módulo e interface no PRD;
5. refatorar por fatias verificáveis;
6. testar pela interface pública do módulo profundo, não pelos wrappers rasos removidos.

## Memória e contexto

### Contexto da sessão

A janela contém prompt do sistema, ferramentas, regras, skills invocadas, conversa, leituras e respostas. Mais contexto não significa melhor recuperação: informação no meio pode perder prioridade.

- **Smart zone:** região em que o modelo ainda raciocina com boa precisão. O hook `context-budget.py` usa 100 mil tokens como limiar operacional conservador e o fluxo `ask-bundle` trata aproximadamente 150 mil como limite superior conceitual para modelos modernos.
- **Continue:** preferível quando a fase ainda depende das fontes já carregadas.
- **Clear:** padrão quando a tarefa ou fase mudou e o contexto anterior não é necessário.
- **Compact:** usar somente quando a continuidade é necessária e não existe um artefato melhor; compactações repetidas acumulam perda e “sedimentação”.
- **Handoff:** usar para mover trabalho a outra sessão, diretório, harness ou pessoa.
- **Subagent:** usar para trabalho independente que merece uma janela própria.
- **Context folding:** usar para documentos muito grandes, particionando e recuperando por arquivos em vez de despejar tudo na conversa.

### Memória entre sessões

`memory-management` registra conhecimento durável como Markdown auditável em `.devin/memory/`:

1. o agente identifica algo reutilizável;
2. propõe texto e caminho;
3. o usuário aprova;
4. a nota é escrita com fontes e `cues:`;
5. o MOC é atualizado;
6. hooks recuperam a nota quando um comando, símbolo, path ou palavra-chave correspondente aparece.

Não guardar segredos, não capturar tudo automaticamente e não usar um único arquivo gigante. Preferências permanentes pertencem a rules; processos recorrentes pertencem a skills; decisões arquiteturais pertencem a ADRs.

## Segurança e verificação

O bundle combina governança textual e gates determinísticos:

- `destructive-gate.py` bloqueia padrões de comandos destrutivos;
- `check-ai-signature.py` bloqueia assinaturas em commits e arquivos;
- `check-push-green.py` exige checks verdes antes de push;
- `validate-tool-args.py` rejeita argumentos malformados;
- `validate-mermaid.py` valida diagramas alterados;
- `silent-error-review.py` procura falhas escondidas em respostas de ferramentas;
- `constraint-pinning.py` preserva regras após compactação;
- `validate-refinement-evidence.py` detecta claims de melhoria sem evidência;
- testes held-out protegem contra otimização apenas para testes escolhidos pelo agente.

Checks principais deste repositório:

```powershell
python audit.py
python -m pytest tests/held-out/ -q
python scripts/validate-skill-format.py
```

Suite completa local: com `pytest-xdist` instalado, `python -m pytest tests/ -q -n auto --dist loadfile` corta o wall-clock de ~12min para ~4min (medido em 16 CPUs, 2026-11-30; `--dist loadfile` preserva a ordem intra-arquivo). CI roda o mesmo modo.

Os hooks não transformam o runtime em sandbox. Código não confiável deve ser executado em ambiente isolado. Credenciais nunca devem ser exibidas ou versionadas.

## Estrutura do repositório

```text
devin-bundle/
├── AGENTS.md                  # regras globais distribuídas
├── agents/                    # 22 perfis customizados
├── skills/                    # 195 workflows invocáveis
├── scripts/                   # hooks, validadores e helper Mermaid
├── extensions/                # ferramentas locais (computer-use, system-control, ai-tools, media-tools, diagram-tools, laya-tools, rust-core, rea-ops, offsec-tools, gcal)
├── data/                      # modelos, integrações e metadados versionados
├── .devin/                    # configuração e conhecimento deste projeto
│   ├── docs/                  # mapas, guias (SKILL-TIERS, MODEL-GUIDE, TOOLS-MAP…)
│   ├── plans/                 # planos datados
│   ├── templates/             # templates (ARCHITECTURE_MANIFEST…)
│   ├── global_rules.md
│   ├── CONTEXT.md
│   ├── adr/
│   ├── memory/
│   ├── ledgers/
│   └── scratch/
├── config.json                # configuração global mascarada (hooks renderizados no install)
├── hooks.v1.json              # fonte única de hooks (template .devin/ + render user-level)
├── mcp_config.json            # MCP mascarado
├── credentials.toml           # opcional/local, gerado pelo export e gitignored
├── manifest.json              # inventário das skills
├── install.ps1 / install.sh   # bundle → live config
├── export.ps1 / export.sh     # live config → bundle
├── audit.py                   # auditoria estrutural
├── tests/                     # validação e held-out
└── .github/                   # CI e templates GitHub
```

## Instalação

### Windows

```powershell
.\install.ps1                 # instala/mescla, preservando existentes
.\install.ps1 -DryRun         # simula
.\install.ps1 -Force          # sobrescreve diferenças
.\install.ps1 -Force -Backup  # sobrescreve com backup
.\install.ps1 -RestoreSecrets # restaura credentials.toml não mascarado
```

Destino: `%APPDATA%\devin\`.

### Linux, macOS ou WSL

```bash
./install.sh                   # instala/mescla
./install.sh --dry-run         # simula
./install.sh --force           # sobrescreve diferenças
./install.sh --restore-secrets # restaura credentials.toml não mascarado
```

Destino: `${XDG_CONFIG_HOME:-~/.config}/devin/`.

O instalador:

1. cria o destino;
2. instala `AGENTS.md`;
3. instala os perfis de `agents/`;
4. instala as skills descobertas;
5. mescla `config.json` por padrão, preservando `org_id` local e `attribution: false` (desliga atribuicao publica; nao afeta funcionalidade);
6. instala scripts e hooks;
7. ignora MCP mascarado; no Windows, `Force` pode instalar sua estrutura mascarada, enquanto o instalador Unix sempre a ignora;
8. restaura credenciais somente com flag explícita;
9. relata itens instalados, mesclados, sobrescritos, ignorados e backupeados.

A operação é idempotente: sem `Force`, conteúdo idêntico ou existente é preservado conforme o contrato do instalador.

## Launcher multi-instância (devin-N)

`devin-N.cmd` / `devin-N.ps1` abrem até 4 sessões do Devin CLI lado a lado em um ou mais projetos Git (somente Windows).

```powershell
.\devin-N.cmd        # equivalente: pwsh -File .\devin-N.ps1
.\devin-N.cmd -Verbose
```

Fluxo: selecione os projetos no wizard de terminal (1 a 4 instâncias), escolha as branches e confirme. No Windows Terminal as instâncias extras abrem em painéis divididos; fora dele, em janelas separadas (`wt -w <id>`) ou janelas de PowerShell. Para 2+ instâncias no mesmo projeto, o launcher cria git worktrees isolados e os remove no encerramento (worktrees sujos pedem confirmação; worktrees de outras sessões ativas são preservados por lock + marcador `.session-<pid>`).

Comportamentos de segurança: a branch original de cada projeto é restaurada ao sair; branches criadas pelo launcher só são removidas se merged; o estado de sessões `devin ls` é compartilhado entre pai e filhos via `DEVIN_N_SESSIONS_FILE`, filtrado por `working_directory` (cache gerado em outro diretório é descartado e o filho refaz a consulta). `devin-N.cmd` repassa `%*` para o `.ps1`; argumentos não reconhecidos geram aviso. Testes: `Invoke-Pester tests/pester`.

## Exportação e sincronização

O exportador sincroniza a configuração viva desta máquina de volta ao bundle.

### Windows

```powershell
.\export.ps1                  # exporta com secrets mascarados
.\export.ps1 -DryRun          # simula
.\export.ps1 -Commit          # exporta, valida e commita
.\export.ps1 -Commit -Push    # exporta, valida, commita e envia
.\export.ps1 -NoMask          # exporta secrets reais: nunca enviar a repo público
```

### Linux, macOS ou WSL

```bash
./export.sh                    # exporta com secrets mascarados
./export.sh --dry-run
./export.sh --commit
./export.sh --commit --push
./export.sh --no-mask          # nunca enviar a repo público
```

Por padrão:

| Arquivo | Mascaramento |
|---|---|
| `config.json` | `org_id` vira `MASKED` |
| `mcp_config.json` | valores de environment viram `MASKED` |
| `credentials.toml` | todos os valores viram `MASKED` |

Fluxo entre máquinas:

1. na origem, execute o export mascarado;
2. valide e envie o repositório;
3. no destino, clone ou atualize o Git;
4. execute o install com `Force` se quiser sincronização integral;
5. transfira credenciais reais fora do Git e use `RestoreSecrets` somente em ambiente confiável.

## Uso diário recomendado

1. Abra o Devin CLI na raiz do projeto.
2. Descreva o resultado, os critérios e qualquer autorização relevante.
3. Deixe o agente invocar as skills correspondentes antes de agir.
4. Para ideia nova: `grilling` → PRD → tickets → `execution`/`testing` → review → verificação.
5. Para bug: `debugging` → reprodução → teste de regressão → fix → verificação.
6. Para trabalho noturno: prepare tickets locais, worktree e baseline; então peça `execution` explicitamente.
7. Quando a tarefa mudar, prefira limpar o contexto; compacte apenas para preservar continuidade indispensável.
8. Aprove memórias somente quando forem úteis em sessões futuras.
9. Revise o diff e os checks antes de autorizar commit, push, merge ou deploy.
10. Após alterar a configuração viva, execute o export para manter o bundle atualizado.

Exemplos de pedidos:

```text
Use grilling para transformar esta ideia em um design concept e depois gere um PRD.
Quebre este PRD em tickets verticais com relações Blocked by.
Implemente o ticket 03 usando TDD e faça code-review nos eixos Standards e Spec.
Execute o execution para .devin/scratch/minha-feature em um worktree isolado.
Diagnostique esta falha; primeiro crie um comando que a reproduza de forma confiável.
Audite a arquitetura e encontre módulos rasos que podem virar módulos profundos.
Execute scan para mapear dead code neste repositório e gere o relatório priorizado.
Registre esta regra de negócio na memória do projeto e me mostre o texto antes de salvar.
```

## Troubleshooting

| Problema | Diagnóstico | Correção |
|---|---|---|
| Skills não aparecem | Caminho de instalação incorreto | Verifique `%APPDATA%\devin\skills\` ou `~/.config/devin/skills/` |
| Hooks não executam globalmente | Hooks fora de `config.json` | Reinstale; hooks globais ficam em `config.json` |
| Hooks de projeto não executam | Template não instalado no projeto | Verifique `.devin/hooks.v1.json` |
| Push é bloqueado | Baseline, testes ou held-out falharam | Corrija a falha e execute novamente; não contorne o hook |
| Stop detecta assinatura | Diff contém atribuição proibida | Remova a assinatura e verifique o diff |
| Export aborta | JSON, Python ou auditoria inválida | Corrija o erro apontado e repita |
| Contagem de skills diverge | Manifest e disco fora de sincronia | Execute export e `python audit.py` |
| Contexto perdeu precisão | Janela fora da smart zone | Termine a fase, faça handoff ou clear; evite compactações repetidas |
| AFK loop não encontra tarefa | DAG bloqueado ou status inválido | Revise `Status:` e `Blocked by:` dos issues |
| Memória não é recuperada | Nota sem cues ou índice | Atualize frontmatter `cues:` e `.devin/memory/MOC.md` |
| MCP Atlassian indisponível | Autenticação ausente | Autentique o MCP e liste suas tools antes do uso |

## Documentação

| Documento | Conteúdo |
|---|---|
| [AGENTS.md](AGENTS.md) | Regras globais do agente |
| [manifest.json](manifest.json) | Inventário e metadados das 195 skills |
| [.devin/docs/SKILL-TIERS.md](.devin/docs/SKILL-TIERS.md) | Skills por domínio e custo de contexto |
| [.devin/docs/TOOLS-MAP.md](.devin/docs/TOOLS-MAP.md) | Ferramentas, subagentes, hooks, modelos e MCP |
| [.devin/docs/MODEL-GUIDE.md](.devin/docs/MODEL-GUIDE.md) | Política e características dos modelos |
| [.devin/docs/DEVIN-CLI-COMPATIBILITY.md](.devin/docs/DEVIN-CLI-COMPATIBILITY.md) | Compatibilidade validada com o CLI |
| [.devin/docs/AI-CODING-DICTIONARY.md](.devin/docs/AI-CODING-DICTIONARY.md) | Vocabulário canônico de AI coding |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Como contribuir |
| [SECURITY.md](SECURITY.md) | Política de segurança |
| [CHANGELOG.md](CHANGELOG.md) | Histórico de versões |

## Licença

[MIT](LICENSE) — Leostruka. Atribuições de terceiros: [NOTICE.md](NOTICE.md).
