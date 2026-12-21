---
name: mcp-governance
description: Use when adding or auditing MCP servers, measuring tool-definition context cost, changing mcp_config.json, or deciding which servers stay active per task.
triggers: [user, model]
---

# MCP Governance

Every MCP server injects **all its tool definitions** into the system prompt
of every conversation — even when unused. Two "plug-and-play" servers can eat
a third of a 200k window before the first user message. Audit before adding;
keep only what earns its tokens.

**Principle:** MCP servers should be active only when a task needs them.
Default state: minimal or zero MCP servers. Enable on demand; disable when
done.

Rule of thumb: **tool count per server under 10-15** keeps tool-selection
accuracy above 90% (arXiv:2606.30317). A 5-tool server with huge descriptions
can still cost more than a 15-tool terse one — measure token cost, not just
count.

Tool-count tax evidence, extreme case: a WordPress MCP demo (media-osint
2026-12-20 card NmNaphX84vk) exposed a 117-tool menu on-screen ("the site's
menu": create-menu, update-menu, delete-menu, list-forms, create-cf7-form,
...). The exact count is unverified - externally the same product documents
41 tools (47 with WPML) - but even the conservative floor is ~3x the
accuracy threshold. Treat any menu above ~40 tools as a hard adoption
blocker regardless of feature appeal: every definition ships in the prompt
of every conversation, and selection accuracy degrades with menu size per
the same arXiv evidence. Narrow CRUD verb menus at this scale are a sign
the server was written for marketing demos, not for agent context budgets.

## Audit workflow

1. **List configured servers:**
   `python3 "{{APPDATA}}/devin/skills/mcp-governance/scripts/mcp-context-audit.py" --config mcp_config.json`
   Reports transport, command/url, static bloat risk. No tool calls made.
2. **Measure real tool counts:** `mcp_list_tools server_name="<srv>"`, save
   the JSON as `tools_<srv>.json`, then pipe it to the estimator:
   `python3 ".../scripts/mcp-context-audit.py" --tools tools_<srv>.json`
   Estimates token cost (chars/4) and flags >10-15 tools. Keep the dump in the
   project root, `.devin/`, `.devin/mcp-tools/`, or `%APPDATA%/devin/mcp-tools/`
   so `context-budget.py --full` can measure it offline.
   Optional estimate: add `--compare-code-mode --query <topic>` to compare
   direct loading with progressively filtered discovery. Intermediate scan
   volume is execution-side cost, not model context, and fixed adapter
   overhead is excluded.
3. **Decide:**

   | Signal | Action |
   |---|---|
   | Server unused in N sessions | Remove from `mcp_config.json` |
   | Tool count > 15 | Prefer narrower server or scope tools |
   | Token cost > 5% of window | Justify with concrete usage; else remove |
   | Untrusted server | Review code/permissions first; sandbox |

4. **Verify after removal:** re-run step 1; confirm fixed cost dropped with
   `python3 "{{APPDATA}}/devin/scripts/context-budget.py" --full --json`.
   The MCP tool-definition section is measured only for servers with local
   dumps; otherwise it is explicitly `unmeasured`, never zero.

## Lazy enablement workflow

1. **Classify each server:**

   | Classification | Criteria | Action |
   |---|---|---|
   | Always-on | Used in >50% of sessions, cost <3% of window | Keep |
   | On-demand | Specific task types (Jira, database, deploy) | Enable only for those tasks |
   | Rarely used | <10% of sessions | Remove; re-add when needed |
   | Never used | Configured but never invoked | Remove immediately |

2. **Disable temporarily:** move the server entry from `mcp_config.json` to
   `mcp_config.disabled.json`, restart session; move back when needed.
3. **Plugin installs:** `devin plugins info <name>` shows which MCP servers a
   plugin provides — factor that cost into keeping the plugin.
4. **Verify savings:** re-run
   `python3 "{{APPDATA}}/devin/scripts/context-budget.py" --full --json`.
   For a dump outside the discovery locations, pass it explicitly:
   `--mcp-tools <srv>=/path/to/tools_<srv>.json`.

Decision heuristic: task starts → needs MCP tools? NO → minimal servers
active. YES → enable only what's needed → audit cost → work → disable.

## Pin and drift-check (rug-pull defense)

A tool's description feeds straight into the agent prompt, so a swapped
server or a swapped tool description is prompt injection via supply chain
(the Invariant Labs "rug pull" demo). Pin once, check on a cadence and
before enabling a new server:

```bash
P={{APPDATA}}/devin/skills/mcp-governance/scripts/mcp-pin.py
python3 $P update --config mcp_config.json                 # write pins
python3 $P update --config mcp_config.json --tools gh=t.json --force
python3 $P check  --config mcp_config.json                 # exit 1 on drift
python3 $P scan   --config mcp_config.json --tools gh=t.json # initial poisoning scan
```

- Pins live in `<config-stem>.pins.json` next to the config; only
  structure is pinned (command, args, url, env/header key names) - never
  secret values, so credential rotation does not create noise.
- `--tools name=path` also pins the live tool list
  (name/description/input_schema from an `mcp_list_tools` dump). A
  description change with unchanged config is `tools_changed` - the
  rug-pull signal the config pin alone cannot see.
- `check` drift kinds: `added`, `removed`, `config_changed`,
  `tools_changed`. Investigate before `--force`-refreshing pins; a refresh
  you cannot explain is the attack succeeding.
- `scan` is a high-precision initial-metadata check for obvious instruction
  override, user deception, secret exfiltration wording, and hidden control
  characters. It also scans bounded plaintext decodings of Unicode-NFKC,
  percent-encoding, HTML entities, and base64 payloads. It omits payload text
  from output. A clean scan is not proof of safety; pin and least privilege
  still apply.

## Anti-patterns

- Keeping all servers always-on "just in case" — the #1 cause of MCP bloat.
- Auditing once and never again — servers grow tools over time.
- Adding servers without measuring before/after.
- Refreshing pins after drift without reading what changed first.
- Trusting tool count alone — check token cost.
- Skipping the trust review — MCP servers run with user permissions; evaluate
  architecture patterns/anti-patterns before adding.
- Treating MCP config as immutable — it's a living config.

## Source

Tool-count accuracy threshold: arXiv:2606.30317. Context tax framing: Matt
Pocock, "Context Windows Explained for Coding Agents".
