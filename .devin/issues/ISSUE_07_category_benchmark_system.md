# ISSUE 07, Category Benchmark System: categorizacao com padroes-ouro e re-avaliacao retroativa

Status: ready-for-human · Source: ideia do usuario 2026-12-08 (transcrita com estrutura) · validated_by: tests/validation/test_tool_categories.py, tests/validation/test_tool_category_curation.py

## Contexto & Valor

Sistema de categorizacao para controlar os apps/extensoes de cada categoria,
com classificacoes por benchmarks que **nascem na criacao de cada categoria**.
Validacoes de padrao de qualidade baseadas em referencias das **melhores obras
produzidas recentemente** com as ferramentas da categoria - o resultado com a
ferramenta local deve alcancar o objetivo-alvo daquela referencia.

Serve ao auto-aperfeicoamento do bundle em geral e de suas partes atomicas,
que merecem devida atencao pelo papel de conhecimento especializado profundo:
sao ferramentas de seguranca do usuario, do agente e de muitas coisas ao redor.
Re-avaliacao retroativa com espacamento de **~6 meses em media**. Meta: 100%
de certeza de manter na maquina as melhores ferramentas, com o padrao mais
alto de qualidade em todos os aspectos da categoria.

Exemplo do usuario: fotos com informacao de angulos, paradigmas, regras e
truques da area criam padroes-ouro de qualidade. **Truques** sao formas
rapidas de atingir um fim - o fim e um dos sub-objetivos a almejar e avaliar.

Caminho: sempre diligente, metodico, detalhista, sistematico.
**Duvidas sobre qualidade: questionar o usuario para ter vies humano.**

## Componentes do design (decomposicao inicial)

1. **Category registry** - taxonomia das categorias (image-gen, video-render,
   3d-mesh, audio/voice, code-graph, security-gates, asr, forensics,
   computer-use, memory...). Cada categoria: atomic extension(s), papel,
   fontes de alimento declaradas (memoria food-sources-and-attack-content,
   ativa desde 2026-12-08).

2. **Benchmark natalicio** - nasce COM a categoria, nunca depois. Precedente:
   codegraph bench (11 tasks, gold independente, held-out circularity-free,
   oracle mutation-proven). Infra a reusar: `.devin/evals/`,
   validate-eval-manifest, held-out lanes, mutation testing de oraculos.

3. **Padroes-ouro por referencia** - corpus das melhores obras recentes com
   as ferramentas da categoria, com metadados de COMO foram feitas (angulos,
   paradigmas, regras, truques). Output local deve atingir o objetivo-alvo
   da referencia. Truques documentados como fast-paths de sub-objetivos
   avaliaveis.

4. **Re-avaliacao retroativa ~6 meses** - incumbente vs. alternativas
   upstream (novidades das fontes de alimento). Precedente institucional:
   ADR-012 kev/laya - hard constraints primeiro, equivalencia semantica
   depois, benchmarks por ultimo. Cadencia enforcementavel via time-aware
   audit check estilo c31b.

5. **Arbitro humano** - duvidas de qualidade escalam para o usuario.
   Vereditos de qualidade nunca auto-declarados.

5b. **Curadoria do corpus-ouro: mescla pendendo para validacao humana**
   (definido pelo usuario 2026-12-08) - coleta assistida pelo agente, mas a
   validacao final e do usuario, com SUAS avaliacoes e notas pessoais sobre
   cada obra. O agente contribui com base em tudo que viu e aprendeu
   tecnicamente: consideracoes proprias sobre cada obra e um RANQUEAMENTO
   sequencial dos que considera os melhores, com motivos tecnicos e pessoais
   quando houver. A avaliacao e tambem loop de aprendizado do agente: fica
   registrada em memoria, e o registro das avaliacoes do usuario permite ao
   agente ENTENDER o criterio humano e REPLICA-lo nas proximas rodadas -
   convergencia progressive de criterio agente/usuario e um objetivo do
   sistema, nao um efeito colateral.

6. **Retroalimentacao** - resultados viram memory lessons e ADRs; trocas de
   ferramenta seguem replacement analysis com evidencia reproduzivel.

## Conexoes com infra existente (nao reimplementar)

- capability-index (mergeado 2026-12-08) - inventario atomico
- eval-manifest v1 emendado - schema de evidencia por artifact
- media-verify loop - harness de veredicto pos-render (video)
- bench codegraph - template de bench com oracle mutation-proven
- shadow_compare - template de comparacao pareada com kill criteria
- food-sources memory - fontes upstream declaradas alimentam re-avaliacao
- ADR-012 - template de decisao de substituicao documentada

## Acceptance criteria (draft)

- [x] taxonomia inicial cobrindo 100% das extensions nao vazias do bundle, validada em modo repo e installed
- [ ] 1 categoria piloto com benchmark natalicio + corpus-ouro aprovado pelo usuario; benchmarks estruturais existem para code-graph e video-render, mas ambos aguardam arbitragem humana
- [x] protocolo de re-avaliacao 180 dias + entradas de calendario locais para code-graph e video-render
- [x] template de scorecard de categoria, com semantica measured vs pending_local_evaluation
- [x] gate estrutural: pilotos exigem benchmark reproduzivel, scorecard vinculado, oracle e arbitragem humana antes de adocao

## Notas

Os 11 links do MORNING-ACTIVITY-20261209 sao candidatos naturais de entrada:
cada um e avaliacao de alternativa dentro de uma categoria (3d/blender,
graph, modelos-fracos, wsa). A avaliacao deles ja pode seguir o molde do
sistema - primeira instancia real.

## Design v1 registrado

Artefato: `.devin/scratch/ISSUE-07-category-benchmark-design-20261209.md`.
Status proposto: design pronto para revisao humana; piloto recomendado `code-graph`; segundo piloto `video-render`. Nenhuma ferramenta foi trocada nem benchmark implementado nesta etapa.

## Implementacao registrada em 2026-12-09

Pilotos estruturais implementados para `code-graph` e `video-render`. O registry cobre as extensions nao vazias instalaveis, possui calendario local de revisao em 180 dias, valida scorecards vinculados e impede autoaprovacao de corpus-ouro pelo agente. O CLI `tool-category-curation.py` lista evidencia suficiente para arbitragem e exige `--evidence` mais `--user-notes` para aprovar ou rejeitar.

Bloqueio humano atual: aprovar ou rejeitar os artifacts pendentes de `code-graph` e `video-render`. Nada foi instalado ou adotado.

## Arbitragens registradas

- 2026-12-19 `raea` (video-render): **reject** pelo usuario - probe local provou viabilidade mas expos footprint ~992MB, custo de init do render, sensibilidade do checker e constraints de licenca/equivalencia-visual nao resolvidas. Registrado via `tool-category-curation.py arbitrate` com evidencia + notas; decisao write-once no registry. Permanecem pendentes: Trail-Code (code-graph), Sculta (media-3d), mirage gold-corpus (vision-perception).
