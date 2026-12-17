# api-bridge

validated_by: tests/test_api_bridge.py

OpenAI-compatible local API over the devin CLI (issue #478).

Devin exposes non-standard surfaces (`acp` stdio, `-p` print, cloud
sessions). Harnesses like opencode/hermes expect the conventional
chat-completions API. `bridge.py` translates between them and serves
on localhost or the LAN.

```bash
python extensions/api-bridge/bridge.py serve --port 8787          # loopback
python extensions/api-bridge/bridge.py serve --bind 0.0.0.0 \
    --token SHARED_SECRET                                          # LAN (auth required)
```

Options: `--port`, `--bind`, `--token`, `--devin` (CLI path),
`--workdir` (isolated cwd for prompts), `--timeout` (s, default 300),
`--concurrency` (max parallel backend calls, default 2 — extras queue).
`bridge.py doctor` verifies the backend one-shot (devin binary, model
inventory, port free) — non-zero exit on failure.
`bridge.py setup opencode|hermes|generic` prints the exact harness
config stanza; `--write PATH` merges provider.devin-local into an
opencode.json and refuses to clobber an existing block.
`--backend acp` upgrades the backend to a warm `devin acp` process:
`stream:true` then yields REAL incremental deltas and responses carry
real token usage (verified live: chunks arrive as the agent generates).
One process = serialized prompts; a fresh `session/new` per request
keeps the OpenAI contract stateless.

ACP sessions start in the CLI's current mode by default. In the observed
default `accept-edits` mode, an exec request emits a client-routed
`session/request_permission` request. The noninteractive bridge now fails
fast with an upstream permission error, terminates the poisoned ACP process,
and never auto-approves or echoes the editable command. Live proof: the same
harmless Python request returned the typed error in 2.624s instead of waiting
for the backend timeout. For explicit bot operation, `--acp-mode smart` calls
`session/set_mode` after every `session/new`; smart auto-approves actions the
model judges safe. Live proof in a generated guardrails home: one harmless
Python one-liner exec completed in 3.295s and returned `done` with real usage.
`--acp-mode bypass` is available for high-risk operator-controlled automation
and should not be exposed on a LAN without independent authorization controls.

### Lean config home

`--config-home PATH` sets `DEVIN_CONFIG_HOME` for backend child processes.
It is opt-in; normal sessions keep the user's full rules, skills, hooks,
and subagent profiles. This knob is verified on CLI 3000.17.20 and may be
CLI-version sensitive because `DEVIN_CONFIG_HOME` is not part of the
stable public config-file contract.

Use it for explicit lean bot operation. `init-lean-config` creates the
nested `DEVIN_CONFIG_HOME/devin/config.json` layout, refuses to overwrite an
existing config, and refuses to merge into a non-empty target `devin/` home:

```bash
python extensions/api-bridge/bridge.py init-lean-config lean-devin-config \
    --profile progressive-skills
python extensions/api-bridge/bridge.py serve --backend acp \
    --config-home lean-devin-config
```

The default `guardrails` profile copies only the preventive hook surface
(`PreToolUse` and `PermissionRequest`) plus secret-deny rules from the
current user config. It disables foreign config imports and, by default,
does not copy credentials, allow rules, skills, rules, or subagent profiles.
`--profile full-hooks` copies every hook event; `--profile empty` creates
bare `{"version": 1}` isolation and drops the preventive hooks too.

For role-specific bots, repeat `--agent NAME` (or use a comma-separated
value) to copy only selected subagent profiles into the generated home;
`--agents-source` selects the profile directory and defaults to the user
config's `agents/` directory. Generation validates names before writing,
rejects traversal/missing profiles, and refuses to overwrite an existing
`agents/` path. In a fresh one-word probe, guardrails measured 11,102 prompt
tokens and adding only `researcher` measured 11,137, a 35-token fixed cost.
Copying all 22 custom agents cost 908 prompt tokens after description
compression, so selective generation is the progressive subagent mechanism;
no separate agents-library retrieval layer is currently justified.

`--profile progressive-skills` keeps the same guardrails surface but copies
`skill-docs` into the active `skills/` scan path and copies the complete skill
corpus into sibling `skills-library/`, which the CLI does not scan or inject.
The active bot therefore pays only for the `skill-docs` discovery description,
while `skill_docs.py search/get` can still retrieve any library skill on
demand. `get` returns `base_dir` so supporting files resolve inside the
library, and `resolve` returns the best hit plus its body in one round trip.
Library skills are not native slash skills by default; the agent reads and
follows their bodies instead of copying them into the active scan path.

For workload-specific native access, repeat `--active-skill NAME` (or use a
comma-separated value) when generating the home. For example,
`--active-skill media-osint` copies that skill beside `skill-docs` while the
rest of the corpus remains inactive. This is generation-time activation, not
hot reload: in a controlled ACP probe, adding a large active skill increased
a fresh session by 453 prompt tokens but the already-open keyed session by
only 23 tokens from conversation growth. Create or reset the session after
changing the active scan path. In a fresh one-word probe the progressive
baseline measured 11,186 prompt tokens and adding active `media-osint`
measured 11,281, a 95-token fixed cost. Generation remains a snapshot:
create a fresh home after bundle updates.

Live functional proof used a sentinel skill present only in the inactive
library. With the original search-then-get instructions the ACP bot returned
the exact sentinel in 72.571s with 36,655 cumulative prompt tokens. After
adding `resolve`, a fresh equivalent probe returned the exact sentinel in
6.493s with 12,355 prompt tokens. This proves retrieval behavior, not a
universal latency guarantee; complex skills still cost whatever their bodies
and tools cost.

Local live probe, one-word ACP prompt with `swe-2-flash-medium` in an
empty workdir outside the repository: normal config used 28,120 prompt
tokens; a generated guardrails home used 11,101 prompt tokens on both
repeats, a 60.5 percent reduction. A full-hooks isolated home measured
11,259 prompt tokens. After eight discovery-description batches, normal
config measured 26,393 prompt tokens, guardrails measured 11,094 in the
comparable checkpoint, and progressive-skills measured 11,171. Progressive
access therefore cost only 77 prompt tokens over guardrails while preserving
deterministic access to all 199 library skills. After subagent-description
compression, normal config measured 25,936 prompt tokens. Copying the custom
agents into a generated guardrails home cost 908 prompt tokens (11,103 to
12,011), down from 1,370 before compression. Generation copied 199 skills in
0.748s and used 20,329,104 bytes in the measured home. These measurements
are prompt/model/runtime specific, but they show that copying preventive
hooks is not the token-cost driver. The savings come from excluding user
rules, skills, and custom profiles.
That is also the risk: project instructions are absent in the isolated
backend. Use least-privilege harnesses and explicit human review when
choosing this mode. The probe still authenticated through the existing user
credential file; `--config-home` does not move or copy credentials.

Hook loading evidence: a generated guardrails home was used in a live ACP
probe that attempted one harmless exec. The bridge failed the noninteractive
permission flow fast, and the copied `pre-exec-guard.py` hook fired first and
wrote a real `hookrun` metric with exit code 0. This proves hook loading, not
autonomous exec completion.

Keyed sessions (opt-in, ticket 05): clients that send only the current
message can pin continuity explicitly with the `X-Session-Key` header
(`[A-Za-z0-9._-]{1,128}`). A keyed prompt reuses its ACP session until
the idle TTL (`--session-ttl`, default 1800s) expires; stateless
requests (no header) never touch keyed sessions, and keyed sessions
never share a `sessionId` - the mapping is the leakage boundary.
`GET /v1/sessions` reports count/TTL/ages without exposing keys,
`POST /v1/sessions/<key>/reset` forgets a session (next prompt mints
fresh), `DELETE /v1/sessions/<key>` removes it (404 when absent).
Invalid keys are a 400, never a 502. Registry is capped at 256 keys
with oldest-idle eviction; a backend process restart drops every
mapping rather than crossing continuity.

`--backend internal` talks directly to the CLI's inference endpoint
(Connect+proto, `exa.api_server_pb.ApiServerService/GetChatMessage`) —
the same call `devin` itself makes. Unlike `-p`/`acp` it returns the
raw completion: **real `tool_calls` deltas** reach the harness, which
drives its own tool loop, plus incremental text streaming and real
usage. Server-sealed assistant state is stored and re-injected on
tool-result turns (see `INTERNAL-PROTOCOL.md`).

  - Auth: `windsurf_api_key` from `credentials.toml` (or
    `DEVIN_API_TOKEN` env); never logged.
  - **Fragility**: the protocol is undocumented and can break on any
    CLI update; product credential on a non-public endpoint —
    account/ToS risk is documented and accepted for local use only.
  - `--backend cli|acp` remain untouched fallbacks.

Endpoints:

- `POST /v1/chat/completions` — `{model, messages[], stream}`; each
  request spawns `devin -p` in an isolated `--workdir` so repo
  context does not bleed in. `stream:true` emits one delta + `[DONE]`
  (devin -p flushes once — no fake token chunks). `model` validated
  against the inventory; `"devin"` works as a compatibility alias.
- `GET /v1/models` — parsed from `devin models` at startup.
- `GET /` — self-describing surface (endpoints, model count, cap).
- `GET /health` — liveness.

Errors are OpenAI-shaped (`{"error": {message, type, param}}`):
400 invalid request / unknown model, 401 unauthorized, 502 upstream
or model failure, 504 backend timeout.

Unsupported generation params (`temperature`, `max_tokens`, `stop`,
`tools`, …) are accepted for client compatibility but surfaced
verbatim in the response `x-ignored-params` field — never silently
dropped.

CORS: `OPTIONS` preflight handled; `Access-Control-Allow-Origin`
echoes the request `Origin` (loopback/LAN data stays local — no
cross-network exposure added).

Consume from a harness, e.g.:

```bash
opencode --model local/devin --base-url http://127.0.0.1:8787/v1
```

Limits: devin is an agent, not a raw model — latencies are seconds,
not milliseconds; `usage` token counts are ~4-chars/token estimates
(no token surface on `-p`); multi-turn is flattened into a
transcript prompt. `cli` mode is honest about flushing once;
`--backend acp` (#489) delivers real incremental SSE + real usage;
`--backend internal` additionally delivers real `tool_calls`
round-trip (verified live: call proposed -> harness executes ->
sealed result turn -> final answer) at the cost of protocol
fragility. Conversation-keyed session reuse is implemented opt-in
via `X-Session-Key` on the acp backend (ticket 05).
