# Decision briefing 2026-12-09 (pendências pós-sessão)

validated_by: none (prose-only)

Fatos verificados por ferramentas em 2026-12-09 ~21:20 -03:00. Nenhuma recomendação é decisão; todas as escolhas são humanas. D1 (política de modelos) já foi resolvido nesta data: free-only com alerta precoce (`cost_policy` em `data/bundle-models.json`, probe `scripts/probe-model-pricing.py`, audit c31c).

## Índice

1. Trail-Code: rejeitar, manter referência ou benchmark adicional
2. Gold corpus code-graph: aprovar ou rejeitar
3. Sculta: referência ou benchmark contra Blender
4. Gold artifact video-render: aprovar ou rejeitar
5. raea: adiar, pinar restrições ou rejeitar
6. Mirage: referência ou gold benchmark aprovado
7. Governança das 53 lições de memória ativas
8. Cleanup das cópias live legadas de `.devin/evals`
9. Destino da branch remota `origin/ads-verb-narrowing`

---

## 1. Trail-Code (code-graph), `trail-code-reference-or-reject`

Fatos medidos (evidência repo-only em `.devin/evals/codegraph/`):

- Precisão **1.0** em refs e defs no gold piloto local; recall macro **0.826** com LSP (0.72 sem LSP); recall de refs **0.681** vs 1.0 do backend precise atual.
- Custo: build estrutural ~7s, build LSP **77.15s**; pyright adiciona **93MB**; latência de query ~660-680ms.
- Risco de integração medido: `trail build` escreve `.graft/`, `.ignore` e edita `.gitignore` por default; mitigável com `--no-gitignore --no-ignore` (verificado).
- Telemetria: build local sem key; `DO_NOT_TRACK=1` fecha camada extra.

Opções declaradas no registry:

| Opção | Consequência |
|---|---|
| `reject` | Encerra a avaliação; evidência permanece como registro histórico. Nenhum custo futuro. |
| `keep_non_adopted_reference` | Mantém evidência consultável sem integração; pode ser reavaliado se o backend precise regredir. |
| `approve_followup_benchmark` | Novo benchmark com corpus maior antes de decidir; custo de tempo de sessão e ~93MB+ de toolchain temporário. |

Comando: `python scripts/tool-category-curation.py arbitrate code-graph --id trail-code-reference-or-reject --decision OPCAO --evidence "decisão do usuário em 2026-12-09" --user-notes "critério"`

Trade-off central: recall de refs menor que o incumbent (0.681 vs 1.0) com custo de build alto; precisão perfeita não compensa se o uso principal é recuperar usos.

## 2. Gold corpus code-graph, `codegraph-gold-corpus-approval`

Fatos: o corpus piloto (`bench.json` + harness) mede defs/refs com oracle testado. Sem aprovação humana ele não conta como gold standard; todas as comparações da categoria ficam em estado piloto.

| Opção | Consequência |
|---|---|
| `approve_gold_corpus` | Corpus vira referência oficial da categoria; futuras ferramentas são medidas contra ele; scorecards ganham âncora estável. Risco: aprovar um corpus pequeno como "gold" pode supervalorizar cobertura parcial. |
| `reject_gold_corpus` | Corpus descartado; comparações existentes perdem validade como evidência de adoção; categoria volta a não ter referência. |

Nota: aprovar não adota ferramenta nenhuma; só fixa a régua de medição.

## 3. Sculta (media-3d), `sculta-reference-or-blender-benchmark`

Fatos medidos (`.devin/evals/media3d/sculta-probe-20261209.json`):

- WASM puro, zero dependências, sem scripts de instalação; probe Windows verde.
- Multipart `--scene` exportou `base` + `pin` corretamente.
- Pacote npm tinha **2 dias de publicação** quando avaliado (risco de supply chain juvenil).
- Benchmark comparativo contra `blender-operator` está **bloqueado**: Blender não instalado neste host (confirmado pelo probe de capacidades).

| Opção | Consequência |
|---|---|
| `reject` | Encerra; evidência fica como registro. |
| `keep_non_adopted_reference` | Mantém como referência; reavaliação futura possível sem custo agora. |
| `approve_blender_comparison_benchmark` | Exige instalar Blender (~300MB+) ou aceitar benchmark assimétrico (Sculta vs contrato do Blender sem execução real). Com 2.86GB livres no disco, viável mas apertado. |

## 4. Gold artifact video-render, `video-render-gold-artifact-approval`

Fatos: harness estrutural (`bench_video_render.py` + `bench.json`) mede propriedades estruturais de renders Remotion. Remotion `node_modules` **ausente** neste host; o gold nunca validou um render real end-to-end aqui.

| Opção | Consequência |
|---|---|
| `approve_gold_artifact` | Régua estrutural oficializada; continua sem evidência de render real até dependências serem instaladas. |
| `reject_gold_artifact` | Descarta a régua piloto; categoria permanece sem padrão. |

## 5. raea (video-render), `raea-constraint-pinning-before-probe`

Fatos: raea **nunca foi instalado nem medido**. Única evidência: repositório GitHub declarado. Investigação preliminar levantou exigências de licença, toolchain, privacidade, telemetria e equivalência de saída antes de qualquer probe local.

| Opção | Consequência |
|---|---|
| `defer` | Mantém fora da fila sem rejeitar; zero custo agora. |
| `pin_constraints_then_local_probe` | Sessão futura pina restrições (licença, telemetria, sandbox) e só então roda probe isolado; custo de uma sessão de spike. |
| `reject` | Encerra definitivamente. |

## 6. Mirage (vision-perception), `mirage-reference-or-gold-benchmark`

Fatos medidos (`.devin/evals/vision-perception/mirage-probe-20261209.json`, hashes pinados, Apache-2.0):

- Latência mediana ~**2.57s** no caminho CPU (não realtime); blank mutant ~1.39s.
- OCR útil em overlays grandes; OCR ruidoso em UI/código pequeno; erros de acento/espaçamento.
- Identidade de objetos falha (sock→trophy, monitor→smartphone); um objeto alucinado em input blank.
- Host tem GPU RTX 3050 visível, mas suporte de aceleração GPU do Mirage **não foi estabelecido**.
- Não adotado, não integrado; `cactus-compute` exige download de modelo (~GBs em cache HF, já limpo).

| Opção | Consequência |
|---|---|
| `reject` | Encerra; evidência permanece. |
| `keep_non_adopted_reference` | Mantém como referência de "prótese de visão local experimental". |
| `approve_user_gold_benchmark` | Exige corpus gold aprovado por você + requisitos explícitos de aceleração/contexto; custo de GPU/modelo em disco e sessão de benchmark. |

## 7. Governança das 53 lições de memória ativas

Fatos verificados: as 53 lições do digest 2026-12-08 estão **ativas** no store local (pending: 0, revision 129). A proveniência de ativação retroativa é **desconhecida**: o schema antigo não registrava ator/timestamp. A proveniência factual de ativação foi implementada nesta sessão e vale daqui para frente (`--session-id`, actor, mechanism, activation_count).

| Opção | Consequência |
|---|---|
| A. Aceitar como estão | Trata as 53 como aprovadas por uso contínuo; zero custo; proveniência retroativa permanece desconhecida para sempre. |
| B. Revisão humana amostral | Você revisa as TOP-N (ex.: as 5 mais citadas) e declara aceite; resto permanece "proveniência desconhecida". |
| C. Re-proposição total | As 53 voltam a pending e você aprova uma a uma com proveniência registrada; custo alto de revisão, mas trilha completa. |
| D. Marcar retroativamente | Registrar nas 53 um evento de ativação legado declarado por você agora ("grandfathered por decisão do usuário em 2026-12-09"); uma operação, trilha honesta. |

## 8. Cleanup das cópias live legadas de `.devin/evals`

Fatos: a política repo-only está enforced no sync-live. Resíduo live verificado: apenas `.devin/evals/codegraph/` com **3 arquivos, 40KB** (versões antigas de 09:23 do bench/report/scorecard; o repo tem as versões atuais completas). Risco residual: leitores antigos instalados poderiam ler cópias obsoletas; o validador já foi alinhado a repo-only, então o risco é só confusão humana.

| Opção | Consequência |
|---|---|
| A. Deletar o resíduo live | 40KB removidos; fonte única de verdade no repo. Ação destrutiva pequena mas irreversível para aquelas cópias antigas (o conteúdo atual está no repo; as cópias antigas são versões obsoletas). |
| B. Manter inerte | Nada muda; confusão potencial permanece, custo zero. |

## 9. Destino de `origin/ads-verb-narrowing`

Fatos verificados: branch remota em `a625942` ("feat(gate): ADS_VERB command-position anchoring - COUNCIL PENDING"), não é ancestral da branch atual. O fix shell-aware de tokenização **já foi implementado na branch principal desta sessão** por caminho independente (corpus do conselho 73/73 verde). Push desta sessão é proibido; a branch remota não foi deletada porque deleção é destrutiva.

| Opção | Consequência |
|---|---|
| A. Deletar a branch remota | Limpa o remoto; pressupõe que o trabalho dela está coberto pelo fix atual, verificar diff antes. Requer push/delete explícito seu. |
| B. Manter como está | Zero risco; ruído de branch pendente permanece. |
| C. Merge/integrar primeiro | Alguém revisa o diff dela contra o fix atual, integra o que falta, depois deleta. Mais seguro, mais custo. |

---

Próximo passo operacional para os itens 1-6: comando `arbitrate` no topo deste documento. Itens 7-9 não têm CLI; decisão em conversa basta, o agente executa a mecânica.
