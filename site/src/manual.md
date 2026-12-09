# devin-bundle manual, 12 axes

validated_by: tests/test_site_manual.py

Este manual ensina engenharia de agentes usando o devin-bundle como objeto real. Cada capitulo segue o mesmo loop: conceito, instancia viva, gap honesto, enderecamento e laboratorio. Nao escondemos limites. O bundle e tratado como um organismo operacional: corpo executa, mente infere, alma carrega valores e memoria.

```mermaid
flowchart LR
  C[conceito] --> I[instancia real]
  I --> G[gap honesto]
  G --> F[fix/evidencia]
  F --> M[memoria institucional]
  M --> C
```

## 1. Fundamentos e ADRs

**Conceito.** Software duravel nao e o codigo de hoje; e a trilha que permite entender por que ele existe. Uma Architecture Decision Record transforma contexto, alternativas e consequencias em memoria pesquisavel.

**Instancia real.** `.devin/adr/` registra decisoes como o backend precise do code-graph e a analise de substituicao kev/laya. O destructive-gate carrega comentarios de seguranca ligados a incidentes reais. O atlas navega essas ADRs como documentos vivos.

**Gap honesto.** Nem toda decisao pequena vira ADR. Algumas ficam em ledgers, commits ou testes. Isso reduz custo, mas exige disciplina de rastreabilidade.

**Enderecamento.** Use ADR para decisoes de arquitetura e substituicao; ledger para operacao; teste para invariante; memoria para licao recorrente.

**Trilha de evidencia.** `.devin/adr/`, `scripts/destructive-gate.py`, `tests/held-out/`.

**Laboratorio.** Abra uma ADR no atlas e responda: qual alternativa foi rejeitada, qual evidencia a derrubou e qual artifact ainda prova isso?

```quiz
question: Por que uma ADR vale mais do que a lembranca de uma decisao?
answer: Ela registra contexto, alternativas rejeitadas e consequencias, permitindo auditar a decisao sem depender de memoria humana.
```

## 2. DDD e Clean Architecture

**Conceito.** Dominio primeiro, adaptadores depois. O vocabulario do problema deve sobreviver mesmo quando a tecnologia muda. Camadas profundas escondem mecanismo e expoem intencao.

**Instancia real.** O bundle separa skills declarativas, scripts operacionais, extensions especializadas e dados de manifesto. `managed-reconcile` orquestra a cascata de sincronizacao sem exigir que o usuario conheca cada passo interno.

**Gap honesto.** O bundle cresceu organicamente. Ha fronteiras pragmaticas, nem sempre camadas limpas formais. Algumas ferramentas concentram parsing, policy e IO por necessidade de hook latency.

**Enderecamento.** Refatorar por seams: primeiro characterization tests, depois extracao. Nao reescrever grandes superficies sem ganho observavel.

**Trilha de evidencia.** `scripts/managed-reconcile.py`, `scripts/sync-live.py`, `manifest.json`.

**Laboratorio.** Escolha um hook e desenhe tres circulos: policy, orchestration, transport. Onde cada linha mora?

```quiz
question: O que pertence ao dominio e o que pertence ao adaptador?
answer: Vocabulario e regras do problema pertencem ao dominio; shell, filesystem, rede e formato de transporte pertencem aos adaptadores.
```

## 3. Dados, contratos e RAG

**Conceito.** Dados sao produtos. Contratos legiveis por maquina reduzem guessing; recuperacao aumentada por contexto deve citar evidencia ou escalar.

**Instancia real.** `manifest.json`, envelope v2, `data/bundle-models.json` e capability-index dao estrutura ao inventario. Skills como agentic-rag documentam retrieve, decision gate e answer-or-escalate.

**Gap honesto.** Nem todo corpus local esta indexado semanticamente. Muita recuperacao ainda depende de grep, filesystem e disciplina de nomes.

**Enderecamento.** Fortalecer schemas antes de embeddings. Validacao estrutural primeiro, retrieval semantico onde houver pergunta recorrente.

**Trilha de evidencia.** `manifest.json`, `data/bundle-models.json`, `.devin/docs/CLI-CONTRACT.md`.

**Laboratorio.** Compare `manifest.json` com a arvore real. Que campo impede uma alucinacao de inventario?

```quiz
question: Por que contratos vem antes de embeddings?
answer: Schemas impedem invencao estrutural e tornam erros testaveis; embeddings ajudam recuperacao, mas nao substituem verdade de formato.
```

## 4. Sistemas distribuidos e system design

**Conceito.** Distribuicao introduz falha parcial, latencia, concorrencia e divergencia de estado. Consistencia nunca e gratis.

**Instancia real.** O bundle e majoritariamente local. Ainda assim, repo/live drift, subprocessos paralelos, xdist, shells persistentes e GitHub Pages sao sistemas concorrentes em miniatura. O destructive-gate diferencia exec one-shot de shell persistente porque estado importa.

**Gap honesto.** Este e o gap estrutural mais explicito: nao ha nucleo distributed-systems com replicacao, consenso ou consistencia multi-no. O manual nao finge maturidade aqui.

**Enderecamento.** Ensinar os mesmos invariantes em escala local: ownership, idempotencia, reconciliacao, ordering, falha parcial. So distribuir quando houver necessidade real.

**Trilha de evidencia.** `scripts/sync-live.py`, `scripts/managed-reconcile.py`, `tests/test_managed_reconcile.py`.

**Laboratorio.** Trace `sync-live` como um protocolo de replicacao: qual e o lider, qual e o follower, como detecta drift?

```quiz
question: Por que sync-live pode ser estudado como sistema distribuido em miniatura?
answer: Ele tem estados independentes, escritores concorrentes, drift e reconciliacao, mesmo sem multiplos nos de rede.
```

## 5. Cloud, AI gateway e custo

**Conceito.** Modelos atras de APIs sao dependencias operacionais. Routing, quotas, fallback, custo e plano fazem parte da arquitetura.

**Instancia real.** `data/bundle-models.json`, MODEL-GUIDE e a correcao plan-aware de pricing separam fato de vendor, evidencia da conta e inferencia operacional. Subagentes usam modelos gratuitos quando o parent e gratuito.

**Gap honesto.** Alguns claims externos exigem conta, plano ou API privilegiada. Verificacao pode ser impossivel sem credencial de service user.

**Enderecamento.** Registrar provenance por claim: vendor docs, account evidence, inference. Nunca transformar ausencia de billing em suposta universalidade.

**Trilha de evidencia.** `data/bundle-models.json`, `.devin/docs/MODEL-GUIDE.md`, `tests/test_envelope_contract_v2.py`.

**Laboratorio.** Encontre um claim de pricing e classifique sua evidencia: vendor, conta, inferencia ou desconhecido.

```quiz
question: Por que classificar provenance de um claim de custo?
answer: Vendor docs, evidencia da conta e inferencia tem autoridade diferente; misturar essas classes transforma suposicao em fato.
```

## 6. Resiliencia, operacao e FinOps

**Conceito.** Confiabilidade e comportamento sob falha. FinOps e engenharia de tradeoff: cada token, processo e byte disputam orcamento.

**Instancia real.** Hooks tem timeout e fail-closed/fail-soft documentado. Tests repetem flakes sob xdist. Agent-cost-guard, hook-cost-report e context-hygiene tratam custo como invariante operacional.

**Gap honesto.** Nem todo custo e medido por invocacao real em producao local. Alguns budgets dependem de benchmarks controlados.

**Enderecamento.** Medir antes de otimizar; classificar flakes; criar runbooks para falhas recorrentes.

**Trilha de evidencia.** `scripts/hook-cost-report.py`, `audit.py`, `tests/held-out/`.

**Laboratorio.** Pegue uma falha transient e classifique: transient, deterministic, partial, unknown ou authorization.

```quiz
question: O que diferencia resiliencia de simples tolerancia a erro?
answer: Resiliencia classifica falhas, mede impacto, define recuperacao e registra evidencia operacional; nao apenas tenta de novo.
```

## 7. Seguranca e governanca adversarial

**Conceito.** Security boundary nao e intencao; e o que permanece verdadeiro quando a entrada e hostil. Parsing incorreto e vulnerabilidade.

**Instancia real.** destructive-gate, validate-tool-args, credential masking, env injection denylist, mutation tests e councils adversariais formam a espinha. A correcao ADS shell-aware mostra o padrao: modelar execucao, nao estreitar regex.

**Gap honesto.** Gates criam falsos positivos e podem atrapalhar fluxo. Algumas classes conhecidas ainda sao cobertas apenas parcialmente; a seguranca escolhe fail-closed onde nao ha prova.

**Enderecamento.** Todo relaxamento precisa de invariante executavel, corpus adversarial e regressao non-FP. Dados inertes e codigo executavel nunca sao distinguidos por vibe.

**Trilha de evidencia.** `scripts/destructive-gate.py`, `scripts/validate-tool-args.py`, `tests/held-out/`.

**Laboratorio.** Explique por que `cat <<EOF` pode ser dados ou codigo dependendo do recipient.

```quiz
question: Por que os mesmos bytes podem ser dados inertes ou codigo executavel?
answer: Porque seguranca depende do recipiente e do contexto de execucao, nao da aparencia lexical isolada.
```

## 8. Observabilidade, evals e evidencia

**Conceito.** Observacao nao e volume de logs; e capacidade de responder se o sistema melhorou, piorou ou mentiu.

**Instancia real.** Audit checks, ledgers, held-out tests, validate-refinement-evidence, eval manifests, mutation testing e ship-metrics formam uma cadeia de evidencia. O bundle trata auto-aperfeicoamento sem held-out como ilusao.

**Gap honesto.** Nem toda melhoria possui benchmark quantitativo. Algumas decisoes sao operacionais ou esteticas e exigem arbitro humano.

**Enderecamento.** Toda afirmacao forte precisa de comando reproduzivel. Benchmark natalicio para novas categorias. Oracle automatizado precisa sobreviver a mutation probe.

**Trilha de evidencia.** `audit.py`, `tests/validation/`, `tests/held-out/`.

**Laboratorio.** Encontre no ledger uma metrica e execute o comando que a produziu.

```quiz
question: Por que mutation testing fortalece um benchmark?
answer: Ele prova que o oracle detecta regressao real; sem isso, um score verde pode ser apenas rubber stamp.
```

## 9. Agentes, MCP e harness engineering

**Conceito.** Agentes nao sao prompts soltos. Sao harnesses: ferramentas, memoria, constraints, permissoes, modelos, loops e criterio de parada.

**Instancia real.** AGENTS.md, skills, hooks, MCP governance, subagent profiles, constraint-pinning e afk-loop compoem o harness. Corpo, mente e alma sao tratados separadamente: execucao, inferencia e valores/memoria.

**Gap honesto.** Mais superficie significa mais contexto e custo. Skills demais podem virar ruido; regras demais podem perder eficacia.

**Enderecamento.** Lean context, skill tiers, discovery por dominio, pruning e medicao de uso. O melhor harness e o minimo que preserva comportamento desejado.

**Trilha de evidencia.** `AGENTS.md`, `hooks.v1.json`, `manifest.json`.

**Laboratorio.** Classifique tres componentes do bundle como amarra ou protese e por camada: corpo, mente ou alma.

```quiz
question: Por que adicionar mais skills nem sempre melhora um agente?
answer: Cada skill consome contexto e atencao; excesso vira ruido, custo e decisao piores, mesmo quando cada texto e bom.
```

## 10. Modernizacao de legado

**Conceito.** Modernizar nao e reescrever. E criar seams, caracterizar comportamento, migrar incrementalmente e impedir regressao enquanto o passado ainda paga as contas.

**Instancia real.** Compatibilidade CLI e mantida por probes e testes versionados. Scripts antigos coexistem com envelopes novos; patterns destrutivos antigos sao preservados como baseline antes de qualquer narrowing.

**Gap honesto.** Existem warnings antigos e drift historico. Nem todo debito e corrigido no ciclo em que e encontrado, porque escopo importa.

**Enderecamento.** Baseline primeiro, strangler-fig depois. Registrar debito sem mistura-lo com a mudanca atual.

**Trilha de evidencia.** `.devin/docs/CLI-CONTRACT.md`, `tests/test_envelope_contract_v2.py`, `scripts/managed-reconcile.py`.

**Laboratorio.** Compare uma funcao nova com sua baseline legacy. Qual comportamento foi deliberadamente preservado?

```quiz
question: Por que baseline vem antes de narrowing em modernizacao?
answer: Baseline preserva comportamento observavel e permite provar regressao antes de mudar implementacao.
```

## 11. Governanca, memoria e aprendizado institucional

**Conceito.** Um sistema que aprende precisa de memoria enderecavel, provenance e correcao. Sem isso, licao vira folclore.

**Instancia real.** Memory lessons, refinements, ledgers, issue tracker local, ADRs e feedback humano formam memoria institucional. Desde a correcao de provenance, novas ativacoes carregam `activated_at` UTC, actor declarado, mecanismo/comando e sessao opcional.

**Gap honesto.** Actor declarado nao e prova criptografica de aprovacao humana. Linhas legadas continuam sem atribuicao; o sistema preserva esse desconhecido em vez de fabricar provenance retroativa.

**Enderecamento.** Exigir actor explicito em aprovacoes humanas futuras, auditar `unknown` como sinal de governanca e tratar criterios esteticos do usuario como memoria de gosto no benchmark de categorias.

**Trilha de evidencia.** `extensions/devin-memory/wrapper.py`, `tests/validation/test_devin_memory_curation.py`, `.devin/ledgers/`.

**Laboratorio.** Escolha uma licao ativa e responda: quando entrou, quem aprovou, que incidente a originou?

```quiz
question: Por que provenance desconhecida deve permanecer desconhecida?
answer: Fabricar ator ou data retroativamente destruiria a confianca da memoria; ausencia honesta preserva auditoria futura.
```

## 12. Projeto final, construir o proprio atlas

**Conceito.** A melhor prova de aprendizado e construir um sistema que explica a si mesmo sem mentir. Documentacao viva e interface de operacao, nao marketing.

**Instancia real.** Este GitHub Pages e o projeto final: um atlas terminal com skills, agents, hooks, scripts, ADRs, docs, issues, changelog, apps e este manual. O site e estatico, inspectable, lazy-loaded e gerado por stdlib Python.

**Gap honesto.** Ainda nao ha narracao audiovisual completa nem simulacoes interativas para todos os capitulos. O manual comeca textual e diagramatico; motion graphics podem vir depois com media-verify.

**Enderecamento.** Evoluir por capitulos: primeiro conteudo correto, depois interacao, depois midia verificada. Cada afirmacao visual deve apontar para artifact real.

**Trilha de evidencia.** `site/build.py`, `site/src/manual.md`, `tests/test_site_manual.py`.

**Laboratorio final.** Abra o atlas, escolha um componente e complete a frase: "isto existe porque..." Se a resposta nao tiver evidencia, voce encontrou o proximo trabalho.

```quiz
question: O que prova que um atlas esta vivo?
answer: Cada afirmacao forte aponta para artifact ou comando reproduzivel; sem isso, documentacao vira narrativa.
```
