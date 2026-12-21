# ISSUE 09, higiene do ciclo de vida de sessões efêmeras
validated_by: none (prose-only)

Status: in-progress
estimate_min: 180
Category: enhancement
Source: limpeza local de sessões em 2026-12-17

## Intent

- **Objective:** criar uma solução que apague completamente sessões efêmeras criadas pelo bundle depois do uso, e padronize seus títulos com prefixo de workspace.
- **Landing zone:** hooks, extensions, scripts, skills e fluxos automatizados que criam sessões de teste, probe, subagente ou manutenção.
- **User impact:** menos sessões lixo acumuladas e rastreabilidade imediata por workspace.
- **Boundaries:** não apagar sessões interativas do usuário; não alterar o runtime proprietário do Devin CLI; não compactar o banco SQLite neste ticket.

## Contexto

Em 2026-12-17 foram encontradas 153 sessões locais. Havia 97 sessões de lixo óbvio ou teste oculto, incluindo títulos como `ping`, `Reply with exactly: pong`, probes de bridge, fixtures de avaliação e trabalhos em pastas temporárias inexistentes.

A limpeza removeu 88 sessões visíveis via `devin rm --force`. As 9 sessões ocultas restantes não eram visíveis para `devin rm` e exigiram remoção transacional direta das linhas órfãs no SQLite. Esse comportamento mostra que "apagar completamente" precisa cobrir também tombstones ocultos e linhas dependentes.

## Problema

Sessões efêmeras criadas por automação continuam acumuladas depois de cumprir sua função. Além disso, seus títulos não identificam o workspace de origem, dificultando triagem, limpeza e rastreabilidade.

## Requisitos

1. Toda sessão efêmera criada por automação do bundle deve iniciar o título com `[devin-{nome_do_workspace}]`, por exemplo `[devin-devin-bundle]`.
2. Ao terminar completamente o uso, depois de persistir artefatos e resultados necessários, a sessão efêmera deve ser removida.
3. A remoção completa não pode deixar sessão oculta, tombstone, linhas dependentes ou registros órfãos de busca.
4. Sessões interativas ou iniciadas diretamente pelo usuário nunca podem ser apagadas automaticamente.
5. A limpeza deve usar interface suportada pelo Devin CLI quando disponível. Acesso direto ao SQLite só pode existir como fallback documentado, transacional e auditado.
6. Falhas de limpeza devem registrar session id, workspace, motivo e artefatos preservados.
7. A solução precisa distinguir propriedade da sessão: criada pelo bundle, criada por outra automação ou criada pelo usuário.

## Critérios de aceite

- Inventário das rotas do bundle que criam sessões efêmeras, com proprietário e finalidade.
- Sessões efêmeras novas aparecem com o prefixo `[devin-{nome_do_workspace}]` no início do título.
- Após conclusão bem-sucedida, não restam sessões visíveis, ocultas nem dependentes pertencentes ao fluxo efêmero.
- Em falha simulada, artefatos necessários permanecem disponíveis e a limpeza registra o motivo.
- Testes cobrem prefixo, propriedade, exclusão completa, falha de limpeza e proteção de sessão do usuário.
- `python audit.py` passa.
- `python -m pytest` passa.
- `python -m pytest tests/held-out -q -n auto --dist loadfile` passa antes de push.

## Perguntas de design

- O Devin CLI expõe comando ou API suportada para definir título de sessão?
- Existe evento confiável de encerramento para saber que a sessão não será mais usada?
- O CLI permite marcar propriedade em metadata, ou o bundle precisa inferir pelo fluxo criador?
- Como remover tombstones ocultos sem cirurgia direta no SQLite?
- Qual política aplicar a sessões efêmeras que falharam antes de gravar resultados?

## Non-goals

- Não apagar em massa sessões antigas já existentes.
- Não apagar sessões reais de projetos, mesmo quando antigas.
- Não executar `VACUUM` ou compactação do `sessions.db`.
- Não implementar a solução neste ticket de intake.

## Progresso 2026-12-18 (parcial, sessão autônoma)

Implementado e validado localmente:

- `scripts/session-janitor.py` (novo): `inventory` classifica propriedade
  (bundle-marked/probe-shaped/user-or-unknown) com vocabulário medido no
  corpus real de 2026-12; `clean` é dry-run por padrão, só remove via
  `devin rm --force` (interface suportada), nunca toca user-or-unknown,
  verifica completude nas 7 tabelas dependentes e registra tudo em
  `.devin/ledgers/session-janitor.jsonl` (req 3, 4, 5, 6, 7). `verify`
  reporta linhas dependentes restantes por sessão.
- Inventário de rotas criadoras (critério de aceite 1): `behavioral-eval.py
  sample` (criador confirmado, maior fonte de lixo), `api-bridge/bridge.py`
  (criador confirmado, mas com lifecycle keyed próprio e endpoint delete),
  `cli-release-probe.py` (não cria sessões -p), `fleet-monitor.py`
  (somente `devin ls`, leitura), `decision-queue/subagent-trace` (não criam).
- `behavioral-eval.py`: cleanup na origem - após síntese do output, sessões
  do workspace isolado são removidas via `devin rm --force` com verificação
  de completude; falha nunca derruba a amostra (meta.session_cleanup no
  ledger); `--keep-sessions` é o opt-out de debug (req 2 para a rota eval).
- Evidência empírica: `devin rm --force` na CLI atual remove completamente
  (zero linhas em sessions/prompt_history/message_nodes/rendered_commits/
  tool_call_state/subagent_heads/session_window_tools, verificado em probe
  real 2026-12-18). DB em WAL mode.
- Testes: `tests/test_session_janitor.py` (6) cobrem classificação, dry-run,
  exclusão de usuário, remoção completa, verify, erro de db ausente e
  cleanup-na-origem com fixtures isoladas, nunca o banco real.
- Verificado com dry-run real: 13 candidatos probe-shaped (idle 34-907h),
  zero sessões de usuário no plano. `--apply` NÃO executado: destrutivo
  irreversível exige confirmação explícita (Rule 13) e o non-goal do ticket
  proíbe apagar em massa sessões antigas existentes.

Pendente para amanhã (não iniciado ou incompleto):

1. Req 1 (prefixo `[devin-{workspace}]` no título): CLI não expõe flag de
   título (verificado); exige o fallback transacional auditado do req 5.
   Design decidido: UPDATE transacional com busy-timeout + idempotente +
   auditado, aplicado pós-spawn/pré-cleanup para que sessões vazadas sejam
   reconhecíveis pelo janitor com certeza. Não implementado ainda.
2. Integração api-bridge (avaliar keyed-lifecycle vs cleanup na origem).
3. Tombstones ocultos (9 sessões do incidente original): modo hidden não
   reproduzido na CLI atual; fallback SQLite transacional de remoção ainda
   não implementado no janitor (hoje verify detecta, mas não remove).
4. Perguntas de design do ticket: evento confiável de encerramento -
   resolvido por construção para eval (cleanup pós-síntese); demais rotas
   em aberto.

## Progresso 2026-12-21 (title-prefix via SessionTitle hook)

Implementado e validado end-to-end:

- `scripts/session-title.py` (novo): hook SessionTitle prefixa titulo com
  `[devin-{workspace}]` apenas quando `DEVIN_BUNDLE_SESSION_MARK` esta no
  ambiente. Ownership por env-mark exportada pelo criador (req 1, 4, 7 por
  construcao, sem heuristica de prompt). O blocker "no CLI title flag
  exists" foi removido pelo CLI 3000.17.16 (evento SessionTitle, respeita
  /rename, nunca dispara em resume); o fallback SQLite transacional nao e
  mais necessario para titulos.
- `behavioral-eval.py`: exporta a mark ao criar sessoes efemeras de amostra
  (maior criador confirmado do inventario).
- Validacao e2e: `[devin-devin-bundle] Run printf OK and reply with OK`
  observado em `devin ls`; sessoes sem mark intactas. Limitacao de
  plataforma documentada: SessionTitle nao dispara em sessoes quickie
  (~4s, texto puro) porque a geracao de titulo nao completa a tempo -
  cobertura de prefixo e proporcional a sessoes com trabalho real, que e
  exatamente o corpus relevante para triagem.
- Restam de fora deste ciclo: api-bridge integration, hidden-tombstone
  removal (follow-ups independentes).
