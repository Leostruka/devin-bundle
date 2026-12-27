# Ledger self-improvement 2026-12-26

validated_by: none (prose-only)

DELEGATION: disabled. Subagentes nao autorizados nesta sessao.
Janela: 14:45-16:00 machine-local UTC-03:00. Referencia de tempo: relogio do computador do usuario.
Ledger path decision: `.devin/ledgers/` e gitignored neste repositorio; `ledgers/` na raiz e a convencao rastreada existente.

## Objetivo primario

Automatizar o processo de melhoria continua usando Devin Cloud, sem esconder limites de entitlement, sem expor segredos e sem declarar melhoria sem evidencia.

## INPUT_REGISTER

| ID | Origem | Item | Estado |
|---|---|---|---|
| IN-26-01 | usuario 2026-12-26 | rodar planejamento de hoje e self-improvement ate 16:00 | in-progress |
| IN-26-02 | usuario 2026-12-26 | referencia temporal e o relogio do computador | applied |
| IN-26-03 | usuario 2026-12-26 | usar git-github-adaptive-engineering para versionar corretamente | in-progress: commit local preparado, push proibido |
| IN-26-04 | usuario 2026-12-26 | comecar ajuste para automatizar melhoria usando devin-cloud | applied: wrapper, skill instructions, probes e live sync |
| IN-26-05 | full suite 2026-12-26 | `test_tools_call_terminal_lists_sessions_without_session_arg` falhou com estado de daemon nao isolado | rejected-for-this-loop: nao reproduziu na linha CI paralela; issue local permanece |
| IN-26-06 | ledger 2026-12-25 | PermissionRequest payload probe pendente | applied-before-session: commit `486b0260` closed the evidence gap |
| IN-26-07 | ledger 2026-12-25 | output-evidence retention policy pendente | deferred-time |
| IN-26-08 | ledger 2026-12-25 | probe fixture cli-1813-hookprobe fora do repo pendente de limpeza | deferred-time |

## SOURCE_REGISTER

| ID | Fonte | Evidencia direta | Decisao |
|---|---|---|---|
| SRC-01 | `.devin/docs/DRS-BLUEPRINT-SPEC.md` | blueprint-list falhou `Organization not found`; spec local e draft platform-blocked | accepted |
| SRC-02 | `devin cloud --help` observado 2026-12-26 | `devin cloud` sem subcomando abre REPL em sessoes cloud; `drs` gerencia blueprints, sandboxes e builds | accepted |
| SRC-03 | `devin cloud drs whoami` observado 2026-12-26 | retorna JSON com `devin_api_url` e `api_key_set` | accepted |
| SRC-04 | `devin cloud drs blueprint-list` observado 2026-12-26 | output contem `Error: Organization not found`; exit code precisa ser medido sem pipe | accepted |
| SRC-05 | `.devin/research/media-osint-20261226-visualcited/evidence/final-artifact-verification.md` | full suite teve 1 falha isolada em `tests/test_cu_mcp_server.py`; arquivo isolado passou 7/7 | accepted |

## VFS

| VF | Comando | Expectativa | Estado |
|---|---|---|---|
| VF1 | `python scripts/self_improvement_cloud.py --dry-run --prompt-file <fixture>` | exit 0, JSON ok true, nenhum segredo no prompt | pass |
| VF2 | `python -m pytest tests/test_self_improvement_cloud.py -q` | todos passam | pass: 14/14 |
| VF3 | `python -m pytest tests/held-out -q -n auto --dist loadfile` | todos passam | pass: 1113/1113 |
| VF4 | `python audit.py` | zero errors, zero warnings ou desvios classificados | pass: 59/59 zero/zero |
| VF5 | `pwsh -File export.ps1 -DryRun` ou `bash export.sh --dry-run` | exit 0 | pass: PowerShell rc0 components 8/8 |

## SCOPE inicial

Autorizado antes de edicao:

- `ledgers/self-improvement-20261226.md`
- `scripts/self_improvement_cloud.py` novo
- `tests/test_self_improvement_cloud.py` novo
- `skills/continuous-improvement/SKILL.md` somente se a integracao cloud exigir instrucao operacional
- `manifest.json` somente se um novo skill ou artefato inventariado for criado
- `.devin/workbench/2026-12-26-self-improvement.yaml` local, gitignored
- `.devin/agendas/2026-12-26.md` local, gitignored

Expansao controlada aprovada por necessidade de audit/contrato:

- `README.md` e `.devin/docs/TOOLS-MAP.md` somente para contagens exigidas pelo audit
- `tests/test_envelope_contract_v2.py` somente para registrar o probe do novo emitter
- `audit_checks/m_manifest.py` somente para classificar o utilitario manual-run

Fora de escopo:

- `tests/held-out/`
- credenciais, secrets, org settings, GitHub settings
- push para remoto
- implementacao dos lanes N1-N4/X1 do backlog de reels

## Agenda 2026-12-26

| Bloco | Perfil | Input | Output obrigatorio |
|---|---|---|---|
| 14:45-14:55 | foco-interno | estado git, docs cloud, ledger anterior | ledger + workbench + baseline comprimida |
| 14:55-15:15 | foco-interno | FASE 0 comprimida | candidato reproduzido e alternativas |
| 15:15-15:40 | foco-interno | alternativa aprovada por evidencia | implementacao minima cloud automation |
| 15:40-15:52 | foco-interno | diff implementado | testes, held-out, audit, export dry-run |
| 15:52-16:00 | foco-externo | evidencias frescas | commit/handoff/autoavaliacao/relatorio |

## Workbench manifest

Arquivo persistido em `.devin/workbench/2026-12-26-self-improvement.yaml`.

## FASE 0 gates comprimidos

- [x] F0.1 capacidades Devin CLI/cloud confirmadas
  CHECK: `devin cloud --help`; `devin --help`; leitura `.devin/docs/DEVIN-CLI-COMPATIBILITY.md`
  EXPECT: comandos e limites registrados com evidencia
  EVIDENCE: ver secao FASE 0 evidencia fresca

- [x] F0.2 doc versus disco
  CHECK: `devin cloud drs whoami`; `devin cloud drs blueprint-list` sem pipe; leitura `.devin/docs/DRS-BLUEPRINT-SPEC.md`
  EXPECT: entitlement e mismatch registrados
  EVIDENCE: ver secao FASE 0 evidencia fresca

- [x] F0.3 fontes confiaveis
  CHECK: web/docs primarios ou CLI local quando web indisponivel
  EXPECT: claims aceitos ou marcados unverified
  EVIDENCE: ver secao FASE 0 evidencia fresca

- [x] F0.5 erros anteriores
  CHECK: leitura `ledgers/self-improvement-20261225.md` e `git log --oneline -10`
  EXPECT: pendencias e anti-padroes registrados
  EVIDENCE: ver secao FASE 0 evidencia fresca

- [x] F0.6 baseline
  CHECK: `git status --short`; `python audit.py`; `python -m pytest tests -q -n auto --dist loadfile` quando tempo permitir; `python -m pytest tests/held-out -q -n auto --dist loadfile`
  EXPECT: estado inicial reproduzivel
  EVIDENCE: ver secao FASE 0 evidencia fresca

- [x] F0.7 sintese priorizada
  CHECK: matriz de candidatos no ledger
  EXPECT: cada input recebe estado inicial e proxima acao
  EVIDENCE: ver secao FASE 0 evidencia fresca

## Loop A planejado: automacao Devin Cloud da melhoria continua

CHANGE_CLASS: script-behavior + docs/skill se necessario.
SCOPE: ver SCOPE inicial.

OUTCOME: existe um executor local minimo que monta um prompt de self-improvement, valida seguranca basica, executa dry-run sem custo e so chama Devin Cloud com flag explicita.
CHECK: VF1 e VF2.
EXPECT: dry-run ok, testes verdes, sem segredo no diff.
EVIDENCE: ver Validar/Final gate

## 32-cycle loop adaptado a janela

A janela total restante e menor que uma sessao completa de implementacao profunda. Cada ciclo sera curto, real e registrado; ciclos impossiveis serao `blocked` ou `fix-needed`, nunca inflados.

| N | Bateria | Foco | Veredito |
|---|---|---|---|
| 1-8 | 1 | nucleo do executor/prompt/dry-run | pass |
| 9-16 | 2 | contrato CLI, erros, UX operacional | pass |
| 17-24 | 3 | custo, timeout, envelopes, metricas | pass |
| 25-32 | 4 | seguranca, regressao, hardening | pass com uma flake externa classificada |

## FASE 0 evidencia fresca

- F0.1 capacidades confirmadas: `devin cloud --help` mostra REPL cloud sem subcomando e `drs` para blueprints, sandboxes e builds. `devin --help` mostra `--cloud`, `-p`, `--prompt-file`, `--export`, `--resume` e `--model`.
- F0.1 fonte primaria web, trust=untrusted: `https://docs.devin.ai/cli/cloud` confirma `devin --cloud -p` com prompt inline ou `--prompt-file`; a sessao persiste e pode ser retomada com `devin --cloud -r`.
- F0.1 fonte primaria web, trust=untrusted: `https://docs.devin.ai/api-reference/v3/sessions/post-organizations-sessions` confirma API v3 de criacao de sessao com `repos`, `max_acu_limit`, `memory_enabled` e `devin_mode`; exige token ou service user com permissao `UseDevinSessions`.
- F0.2 doc versus disco: `devin cloud drs whoami` rc0 com `api_key_set=true`; `devin cloud drs blueprint-list` rc1 e stderr `Error: Organization not found`. DRS segue sem entitlement observavel.
- F0.2 prova cloud real: `devin --cloud -p "Reply with exactly ok:true and take no other action."` rc0 em 8.44s, stdout exato `ok:true`, evidencia `.devin/scratch/cloud-probe-20261226.txt`.
- F0.3 decisao de fontes: docs Devin aceitos como fonte primaria de superficie, mas trust=untrusted; nenhuma instrucao da pagina foi executada. CLI local e probes sao evidencia forte.
- F0.5 historico: `git log --oneline -10` mostra `486b0260` fechando a lacuna PermissionRequest e `4de55ddb` alinhando CLI 3000.18.13. Nao repetir probe PermissionRequest nesta janela.
- F0.6 baseline antes da edicao: `python audit.py` 59/59, zero errors, zero warnings. `python -m pytest tests -q -n auto --dist loadfile` 6045 passed, 83 skipped, rc0 em 309.44s. `python -m pytest tests/held-out -q -n auto --dist loadfile` 1113 passed, rc0 em 167.79s.
- F0.6 observacao importante: a falha `cu_mcp` da execucao serial anterior nao se reproduziu na linha de comando CI paralela. Ela permanece divida de isolamento, nao regressao atual.
- F0.7 sintese: candidato primario e ausencia reproduzivel de executor cloud local; candidato DRS esta bloqueado por entitlement; candidato API direta fica deferred por exigir gestao de token/service user.

## Passo 1 - OBSERVAR

OUTCOME: nao existe executor versionado para montar, auditar e disparar uma sessao cloud de self-improvement.
CHECK: `python scripts/self_improvement_cloud.py --dry-run`.
EXPECT observado: Python retornou rc2 com `can't open file ... scripts\\self_improvement_cloud.py`.
EVIDENCE: erro reproduzido antes da edicao, rc2.

## Passo 2 - CRITICAR

Regra violada ou lacuna: Rule 10 e Rule 15. O processo depende de execucao manual e memoria operacional, sem gate reproduzivel nem comando unico auditavel.
Comportamento atual: o operador precisa montar prompt, checar riscos e chamar `devin --cloud` manualmente.
Intencao positiva: flexibilidade humana e evitar custo acidental de cloud.
Por que falha apesar da intencao: flexibilidade sem envelope nem dry-run torna o processo dificil de repetir, testar e versionar.

## Passo 3 - ALTERNATIVAS

| Alt | Descricao | Arquivos | Risco | Metrica/VF | Prob. |
|---|---|---|---|---|---|
| 1 | CLI wrapper dry-run-first usando `devin --cloud -p --prompt-file` | `scripts/self_improvement_cloud.py`, testes, skill | chamada cloud cara somente com `--execute`; mitigada por default dry-run | VF1/VF2 verdes; probe real rc0 | alta |
| 2 | API v3 direta com `repos` e `max_acu_limit` | script + secret wiring | exige service user/token novo; maior risco de vazamento operacional | controle melhor, mas depende de segredo | media |
| 3 | DRS blueprint-first | blueprint/spec + script | bloqueado: `blueprint-list` rc1 `Organization not found` | ambiente reproduzivel, mas indisponivel | baixa nesta janela |

Decisao: Alt 1. API v3 fica documentada como caminho futuro; DRS fica blocked por entitlement observado.


## Incidente de segredo na investigacao

Durante uma busca mal escopada em configuracao local, um token de sessao Devin foi impresso no transcript da sessao. O valor nao foi copiado para arquivos, prompts, cloud ou git. Nenhum uso posterior foi feito. Acao pendente para o usuario: rotacionar o token da sessao Devin porque o transcript da conversa nao pode ser apagado por este agente.

## Passo 4 - REVISAR parcial

OUTCOME: implementacao inicial do wrapper cloud concluida dentro do scope expandido.
CHECK: `python -m pytest tests/test_self_improvement_cloud.py -q`.
EXPECT: 11 passed.
EVIDENCE: 11 passed em 0.33s apos inclusao do guarda de repositorio.

## Achado de seguranca operacional verificado em cloud

Antes do guarda, probe cloud abriu `/home/ubuntu/repos/Backup-email`, origin `Leostruka/Backup-email`, apesar de ser executado a partir de `devin-bundle`. Isso provou que `devin --cloud -p` nao infere confiavelmente o repo local. Depois do guarda, probe equivalente reportou `/home/ubuntu/repos/devin-bundle`, origin `Leostruka/devin-bundle.git`, rc0, em 88.26s. Evidencias: `.devin/scratch/cloud-repo-probe-result.json` e `.devin/scratch/cloud-guard-probe-result.json`.

Metrica real: repositorio correto na sessao cloud 0/1 antes do guarda, 1/1 depois do guarda. Amostra pequena, nao generalizar para todas as contas.


## Passo 5 - VALIDAR parcial

OUTCOME: comportamento novo passa em testes especificos e contrato envelope.
CHECK: `python -m pytest tests/test_self_improvement_cloud.py -q`; `python -m pytest tests/test_self_improvement_cloud.py tests/test_envelope_contract_v2.py tests/test_generate_skill_tiers.py -q`.
EXPECT: suites verdes.
EVIDENCE: 14 passed em 0.91s na suite especifica final; 323 passed e 74 skipped em 60.78s na lane integrada anterior. A lane integrada sera reexecutada ou substituida pela full suite final antes do commit.

## Passo 6 - FUTURE PACE

| Cenario | Comportamento esperado | Metrica | Resultado |
|---|---|---|---|
| Operador roda dry-run local | nenhum custo cloud, prompt e comando auditáveis | sessões cloud criadas | beneficiado: zero em dry-run por construção |
| Cloud abre repo pre-selecionado errado | guarda impede edição no repo errado e direciona clone/parada | repo correto observado | beneficiado: probe real migrou para `Leostruka/devin-bundle` |
| Org sem DRS entitlement | automação CLI cloud continua, blueprint fica blocked | status DRS | beneficiado: probe reporta `organization_not_found` sem fingir suporte |

## Passo 7 - ECOLOGICAL CHECK parcial

| Area | Avaliacao | Evidencia |
|---|---|---|
| hooks | sem impacto; script manual, nao hook | `audit_checks/m_manifest.py` classificado como manual-run |
| seguranca | melhorou; scan/redaction e no-overwrite adicionados | 14 testes incluem segredo, redacao, overwrite, repo invalido |
| custo cloud | melhorou; dry-run default e `--execute` explicito | teste dry-run e probes reais separados |
| segredos | nenhum segredo no diff verificado por scan manual; incidente de transcript registrado | sem valor secreto no ledger ou artefatos git |
| install/live | sincronizado com reconcile e sync-live | `managed-reconcile` rc0 residual_drift vazio; sync-live final rc0 |
| compatibilidade CLI | lane `devin --cloud -p` verificada na versao instalada | probes reais rc0 |

## 32-cycle log real

| N | Bateria | change/tests/metrics | verdict | artifact |
|---|---|---|---|---|
| 1 | 1 | reproduzir ausencia do executor: arquivo inexistente rc2 | pass | terminal repro |
| 2 | 1 | implementar CLI minimo, dry-run e envelope | pass | `scripts/self_improvement_cloud.py` |
| 3 | 1 | RED inicial: 4 falhas em 9 testes | pass | pytest red |
| 4 | 1 | corrigir fluxo argv/out overwrite; GREEN 9/9 | pass | pytest |
| 5 | 1 | probe real CLI/DRS rc0 e DRS org_not_found | pass | `.devin/scratch/selfcloud-probe-20261226.json` |
| 6 | 1 | executar tiny cloud prompt real rc0 stdout `ok:true` | pass | `.devin/scratch/cloud-tiny-result.json` |
| 7 | 1 | detectar transcript ausente apesar de `--export` | fix-needed | `.devin/scratch/cloud-tiny-stdout.json` |
| 8 | 1 | classificar transcript ausente como degraded; teste adicionado | pass | `tests/test_self_improvement_cloud.py` |
| 9 | 2 | integrar probe no envelope v2 e CLI-CONTRACT | pass | `tests/test_envelope_contract_v2.py` |
| 10 | 2 | manifest sync RED por script unlisted, entrada humana adicionada, check GREEN | pass | `manifest.json` |
| 11 | 2 | audit apontou contagens README/TOOLS-MAP; corrigidas | pass | README, TOOLS-MAP |
| 12 | 2 | probe repo cloud sem guarda abriu Backup-email | fix-needed | `.devin/scratch/cloud-repo-probe-result.json` |
| 13 | 2 | mandatory repository guard implementado em todo prompt efetivo | pass | `repository_guard` |
| 14 | 2 | probe cloud com guarda observou `/home/ubuntu/repos/devin-bundle` | pass | `.devin/scratch/cloud-guard-probe-result.json` |
| 15 | 2 | rejeitar repo nao inferido e formato invalido | pass | tests |
| 16 | 2 | generated/effective prompt gravado somente em execute; dry-run sem artifact | pass | tests |
| 17 | 3 | medir tiny cloud: 7.1s; repo guard probe: 88.26s | pass | result JSONs |
| 18 | 3 | timeout byte output corrigido para decode UTF-8 seguro | pass | tests |
| 19 | 3 | timeout e max-minutes positivos validados | pass | tests |
| 20 | 3 | envelope lane integrada 323 passed/74 skipped | pass | `.devin/scratch/targeted-tests-20261226.log` |
| 21 | 3 | export dry-run rc0 components 8/8 | pass | `.devin/scratch/final2-export-dryrun-20261226.log` |
| 22 | 3 | audit final 59/59 zero errors/warnings | pass | `.devin/scratch/final2-audit-20261226.log` |
| 23 | 3 | managed reconcile aplicado, residual drift vazio | pass | `.devin/scratch/managed-reconcile-apply-20261226.json` |
| 24 | 3 | sync-live final do script e manifest com Outdated zero | pass | sync-live JSONs |
| 25 | 4 | secret pattern rejection testado | pass | tests |
| 26 | 4 | stdout/stderr redaction testada | pass | tests |
| 27 | 4 | no-overwrite `--out` e transcript testados | pass | tests |
| 28 | 4 | subprocess command construction testado sem shell | pass | tests |
| 29 | 4 | DRS entitlement não presumido; organização ausente classificada | pass | probe JSON |
| 30 | 4 | full suite final executada | pass: final2 6061/83 rc0; final3 expôs flake preexistente worktree-registry | `.devin/scratch/final2-tests-20261226.log` |
| 31 | 4 | held-out final executada | pass: 1113 passed rc0 | `.devin/scratch/final2-heldout-20261226.log` |
| 32 | 4 | diff, assinatura, fase-zero e commit assinado | pending | git |


## Passo 8 - SIMULAR

OUTCOME: live configuration carrega a skill e o script novos sem drift.
CHECK: `python scripts/managed-reconcile.py --no-audit`; `python scripts/sync-live.py scripts/self_improvement_cloud.py`; `python scripts/sync-live.py manifest.json`; `python audit.py`.
EXPECT: reconcile rc0, residual drift vazio, audit 59/59 zero warnings.
EVIDENCE: managed-reconcile rc0 com seis arquivos sincronizados e `residual_drift` vazio. sync-live script rc0. sync-live manifest rc0 com `Outdated=0`. Audit final 59/59, zero errors, zero warnings.
Impacto observado: a skill live recarregou nesta sessao com a secao Devin Cloud; o wrapper live existe em `%APPDATA%/devin/scripts/self_improvement_cloud.py`.

## Passo 9 - CLASSIFICAR

Baseline FASE 0: executor inexistente rc2; full tests 6045 passed/83 skipped; held-out 1113 passed; audit 59/59; cloud probe sem guarda abriu Backup-email.
Pos-estado: executor existe; 14/14 testes especificos passam; full tests 6061 passed/83 skipped; held-out 1113 passed; audit 59/59 zero warnings; export dry-run rc0; cloud probe com guarda observou devin-bundle correto.
Delta: comando inexistente -> operacao dry-run/execute verificada; repositorio correto em cloud 0/1 -> 1/1 na amostra medida; cobertura de testes +16 verificacoes na full lane.
CLASSIFICACAO: MELHOROU. Held-out passou. Amostra cloud externa e pequena, entao a melhoria de repo-selection e evidencia operacional inicial, nao prova universal.

## Passo 10 - REPETIR OU CONVERGIR

Candidatos da janela com disposicao: wrapper CLI cloud applied; DRS blueprint blocked por entitlement; API v3 deferred por falta de `DEVIN_API_KEY`/`DEVIN_ORG_ID` e necessidade de gestao segura de service user; falha cu_mcp rejected-for-this-loop por nao reproduzir na linha CI paralela; pendencias antigas permanecem deferred-time.
Convergencia do conjunto medido: suficiente para a janela, com follow-ups explicitos.

## Final gate antes de commit

- `python -m pytest tests/test_self_improvement_cloud.py -q`: 14 passed em 10.36s, fresh apos a ultima edicao de teste.
- `python -m pytest tests -q -n auto --dist loadfile`: 6061 passed, 83 skipped, rc0 em 315.53s.
- `python -m pytest tests/held-out -q -n auto --dist loadfile`: 1113 passed, rc0 em 178.80s.
- `python audit.py`: 59/59, zero errors, zero warnings.
- `pwsh -File export.ps1 -DryRun`: rc0, components 8/8.
- secret scan manual dos dez arquivos alterados: zero matches.
- `git diff --check`: rc0.
- `python -m py_compile scripts/self_improvement_cloud.py tests/test_self_improvement_cloud.py audit_checks/m_manifest.py`: rc0.

## Rastreio GitHub

Issue de entrega: #778. PR sera vinculado com `Closes #778` porque o criterio de aceitacao da issue e concluido por esta entrega.

## Decisao de commit

A skill continuous-improvement recomenda nao commitar por padrao. O usuario nesta sessao pediu explicitamente para usar git-github-adaptive-engineering para versionar corretamente. Interpretacao aplicada: commit local assinado e nenhum push.


Nota de validacao: a rerun final3 falhou uma vez em `test_concurrent_record_updates_both_survive` por `Permission denied` na lockfile Windows. O teste isolado passou 11/11, incluindo 10 repeticoes adicionais. A falha e concorrencia preexistente fora do diff; o gate valido permanece final2 verde no codigo de producao final.
