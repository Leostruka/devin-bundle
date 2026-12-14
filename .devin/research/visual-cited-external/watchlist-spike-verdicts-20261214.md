# Watchlist spike verdicts - 2026-12-14
validated_by: none (prose-only)

Spikes de avaliacao autorizados pelo usuario (timeboxed, gate de viabilidade).
Cada veredito cita evidencia primaria verificada na data e a condicao que o
reabriria. Nenhum item vira compromisso sem passar no gate, conforme o dossier.

## W1a - GPU-resident agent runtime (fonte: GCPU video/repo)

**Veredito: NAO-APLICAVEL ao workload do bundle (prematuro).**

- A evidencia original (matrix linha 6) ja era fraca: benchmarks internos
  inconsistentes no proprio README/video, zero replicacao independente.
- Analise de workload: GPU-residency elimina roundtrips PCIe quando estado
  grande transita entre host e device a cada passo. No bundle, inferencia
  local roda dentro de runtimes (torch/CUDA/llama.cpp) que JA mantem
  residencia internamente; o estado do agente em si e pequeno (KB-MB de
  contexto JSON) e o custo de transferencia e desprezivel contra o custo
  de inferencia. Nao existe gargalo medido que a arquitetura resolveria.
- Emprestimo barato ja absorvido: branch-per-hypothesis verification e
  rollback discipline sao pratica do bundle (worktrees, blast-radius).
- **Condicao de reabertura:** replicacao independente dos numeros do GCPU
  E um workload real do bundle com gargalo PCIe medido (p95 evidence).

## W1b - Qwen-SVG adocao direta

**Veredito: BLOQUEADO - nao existe artefato para adotar.**

Verificado 2026-12-14 contra fontes primarias e secundarias:
- Repo QwenLM/Qwen-SVG: tech report + READMEs, SEM codigo de inferencia.
- Weights: nao publicados. Hugging Face: nenhuma pagina oficial.
- Licenca: nenhuma no repo (paper e CC BY 4.0, mas paper nao e modelo).
- Issues do repo pedem weights sem resposta de maintainer (3 pedidos).
- Achado adjacente (fora de escopo, registrado): Baidu Unlimited-SVG tem
  weights MIT (comercial OK), 3.34B MoE, GGUF comunidade - candidato SE
  geracao SVG virar requisito real, mas isso seria spike novo.
- **Condicao de reabertura:** release oficial de weights + licenca.

## W1c - RL training de harness adapters

**Veredito: PREMATURO - teste de well-posedness falha, mas parcialmente
melhorado pelos tickets deste ciclo.**

- Progresso real desde o dossier: T02 (claim schema adversarial) e T09
  (decision-eval lane tipada com ECE, Wilson, gold fixtures) agora existem -
  a camada de MEDICAO necessaria esta parcialmente construida.
- Bloqueios restantes, todos estruturais: (1) sem infra de coleta de
  rollouts em escala; (2) reward nao definivel com confianca - o proprio
  dossier exige baseline-effort controls e anti-shortcut gates antes de
  confiar em qualquer sinal; (3) volume de gold data insuficiente para
  treino que nao seja memorizacao; (4) compute GPU nao dimensionado.
- Ordem correta sugerida pela evidencia s1K/R1 (ai-tools): destilacao/
  SFT pequena vem ANTES de RL; pular para RL sem reward confiavel e o
  modo classico de mismeasurement que o dossier proibe.
- **Condicao de reabertura:** volume suficiente de decisoes gold medidas
  pela lane T09 + reward com baseline-effort control definido + experimento
  minimal de destilacao bem-sucedido primeiro. RL seria o terceiro passo,
  nao o primeiro.

## W1d - Qwen-Audio-Jev uso direto

**Veredito: BLOQUEADO por licenca para adocao; padrao JA absorvido.**

Verificado 2026-12-14 (HF model cards FunAudioLLM/Qwen-Audio-3.1-Jev e -Tiny):
- Weights: CC BY-NC-SA 4.0 - NC proibe uso comercial; SA contamina
  fine-tunes derivados. Incompativel com bundle de proposito geral que
  usuarios podem usar comercialmente. Codigo de inferencia e MIT; paper
  CC BY 4.0 - a restricao e especifica dos pesos.
- Tamanho: 35B-A3B MoE (impraticavel local); Tiny 0.8B dense (viavel,
  mas mesma licenca NC-SA nos pesos).
- Nuance importante: o PADRAO arquitetural (decision worker tipado que
  retorna probabilidades estruturadas em vez de texto livre) ja foi
  absorvido no bundle pelo T09 - a decision-eval lane implementa exatamente
  a superficie Choice/Score com vereditos tipados e medicao de calibracao.
  O valor do item de watchlist esta parcialmente capturado sem violar
  licenca nenhuma.
- **Condicao de reabertura:** resolucao de licenca (acordo comercial com
  detentores) ou surgimento de modelo license-clean com a mesma interface
  de decisao. Ate la, pattern-validation only.

## Sintese

| Item | Veredito | Valor ja capturado no bundle |
|---|---|---|
| GPU-resident | nao-aplicavel/prematuro | branch-per-hypothesis discipline |
| Qwen-SVG | bloqueado (sem artefato) | nenhum (adjacente: Unlimited-SVG MIT) |
| RL adapters | prematuro (well-posedness) | medicao T02/T09 = pre-requisito parcial |
| Qwen-Audio-Jev | bloqueado (licenca) | padrao decision-worker via T09 |

Nenhum item passa no gate de viabilidade hoje. Todos permanecem watchlist
com condicoes de reabertura explicitas e verificaveis - que e exatamente
o que o dossier prescreve. Zero compromissos criados.
