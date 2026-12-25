# Devin CLI compatibility

validated_by: tests/validation/test_cli_3000_18_13_compatibility.py, tests/validation/test_cli_3000_18_2_compatibility.py, tests/validation/test_cli_3000_17_27_compatibility.py, tests/validation/test_cli_3000_17_20_compatibility.py, tests/validation/test_cli_3000_17_16_compatibility.py, tests/validation/test_cli_3000_16_16_compatibility.py, tests/validation/test_cli_3000_16_11_compatibility.py, tests/validation/test_cli_contract_doc.py

## Validated release (verified 2026-12-25, CLI 3000.18.13)

The bundle is validated against Devin CLI `3000.18.13` (see `data/bundle-identity.json`).

`data/bundle-identity.json` carries only the validated version; release notes for that version and intermediate CLI versions come from the Devin CLI changelog, with binary probes used when the packaged changelog lags.

## Verification cadence (verified 2026-12-22, CLI 3000.18.2)

This doc tracks `validated_cli_version` in `data/bundle-identity.json`.
Every section header is stamped with the CLI version it was checked
against (`verified <date>, CLI <version>`). Rule of maintenance: whenever
`validated_cli_version` advances, add a new `## <version> capabilities`
section covering every intermediate minor, and re-verify that each prior
adoption decision still holds. Owner: whoever bumps
`data/bundle-identity.json`; the rule is enforced by review — no audit.py
check exists for it yet (#531 tracks adding one).

## 3000.10.x capabilities (verified 2026-09-15, CLI 3000.10.27)

Capabilities added since 3000.6.x that interact with bundle surfaces, with the bundle's adoption decision:

| Capability | Decision | Rationale |
|---|---|---|
| GPT-6 Astra turn batching (3000.10.27) | not applicable | Provider-side model behavior (fewer turns, targeted commands); no config surface. Bundle policy is SWE-2-only. |
| `disabled_tools` (user `config.json`) | not adopted | Every tool in the surface is referenced by bundle skills/scripts (verified 2026-09-14: `notebook_*`, `browser_preview`, `write_to_process`, `kill_shell`, `get_output`, `ask_user_question`, `request_scope`, `mcp_*`, `read_subagent` all have refs). Disabling any would remove a documented capability. Revisit if a tool becomes provably unused. |
| `agent.compaction_threshold_tokens` (user config) | not adopted | No primary-source basis for a non-default value; the CLI default is context-window-based, and earlier compaction would only increase constraint-drop events that `constraint-pinning.py` must repair. |
| `PreToolUse` `tool_provenance` payload | adopted (passive) | Payload field, no config needed; hook scripts may consume it. Existing hook payloads remain compatible. |
| `web_search` in `permissions.allow/deny/ask` | not adopted | `allow` adds nothing (search was already auto-approved before 3000.10.x), `ask` adds friction, `deny` breaks research skills. |
| `/code`, `/smart`, `/bypass` mode commands | adopted (documented) | User-facing commands; nothing to configure. |
| Skills re-discovery after compaction; `.cursor/skills/` auto-load | adopted (passive) | CLI behavior; `.cursor/skills/` stays off because `read_config_from.cursor` ships `false`. |
| `agent.codex_tools` | not adopted | GPT-specific tool set; irrelevant under the SWE-2 model policy. |
| `shell.exec_shell` (beta) | not adopted | Bundle hook scripts are `python` invocations, shell-agnostic. |
| `DEVIN_REFUSAL_FALLBACK` env var | not adopted | Env var, not a `config.json` key; cannot be shipped via the config template. |

## 3000.18.13 capabilities (verified 2026-12-25, CLI 3000.18.13)

Capabilities and runtime contracts verified in `3000.18.13` (`ff4183aacc5a`) since `3000.18.2` (`b22fc24837bd`). The packaged `changelog/stable.mdx` inside the `3000.18.13` distribution still starts at `v3000.18.2` - no `3000.18.3` through `3000.18.13` sections exist, so intermediate patch releases are not changelog-tagged and binary/probe comparison is the contract evidence. Both install trees were preserved under `%LOCALAPPDATA%\devin\cli\_versions\`, making the comparison an exact byte diff of 270 files per tree: 13 differ, of which 2 are the expected binaries (`bin/devin.exe`, `libexec/devin-telemetry.exe`) and 11 are packaged docs. Hook, sandbox, subagent, computer-use, MCP and skills contract docs are byte-identical across the two trees.

| Capability | Decision | Rationale |
|---|---|---|
| Permission rule layering rewrite (`permissions.mdx` +10/-5) | documented | User config moved from the lowest precedence layer into layer 2 alongside session-level grants; explicit rule at a higher layer now overrides lower layers "including an `allow` overriding a `deny` or `ask`". Bundle permission assumptions were re-checked: hooks remain the enforcement surface and no bundle hook encodes the old five-layer ordering. |
| Smart mode review counts toward usage | adopted (passive) | New `Note` in `permissions.mdx`: automatic review of actions consumes usage even on otherwise free models. Relevant to cost telemetry interpretation, not to model pinning. |
| `show_timestamps` config key (user only) | documented | New additive key in `config-file.mdx`: shows `HH:MM` prompt timestamps in the transcript, default `true`. No bundle surface. |
| Claude settings hook import (`read-config-from.mdx` +17/-4) | not adopted | The CLI now imports `"hooks"` from `.claude/settings.json` family files, with an explicit warning that imported hooks run commands on the machine. Slash commands, subagents, plugins, permission rules and `.claude/rules/` are documented as not imported. The bundle ships `read_config_from.claude` as `false`, so nothing is imported here; documented because the foreign-config surface grew. |
| `/handoff` push semantics (`handoff.mdx` +7) | not applicable | `/handoff` now documents pushing unpushed branches and committing large uncommitted diffs (100 KB limit) after asking; push never uses force. Cloud handoff has no bundle consumer. |
| Plugin skill symlinks (`plugins/overview.mdx` +25/-7) | not adopted | One-folder-per-skill plugin layout may use symlinks inside a shared repo. The bundle distributes through install/export, not the plugin system. |
| `rules.mdx` plugin rules rewording (+3/-2) | documented | Plugin `AGENTS.md`/`rules/` shipping description reworded; no contract change. |
| `commands.mdx` reference update | documented | Reference wording changes only; no command surface diff observed in probes (`completion --help`, `doctor`, `help` byte-identical). |
| Additive `tool_provenance` in `PreToolUse` payloads | adopted (passive) | Hook capture probes show `PreToolUse` gained a `tool_provenance` object (example: `{"type": "skill", "name": "shell-safe", "path": "...SKILL.md"}`) attributing the call source. Purely additive: every other captured field set is identical to `3000.18.2`. Bundle hooks key on `tool_name`/`tool_input` and are unaffected. |
| Model catalog additive growth (62 to 63 families) | adopted (passive) | `devin models list` adds one family and widens column formatting. Pinned models re-verified present and free: `swe-2-1-max [262K context, Free]`, `swe-2-flash-high [262K context, Free]`. |
| Hook execution cwd follows project detection | documented | Probe accident turned evidence: a capture project nested inside another git repository had its hooks loaded but executed with the outer repository root as cwd, breaking relative hook command paths. Hook commands should use absolute paths or projects must not nest inside foreign git roots. |

Empirical evidence:

- Surface probe: `python scripts/cli-release-probe.py --out .devin/scratch/cli-3000.18.13-probe --version-label 3000.18.13` exited 0 with 12 probes; `autonomous-no-sandbox` is the expected nonzero entry. 31 of 36 comparable artifacts byte-identical to the `3000.18.2` probe; the 5 diffs are the version string itself, the additive model catalog, live session state (`ls-json` timestamps), and this repository's own computer-use skill description edit.
- Hook stdin capture: `all-captures.jsonl` snapshot in `.devin/scratch/cli-3000.18.13-probe/` contains 14 capture records across two non-interactive runs. Counts: `SessionStart` 2, `UserPromptSubmit` 2, `Stop` 2, `SessionEnd` 2, `SessionTitle` 2, `PreToolUse` 2, `PostToolUse` 2. Every event captured in both versions has an identical or additive-only field set. `PermissionRequest` did not fire in these two runs (no approval-requiring tool path was exercised in the outside-repo probe project), so its payload shape is covered only by the byte-identical hooks documentation - recorded as a residual evidence gap, not a regression.
- Packaged-tree byte diff: 270 files per tree, 13 differing (2 binaries + 11 docs), zero files added or removed; hook/sandbox/subagent contract docs byte-identical.
- First probe attempt failed inside the bundle repository because project detection resolves the outer git root - see the cwd row above.

Prior adoption decisions were re-reviewed against these probes. No carried decision required reversal in this alignment.

## 3000.18.2 capabilities (verified 2026-12-22, CLI 3000.18.2)

Capabilities and runtime contracts verified in `3000.18.2` (`b22fc24837bd`) since `3000.17.27`. The live stable changelog lists `v3000.18.2` (2026-12-22) immediately above `v3000.17.27`, so there are no intermediate stable release sections to cover. Feature statements come from the live stable changelog; contract statements are grounded in packaged-tree diffs and probes of the installed binary. The packaged changelog inside the installed `3000.18.2` distribution still only adds the `3000.17.27` notes, another instance of packaged changelog lag.

| Capability | Decision | Rationale |
|---|---|---|
| `computer` tool on macOS, Windows, and Linux | documented | New cross-platform built-in desktop-control surface. Every action except capabilities requires approval under `Computer(*)`; terminal text also needs the matching `Exec(...)` rule. `devin computer-use setup` exited 0 on this Windows host: 12 visible windows, 1920x1080 display, elevated process. The bundle's existing computer-use extension is not migrated or retired by this alignment. |
| `devin daemon autostart enable` and daemon restart man pages | not applicable | Autostart is documented for macOS and Linux only. On this Windows host `devin daemon autostart --help` exits 2 with `unrecognized subcommand`; the bundle has no daemon-autostart consumer. |
| `/handoff` push offer | documented | Cloud handoff can offer to push a branch when local work is not fully represented in the diff. This is a user-controlled prompt, not a bundle auto-push path; the no-push authorization boundary is unchanged. |
| Prompt timestamps and `show_timestamps` | adopted (passive) | Prompt rows now show local send time by default. `show_timestamps` is user-only and defaults true, so the bundle does not pin it; temporal auditability improves without config drift. |
| Full-screen image thumbnails with mouse capture | not applicable | Terminal UX behavior with no bundle hook, config, or migration surface. |
| Plugin manifest `hooks` field | not adopted | Now changelog-visible, but the bundle still distributes through install/export scripts rather than the plugin system. The isolated plugin fixture remains hook-free. |
| `optionalPlugins` glob strings | not adopted | Plugin requirement governance is outside the bundle distribution model. |
| `plugins uninstall` alias and `ls` aliases | documented | `devin mcp ls --help` exited 0 and canonicalized to `devin mcp list`; `devin plugins remove --help` exited 0. Aliases require no bundle migration because scripts use canonical subcommands. |
| `devin worker start` on Windows ARM64 | not applicable | Hidden worker/cloud surface with no bundle consumer. |
| Long-session `Request payload is too large` fix | adopted (passive) | Directly relevant to long-horizon loop reliability. No config or hook change. |
| Question persistence, background-command wake, mid-task message, and queued slash-command fixes | adopted (passive) | Long-horizon interaction reliability fixes. No config or hook change. |
| Faster reopening of long sessions and very large diffs | adopted (passive) | Memory and latency improvement for resumed sessions. No bundle surface. |
| Improved `deny` rules in Bypass and Autonomous modes | adopted (passive) | Safety semantics improved upstream. The local autonomous guard remains unchanged: `--permission-mode autonomous` without `--sandbox` exits 1 with `Error: --permission-mode autonomous requires --sandbox`. |
| Enterprise proxy precedence over user proxy | not applicable | No enterprise `system.json` proxy is part of the validated surface. |
| `.claude/CLAUDE.md` loaded as an always-on rule | documented | Upstream rule-loading change. This repository has no `.claude/CLAUDE.md`, and the bundle still ships `read_config_from.claude` as `false`; no foreign-config adoption decision changed. |
| External editor save fix | adopted (passive) | `Ctrl+G` text returns to the prompt instead of sending. UX correctness only. |
| macOS idle-sleep prevention during turns | not applicable | This validated host is Windows; no bundle surface. |
| `@` completion depth fix | adopted (passive) | File completion now reaches below ten folder levels after typing the containing folder. UX correctness only. |
| `devin rm ""` no-session match fix | adopted (passive) | Removes a dangerous match-every-session edge. The bundle does not script empty session ids. |
| `devin setup` preserves configured `theme_mode` | adopted (passive) | Config-preservation fix aligned with the bundle's pinned `theme_mode`. |
| `devin --continue --resume <id>` usage error | adopted (passive) | Invalid flag combinations now fail instead of silently ignoring `--resume`. |
| `SessionTitle` in print mode and `devin -p` transcript restoration | adopted (passive) | Empirically confirmed: SessionTitle fired in print, normal, and smart probes. Print-mode transcripts matter to non-interactive callee evidence. |
| List code-block rendering, non-Latin terminal titles, and unified help layout | adopted (passive) | Rendering and help-surface correctness. `devin --help` now groups commands by category and includes `computer-use`; machine consumers continue to use JSON outputs. |
| Hook event and payload contract | adopted (passive) | Live capture probes fired `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `Stop`, `SessionEnd`, and `SessionTitle` with the same field sets as the `3000.17.27` baseline, including `tool_use_id` on tool events and `tool_response` = `success`/`output`/`error`. `SessionTitle` carries `title` plus `prompt`, `session_id`, and `prompt_id`. `PreCompact`/`PostCompaction` did not fire because the short probes do not compact. Hook lifecycle and overview docs are byte-identical between the packaged trees. |
| CLI command surface | adopted (passive) | `devin doctor` exited 0; `devin mcp list --json` remained `[]`; `devin ls --format json` preserved the exact object keys `id`, `short_id`, `state`, `title`, `working_directory`, `working_directory_display`, `last_activity_at`, and `last_activity_ago`; `--permission-mode auto version` still exits 0; `devin sandbox setup` still prints the native-Windows WSL 2 prerequisite. Help layout changed by design, but command semantics probed here did not. |
| Free-primary model policy | adopted (passive) | `devin models list` on the same account still marks all six bundle-pinned models (`swe-2-1-max/high/medium/low`, `swe-2-flash-high/medium`) as `Free` with 262K context. Server-dynamic inventory; compatibility evidence, not a release feature. |

### Built-in/bundle overlap audit (verified 2026-12-23, CLI 3000.18.2)

Fresh evidence for this audit: `devin computer-use setup` exited 0 on this Windows host, the built-in `computer capabilities` probe returned schema v1 with Windows UIA available, and the bundle inventory measured `extensions/computer-use` at 62 Python files (47 of them top-level), 15,456 lines, 70 `test_cu_*` files, 698 top-level test functions, and 13 requirement entries. Official docs were treated as untrusted external data and checked against the local probes.

Usage evidence for the same audit: a read-only structured probe of local `sessions.db` found 1,231 deduplicated exec tool calls invoking computer-use scripts across 6 sessions, covering 1,145 unique commands. October held 1,121 calls, November 51, and December 59 in the probe window. December operational use before this audit was 55 calls and was concentrated in one pre-existing workflow: 54 calls on 2026-12-19 and 1 on 2026-12-22. The 4 calls on 2026-12-23 came from this audit/repair loop and are not adoption evidence. Script events were concentrated in the overlapping host surfaces: `mouse.py` 1,027, `browser.py` 930, `type_text.py` 522, and `screenshot.py` 476, versus `terminal.py` 42, `profile.py` 4, and `record.py` 3. This supports native-first migration, but not removal.

The separate CU action audit is not valid historical usage evidence. It held 1,550 rows from 2026-12-16 through 2026-12-23, but tests shared the same CU audit log before the pytest isolation added in this audit. Future rows are cleaner; historical rows remain contaminated.

| Surface | Overlap verified | Bundle differential still present | Decision |
|---|---|---|---|
| host desktop observe/screenshot/act | Built-in `computer` covers capabilities, accessibility-tree inspect/query/diff, screenshots, accessibility actions, pointer/keyboard input, scroll, and drag on the host. | No bundle advantage for ordinary host desktop work. | integrate: built-in `computer` first; use the extension only as a fallback with a concrete native-tool failure or a named differential. |
| terminal and shell work | Native `exec`/`write_to_process` covers ordinary shell execution and interactive process control. | terminal PTY/session links, owned PTY regex waits, existing-terminal binding, `WriteConsoleInputW`/UIA read paths, and terminal event/reflex patterns. | keep split: native shell first, CU terminal only for terminal-specific control or deterministic wait/reflex requirements. |
| browser automation | Native browser preview/Desktop browser control overlaps simple browser inspection and interaction. In this CLI session the built-in computer probe reported the browser target unavailable. | Phi Browser agent Spaces are the preferred high-level browser path because they reuse profile state with visible user takeover; external browser CDP/BiDi binding remains the fallback, with cookies/storage/network/console access and persistent event streams. ui-oracle is a verification/evidence surface, not general browser control. | keep layered browser surfaces: native visual control for simple cases, phi-browser first for real browser automation, CU browser as fallback, ui-oracle for evidence-bound assertions. |
| visual proof | Built-in screenshots cover static rendered-state evidence. | recording/contact sheets for transient behavior, WGC occluded-window capture, OCR text-to-coordinates, hint overlays, and scoped/background channels. | keep differentials; use native screenshot for ordinary proof. |
| OS control | Native `exec` overlaps simple process execution. | system-control remains a structured/consent boundary with exact JSON status, one-shot confirmations, owned sessions, process/service inventory, event streams, and hash-verified copies. | keep split: native `exec` for ordinary shell work, system-control for structured or consent-bound operations. |
| overflow evidence | Built-in `tool_response.overflow_path` already preserves overflow outside context. | output-evidence remains justified because it redacts before persistence, deduplicates, indexes FTS, and supports durable bounded recall. Local measurement on 2026-12-23: 241 exec entries, 13.8 MiB content plus about 18 MiB FTS index across 4 sessions; the native overflow directory for the same period held about 309 MiB in 13,392 files without FTS or bundle redaction policy. | integrate/monitor: do not remove without user decision; evaluate retention/cost separately. |
| isolation and devices | CLI sandbox overlaps only process-level isolation and requires WSL on Windows. | QEMU/full-desktop guests, container targets, ADB/Android attach, device leases, and physical-input confirm substrate. | keep as experimental/differential; current machine probes did not prove operational QEMU/ADB utility, so no removal or expansion decision. |
| persistent memory | Packaged CLI 3000.18.2 docs show no persistent cross-session memory/retrieval feature; the only memory hits are model-family configuration recall and hook context examples. | `devin-memory` provides scoped FTS5 memory, activation provenance, proposals, session distillation, and recall hooks. | persistent memory remains a bundle differential. keep; no overlap-driven change. |
| continuation loops | native `/goal` overlaps `afk-loop` at the objective-continuation UI level and pauses after 50 turns. | `afk-loop` remains the file-based DAG path over local Markdown issues with blocking relationships and unattended selection. | keep split: use `/goal` for simple continuation, `afk-loop` for DAG execution. |
| plugin distribution | plugin distribution overlaps the bundle installer for skills, hooks, rules, and MCP payloads. | The bundle has custom install/export/reconcile machinery; `devin plugins list` shows no plugins installed on this host, and migration is unproven. | defer migration; do not duplicate distribution paths. |
| MCP configuration | User/project/local MCP scopes are native, and stdio MCP command entries are valid CLI configuration. Live probe on 2026-12-23 lists `poe2-oracle` as a stdio user-scope server. | Bundle validation now accepts command/args/env stdio entries and `http`/`sse` remote transport; live-only user additions are not managed drift. | integrate ownership semantics; decide separately whether export should include user-scope servers. |
| web research and scraping | Native `web_search` and `webfetch` overlap simple search and page retrieval. | credential-free YouTube/RSS reach, whitelisted channel policy, structured HTML scraping, bounded feed/transcript extraction, and reproducible local research CLIs. | keep split: native web tools for simple retrieval, bundle research surfaces for channel policy or structured extraction. |
| session lifecycle hygiene | Native `devin ls` and `devin rm` expose inventory and deletion primitives. | session-janitor classifies ownership before using native deletion, defaults clean to dry-run, writes an audit ledger, and verifies dependent-table cleanup. | keep complementary automation; do not replace the janitor with raw deletion commands. |
| context pressure and fixed cost | Native compaction payload fields expose real usage only at compaction lifecycle points. | context-budget measures fixed prompt cost before a session, while context-pressure estimates cumulative pressure across tool outputs. | keep split; native lifecycle fields can calibrate the estimators but do not replace them. |
| external agent integration | Native `devin -p` and `devin acp` are CLI/stdio agent surfaces. | api-bridge adapts the CLI rather than replacing it, exposing OpenAI-compatible HTTP for external harnesses with auth, concurrency, lean config, and real ACP streaming options. | keep complementary adapter; no overlap-driven change. |
| core capture/input primitives | Built-in `computer` covers ordinary host screenshots, accessibility targeting, clicks, typing, keys, scroll, and drag. | The CU primitives still carry profiles, hints, scoped backends, diagnostics, and fallback implementations used by the rest of the extension. | integrate native-first; core input/capture primitives remain fallback infrastructure, not removal candidates today. |
| agent-desktop backend | Built-in `computer` covers host accessibility-tree observe/act across the supported CLI platforms. | No verified host differential on this machine; the external binary is absent, and the sessions probe found no direct execution. | agent-desktop is a deprecation candidate; removal or archival requires explicit user decision. |
| niche CU backends and daemons | CLI sandbox and native tools do not cover device targets, isolation backends, WGC/OCR pipelines, task runners, or event daemons. | The probe found zero direct exec invocations for the niche CU CLIs. QEMU, adb, and agent-desktop are absent on this host; Docker is present. Library-internal use is not measured by that probe. | defer removal or expansion; require runtime evidence before investing further. |
| external MCP wrapper | Built-in `computer` is harness-internal and is not exposed as an MCP server. | `mcp_server.py` exposes a subset to MCP-capable IDEs, but no live registration references it; its diagnose/terminal dead wires were repaired in this audit. | external MCP wrapper remains unproven, not redundant; keep/deprecate/remove requires explicit user decision. |

No deprecate/remove action is authorized by this audit. The immediate adjustment is routing: native built-ins first for equivalent host work, bundle extensions only for verified differentials. Registry outcome: the computer-use category verdict is complement, with agent-desktop deprecation and all removal/archival decisions explicitly deferred to the user.

Empirical compatibility evidence 2026-12-22 on the installed `3000.18.2` binary:

- Probe artifact root: `.devin/scratch/cli-3000.18.2-probe/`. Surface summary `surface-probe-summary.json` records 12 probes, no timeouts, and the single expected `autonomous-no-sandbox` rc=1 with the exact designed guard error.
- Additional surface probes: `3000.18.2-computer-use-setup.stdout.txt` records rc=0 readiness with 12 windows on a 1920x1080 display and an elevated process; `3000.18.2-daemon_autostart_--help.stderr.txt` records rc=2 on Windows; `3000.18.2-mcp_ls_--help.stdout.txt` records the `ls` alias help as `devin mcp list`.
- Packaged docs diff: `packaged-share-diff-17.27-vs-18.2.txt` records 248 files in the `3000.17.27` tree, 268 in the `3000.18.2` tree, 231 byte-identical, 17 changed, 20 added, and 0 removed. Hook, sandbox, subagent, permissions contract docs byte-identical. The changed files are the packaged changelog and man pages; added files are daemon autostart/restart man pages.
- Binary hashes: `binary-sha256.txt` records `3000.17.27` sha256 `78934ca8f2d1c69a3ca72fda9e0190dde395fba9c7e96965788bf19e11e2f9e6` size 261057208 and `3000.18.2` sha256 `78fe0870b2388bc1d8931a599b3e55611ba4acf1c47d309797fc40d242db1750` size 266906296.
- Hook stdin capture: `all-captures.jsonl` contains 19 capture records across three non-interactive runs. Counts: `SessionStart` 3, `UserPromptSubmit` 3, `Stop` 3, `SessionTitle` 3, `SessionEnd` 3, `PreToolUse` 2, `PermissionRequest` 1, `PostToolUse` 1. SessionTitle fired in print, normal, and smart probes. Run outputs `print-3000.18.2.stdout.txt`, `normal-tool-3000.18.2.stdout.txt`, and `smart-tool-3000.18.2.stdout.txt` all ended with `OK`; normal mode produced the expected non-interactive PermissionRequest rejection before answering.
- Validation after the alignment edit: the new versioned test first failed 4/12 before the doc/pin work and 1/12 on the pin invariant after the doc edit. After the pin bump, `python -m pytest tests/validation/test_cli_3000_18_2_compatibility.py tests/validation/test_cli_3000_17_27_compatibility.py tests/validation/test_cli_contract_doc.py -q` passed 27/27; `python -m pytest tests/test_session_title_hook.py -q` passed 8/8; `python -m pytest tests -q -n auto --dist loadfile` passed 5958 with 83 skipped; `python -m pytest tests/held-out -q -n auto --dist loadfile` passed 1113; `python audit.py` finished with 0 errors and 0 warnings; `python scripts/managed-reconcile.py` synced the five drifted managed files and ended with zero residual drift; `pwsh -File export.ps1 -DryRun` exited 0 with only the expected dirty-work regression hazard for uncommitted compatibility files.
- Prior-version install trees remain available under `%LOCALAPPDATA%\devin\cli\_versions\`, so the `3000.17.27` to `3000.18.2` comparison is a byte comparison of installed trees rather than a cross-host inference.

Prior adoption decisions were re-reviewed against the byte-identical hook, sandbox, permissions, configuration, plugin, and subagent packaged docs plus the probes above. No carried decision required reversal in this alignment.

## 3000.17.27 capabilities (verified 2026-12-21, CLI 3000.17.27)

Capabilities and runtime contracts verified in `3000.17.27` (`42de450d5a72`) since `3000.17.20`. The stable changelog documents `3000.17.27` (2026-12-20) with two Windows fixes and no feature entries: empty console windows no longer flash while background telemetry runs, and exiting or unloading an idle session no longer overwrites recent sessions' last-active timestamps. No `3000.17.21` through `3000.17.26` stable sections exist; as in the `3000.17.20` episode, intermediate build numbers are not tagged stable releases, so binary probes are the contract evidence.

| Capability | Decision | Rationale |
|---|---|---|
| Windows console-flash fix | adopted (passive) | Telemetry no longer flashes console windows on Windows. No config surface; host-level behavior improvement. |
| Session last-active timestamp fix | adopted (passive) | Exiting or unloading idle sessions no longer clobbers `last_activity_at` in the session list. Relevant to session-janitor accuracy but requires no bundle change. |
| Plugin manifest `hooks` field (three shapes: string, list, exclusive-paths object) | not adopted | New in packaged `extensibility/plugins/overview.mdx`. The bundle distributes through install/export scripts, not the plugin system; the isolated `devin-plugin-prototype` fixture declares no hooks. Revisit if the bundle ever ships as a plugin. |
| `creating-skills.mdx` subagent-nesting notes removed | documented | The two `Note` blocks about subagent skills not spawning nested subagents were dropped from the packaged docs (-6 lines, no replacement text). The dispatching-parallel-agents contract does not depend on those notes; skill `subagent: true` semantics are unchanged in practice. |
| `otel.mdx` token-attribute reduction | not applicable | The `devin.token.usage` metric row and the `input_tokens`/`output_tokens`/`cache_read_tokens` attributes on `api_request` were removed from the packaged telemetry reference. The bundle has no OTLP consumer (verified 2026-12-21: no otel/opentelemetry reference in config.json, hooks.v1.json, scripts/, data/). |
| Hook event and payload contract | adopted (passive) | Live capture probes on the installed binary fired `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `Stop`, `SessionEnd`, and `SessionTitle` with field sets byte-identical to the `3000.17.20` baseline (including `tool_use_id` on tool events and `tool_response` = `success`/`output`/`error`). `PreCompact`/`PostCompaction` did not fire because short probes do not compact, same caveat as the `3000.17.20` round. Hook lifecycle/overview docs are byte-identical between the two packaged trees. |
| CLI command surface | adopted (passive) | `devin doctor`, `devin mcp list --json`, `devin rules list`, and `devin sandbox setup` outputs are byte-identical across the two installed binaries. `devin --help` and `devin completion --help` differ only in the executable-name case artifact (`devin.exe` vs `devin.EXE`). `devin ls --format json` preserves the exact object shape (`id`, `short_id`, `state`, `title`, `working_directory`, `working_directory_display`, `last_activity_at`, `last_activity_ago`). `skills list`/`ls` differences are environmental (bundle/session state changed since 2026-12-15), not CLI drift. |
| Free-primary model policy | adopted (passive) | `devin models list` on the same account still marks all six bundle-pinned models (`swe-2-1-max/high/medium/low`, `swe-2-flash-high/medium`) as `Free` with 262K context. Server-dynamic inventory; compatibility evidence, not a release feature. |
| `devin -p` piped stdin + smart-mode approval | adopted (passive) | `printf 'Reply exactly: OK' | devin -p --respect-workspace-trust false --model swe-2-1-low` exited 0 printing exactly `OK`. With explicit `--permission-mode smart`, a bounded `printf` exec probe was auto-approved and executed, output `OK`. Without the flag, non-interactive default mode emitted `PermissionRequest` and rejected the command, matching the `3000.17.20` normal-mode baseline. |
| Sandbox and autonomous mode guard | adopted (passive) | `--permission-mode autonomous` without `--sandbox` exits 1 before session start with `Error: --permission-mode autonomous requires --sandbox`, unchanged. `--permission-mode` possible values unchanged: normal, accept-edits, smart, dangerous, autonomous. |

Empirical compatibility evidence 2026-12-21 on the installed `3000.17.27` binary:

- Probe artifact root: `.devin/scratch/cli-3000.17.27-probe/`. Surface summary `surface-probe-summary.json` (12 probes; the single `autonomous-no-sandbox` nonzero exit is the designed guard, rc=1 with the exact expected error message).
- Packaged docs diff: `packaged-share-diff-17.20-vs-17.27.txt` — 248 files per tree, 237 byte-identical, 11 changed; `packaged-docs-diff-detail-17.20-vs-17.27.txt` records content diffs. Hook, sandbox, subagent, permissions contract docs byte-identical (the `permissions.mdx` change is a title-case edit only).
- Binary hashes: `binary-sha256.txt` — `3000.17.20` sha256 `5172006297ef...` (matches the value recorded in the `3000.17.20` round, confirming the `_versions` trees are the genuine installed binaries), `3000.17.27` sha256 `78934ca8f2d1...`, sizes 260999864 vs 261057208 bytes.
- Hook stdin capture: `project/.devin/captures.jsonl` (snapshot `all-captures.jsonl`); per-run stdout/stderr preserved as `print-3000.17.27.*`, `smart-tool-3000.17.27.*`, `smart2-3000.17.27.*` in the probe project directory.
- Both prior-version install trees were preserved by the CLI under `%LOCALAPPDATA%\devin\cli\_versions\` (`3000.17.16`, `3000.17.20`, `3000.17.27`), which made the byte-diff methodology exact rather than comparative-across-hosts.

## 3000.17.20 capabilities (verified 2026-12-15, CLI 3000.17.20)

Capabilities and runtime contracts verified in `3000.17.20` (`5f23852263c1`) since `3000.17.16`. The GitHub release was published on 2026-12-14 and its body links to a `3000.17.20` changelog anchor, but the live stable changelog fetched on 2026-12-15 still started at `3000.17.16`. The packaged changelog inside the `3000.17.20` distribution adds the `3000.17.16` notes and also has no `3000.17.20` section. The feature table below therefore separates documented evidence from binary and local-probe evidence instead of treating the missing changelog as proof of an empty release.

The public GitHub tags `3000.17.16` and `3000.17.20` both resolved to commit `eb11ea01cfa276b37cf1ffb00cca7dd097fdb5f9` when queried on 2026-12-15, while the installed binaries differed. SHA256 was `8aeda4c383558128cfbe2b903ffecae715a182bf7e5cc2d62a8350b7ea6d6e72` for the `3000.17.16` Windows binary and `5172006297ef08b1a0417ff9b53b79db19f511b81b398e2fd0408d94be82a35c` for the `3000.17.20` Windows binary. This means the public repository tag comparison is not sufficient evidence about the shipped binary.

| Capability | Decision | Rationale |
|---|---|---|
| Enterprise `system.json` proxy precedence | adopted (passive) | Packaged docs changed the failure mode: the enterprise proxy takes precedence and a user-level `proxy` block is ignored, rather than making startup fail when both exist. The bundle ships no proxy block, so there is no migration. No machine-wide policy probe was run because `C:\ProgramData\Devin\system.json` is an administrator-owned host surface. |
| Packaged documentation catch-up for `3000.17.16` features | documented | The `3000.17.20` packaged docs now include `SessionTitle`, `PreCompact`, handoff before PR creation, credential-file omission, MCP registry fetch detail, plugin `#subdir` install, `devin ls` side-effect avoidance, OSC 7577, first-turn export/debug completeness, and mouse click cursor positioning. These were already covered by the live `3000.17.16` changelog and require no new bundle action. |
| CLI command surface | adopted (passive) | `devin doctor`, `devin models list`, `devin ls --format json`, `devin rules list`, `devin mcp list --json`, `devin completion --help`, and `devin --help` outputs were byte-identical between the installed `3000.17.16` and `3000.17.20` binaries on the same host/account, except the expected version strings and the embedded `devin-cli` skill path in `skills list`. |
| Free-primary model policy | adopted (passive) | `devin models list` was byte-identical across the two installed binaries on the same account and still marked the SWE-2.1, SWE-2, and SWE-2 Flash non-lightning entries used by the bundle as `Free`. Model inventory is server-dynamic, so this is compatibility evidence, not a `3000.17.20` feature claim. |
| Hook event and payload contract | adopted (passive) | Smart-mode and normal-mode print probes captured unchanged field sets for `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `Stop`, `SessionEnd`, and `SessionTitle`. `tool_use_id` remains present in tool-related payloads; `tool_response` remains `success`, `output`, `error`; `SessionTitle` carries `title`, `prompt`, `session_id`, and `prompt_id`. |
| `devin -p` piped stdin | adopted (passive) | `printf 'Reply exactly: OK' | devin -p --respect-workspace-trust false --model swe-2-1-low` exited 0 and printed `OK`. Smart mode auto-approved a bounded `printf` probe; normal mode emitted `PermissionRequest` before the expected non-interactive rejection. |
| Sandbox and autonomous mode guard | adopted (passive) | `devin --permission-mode autonomous -p ...` without `--sandbox` exits 1 before session start with `Error: --permission-mode autonomous requires --sandbox`, unchanged from `3000.17.16`. `devin sandbox setup` exits 0 while printing the native-Windows WSL 2 prerequisite. |
| Official lifecycle event count | documented | The `3000.17.20` hooks overview names ten documented lifecycle events in its table. The bundle's "eleven supported events" wording counts the additional `PostCompact` compatibility hook documented in the changelog alongside canonical `PostCompaction`. Claude-format `Notification` and `SubagentStop` declarations are tolerated compatibility behavior, not extra rows in the official native-event table. |

Empirical compatibility evidence 2026-12-15 on the installed `3000.17.20` binary:

- Probe artifact root: `.devin/scratch/cli-3000.17.20-probe/`. The surface summary is `surface-probe-summary.json`; per-command stdout/stderr files use `<version>-<probe>.<stream>.txt`.
- Packaged docs diff: `packaged-share-diff.txt` shows 10 differing files under `share/`: `changelog/stable.mdx`, `enterprise/system-config.mdx`, hook lifecycle/overview docs, MCP configuration, plugin overview, handoff, command reference, config-file reference, and `man/man1/devin.1`. `packaged-docs-diff-detail.txt` records the content diff. Hook, sandbox, subagent, permissions, plugin, MCP, and command contract docs not listed there were byte-identical.
- Binary string triage: `strings-added-3000.17.20.txt` and `strings-removed-3000.17.20.txt` preserve the raw added/removed string sets. Direct term counts showed no meaningful contract delta for `sidekick`, `Local Fusion`, `/fusion`, `/billing`, `SubagentStop`, `Notification`, `updatedInput`, `SessionTitle`, `context_usage_percent`, workspace/session storage terms, or browser-preview terms. These are binary evidence only, not release-feature claims.
- CLI surface probes: `devin doctor` passed 3/3 with 27 custom subagent profiles on both versions; `devin ls --format json` preserved the object shape; `devin mcp list --json` returned `[]` with exit 0; `devin completion --help` still documents bash, zsh, fish, and PowerShell; `devin sandbox setup` produced the same native-Windows WSL 2 prerequisite text on both versions.
- Hook stdin probe: the capture hook registered for `SessionStart`, `UserPromptSubmit`, `PermissionRequest`, `PreToolUse`, `PostToolUse`, `Stop`, `SessionEnd`, `SessionTitle`, `PreCompact`, and `PostCompaction` wrote `project/.devin/captures.jsonl` plus the per-run copies `smart-tool-captures.jsonl` and `normal-tool-captures.jsonl`. `PreCompact did not fire` because the short probe did not compact; `PostCompaction` did not fire for the same reason. No field regression was observed in the events that did fire.
- Print probes: `print-3000.17.20.stdout.txt` contains exactly `OK`; `smart-tool-3000.17.20.stdout.txt` contains `OK`; `normal-tool-3000.17.20.stderr.txt` records the expected non-interactive permission rejection. `3000.17.20-autonomous-print.stderr.txt` records the sandbox requirement.
- Validation during this alignment is recorded in `.devin/ledgers/devin-cli-newversion-media-osint.md` under G7/G8. The pin was advanced only after the documentation and regression-test evidence existed.

Prior adoption decisions were re-reviewed against the byte-identical CLI surface outputs, hook probes, packaged docs diff, and permission/sandbox probes above. No carried decision required reversal in this alignment.

## 3000.17.16 capabilities (verified 2026-12-10, CLI 3000.17.16)

Capabilities and runtime contracts verified in `3000.17.16` (`fd34b432f577`) since `3000.16.16`. The live stable changelog lists `v3000.17.16` immediately above `v3000.16.16`, so there are no intermediate stable release sections to cover. The packaged changelog inside the installed `3000.17.16` distribution still starts at `3000.16.16`, and the packaged lifecycle-hook page still omits both `SessionTitle` and `PreCompact`; the feature list below therefore comes from the live stable changelog and live lifecycle documentation, while contract statements are grounded in binary probes.

| Capability | Decision | Rationale |
|---|---|---|
| `SessionTitle` hook event | documented, not adopted | Verified empirically: the event fired once per new local session with `title`, `prompt`, `session_id`, and `prompt_id`. Live documentation says `hookSpecificOutput.sessionTitle` replaces the generated title, preserves `/rename`, trims at 80 characters, and does not fire in cloud sessions. The bundle has no title rewrite policy or ticket-number convention, so no hook is shipped. Local schema allowlists now recognize the event so a future project hook is not rejected as unknown. |
| `PreCompact` payload fields `context_usage_percent`, `context_tokens`, `context_window_size` | documented, not adopted as a trigger | Official changelog evidence only; no compaction-trigger probe was run. These exact fields can calibrate future compaction observability, but `PreCompact` fires after the compaction decision. `compact-gate.py` must continue deciding before compaction from its own pressure signal. |
| Mouse click cursor positioning with `/mouse on` | adopted (passive) | Terminal UX behavior; no bundle config surface. |
| Program Resume Protocol (OSC 7577) | documented | Terminal integration for compatible terminals such as Rex; no bundle config surface. |
| `/handoff` and `/pickup` cloud fixes, including pre-PR sessions and credential-file omission | adopted (passive) | Reliability and secret-hygiene fixes in the cloud lane. No local config or hook migration. |
| Cloud setup redaction, unselected bundled plugins, secret scope preview, and larger plugin support | not applicable | Cloud setup is outside the validated local surface and `read_config_from.cloud` remains `false`. |
| `/revert` opening at the latest step | adopted (passive) | UX correctness fix; no config surface. |
| `/bug`, `/export`, `/share`, and `/debug` including the first in-progress turn | adopted (passive) | Support/export completeness fix; no config surface. |
| File-path prompts no longer scanning the workspace skill tree before send | adopted (passive) | Latency fix; no config surface. |
| MCP OAuth `User-Agent` and WSL2/remote duplicate-URL fix; registry fetch error detail | adopted (passive) | MCP reliability improvements. `devin mcp list --json` still returned `[]` in the local probe. |
| `devin plugins update` timeout removal and `#subdir` HTTPS plugin install fix | adopted (passive) | Plugin installation reliability; no bundle distribution change. |
| Skill/rule parse errors surfaced and UTF-8 BOM frontmatter preserved | adopted (passive) | Reduces silent skill/config loss. Bundle validation already scans skill format, so this is complementary CLI-side evidence. |
| `devin ls` no longer starts MCP servers or plugin discovery | adopted (passive) | Latency and side-effect reduction for session listing. The probe preserved the documented JSON object shape. |
| Cited file snippet line ranges and cleaner terminal hyperlinks | adopted (passive) | User-facing citation/navigation improvement; no config surface. |
| Grouped `devin --help`, aligned plugin/MCP/model tables, and clean pipe exits | adopted (passive) | CLI UX and shell integration fixes. `devin completion --help` still documents bash, zsh, fish, and PowerShell. |
| Permission and sandbox handling improvements for write denies, environment variables, `.git/config`, and macOS network sandboxes | adopted (passive) | CLI-side safety hardening. The bundle keeps its Python destructive gate because permission rules do not inspect command content. |

Empirical compatibility evidence 2026-12-10 on the installed `3000.17.16` binary:

- Hook stdin probe: a capture hook registered for `SessionStart`, `UserPromptSubmit`, `PermissionRequest`, `PreToolUse`, `PostToolUse`, `Stop`, `SessionEnd`, `SessionTitle`, `PreCompact`, and `PostCompaction` in an isolated `.devin/hooks.v1.json` wrote `.devin/scratch/cli-3000-17-16-probe/project/.devin/captures.jsonl`. Captured field sets match `3000.16.16` for the pre-existing events, and `SessionTitle` was observed with `hook_event_name`, `title`, `prompt`, `session_id`, and `prompt_id`. `PreCompact` did not fire because the short probe did not compact; its new exact context fields are therefore documented from the official changelog, not claimed as locally captured.
- Bundled docs diff: comparing the packaged docs trees for `3000.16.16` and `3000.17.16` showed 42 files in each tree and two differing files, `changelog/stable.mdx` and `extensibility/plugins/overview.mdx`. The plugin diff is additive upload-API documentation. Hook overview/lifecycle, sandbox, subagent, permissions, configuration, and command reference docs were byte-identical. The packaged changelog still starts at `3000.16.16`, so packaged docs lag both the live changelog and the binary.
- CLI surface probes: `devin doctor` passed 3/3 (27 custom subagent profiles); `devin models list` exited 0 and still lists free `swe-2-1-medium`, `swe-2-1`, `swe-2-1-low`, `swe-2-1-high`, `swe-2-1-xhigh`, `swe-2-1-max`, `swe-2-flash-medium`, `swe-2-flash-high`, and `swe-2-flash-max`; `devin ls --format json` still returns objects with `id`, `working_directory`, `last_activity_at`, `title`, and `state` (with additive display fields); `devin skills list` reported 204 available skills and `devin rules list` 9 available rules, both exit 0; `devin mcp list --json` returned `[]` with exit 0; `devin completion --help` still documents bash, zsh, fish, and PowerShell.
- Permission and sandbox probes: `devin --permission-mode auto version` is still accepted even though `--help` lists `normal` as the canonical value; `devin --permission-mode autonomous` without `--sandbox` exits 1 before session start with `Error: --permission-mode autonomous requires --sandbox`; `devin sandbox setup` exits 0 while printing the native-Windows WSL 2 prerequisite.
- `devin -p` piped stdin probe: `printf 'Reply exactly: OK' | devin -p --respect-workspace-trust false --model swe-2-1-low` exited 0, printed `OK`, and reached `UserPromptSubmit` in the capture hook. The smart-mode tool probe captured `PreToolUse` and `PostToolUse` with unchanged payload shapes. The normal-mode probe captured `PermissionRequest` before the expected non-interactive rejection.
- Validation during the alignment edit: the versioned regression test initially failed 3/10 before the edit (missing compat section, missing `SessionTitle` allowlist entries, missing eleven-event lifecycle text). After the doc/schema edit and pin bump, `python -m pytest tests/validation/test_cli_3000_15_14_compatibility.py tests/validation/test_cli_3000_16_11_compatibility.py tests/validation/test_cli_3000_16_16_compatibility.py tests/validation/test_cli_3000_17_16_compatibility.py tests/validation/test_config_schema.py -q` passed 38/38, and `python -m pytest tests/held-out -q -n auto --dist loadfile` passed 1113/1113. `python audit.py` exited 0 with 0 errors; the only alignment-specific warnings were expected repo/live drift before managed reconcile.

Prior adoption decisions were re-reviewed against the byte-identical hook, sandbox, permissions, configuration, plugin, and subagent packaged docs plus the probes above. No carried decision required reversal in this alignment.

## 3000.16.16 capabilities (verified 2026-12-10, CLI 3000.17.16)

Capabilities and runtime contracts verified in `3000.16.16` (`37875ab7ce1e`) since `3000.16.11`. The live stable changelog lists `v3000.16.16` immediately above `v3000.16.11`, so there are no intermediate stable release sections to cover. The packaged changelog inside the installed `3000.16.16` distribution adds the `3000.16.11` notes but still has no `3000.16.16` section; the feature list below therefore comes from the live stable changelog, while contract statements are grounded in binary diffs and local probes.

| Capability | Decision | Rationale |
|---|---|---|
| `devin cloud setup` imports enabled Grok Build plugins | not applicable | Cloud-setup-only change for organizations with cloud setup enabled. The bundle validates the local CLI surface and ships `read_config_from.cloud` as `false`. |
| Cloud setup keeps same-named MCP servers distinct and marks disallowed plugins or MCP servers | not applicable | Cloud-setup-only import behavior. No local bundle config, hook, skill, or migration surface. |

Empirical compatibility evidence 2026-12-04 on the installed `3000.16.16` binary:

- Hook stdin probe: a capture hook registered for `SessionStart`, `UserPromptSubmit`, `PermissionRequest`, `PreToolUse`, `PostToolUse`, `Stop`, and `SessionEnd` in an isolated `.devin/hooks.v1.json` wrote `.devin/scratch/cli-3000-16-16-probe/captures.jsonl`. Captured field sets match `3000.16.11`: `SessionStart` = `hook_event_name`, `source`, `session_id` (no `prompt_id`); `UserPromptSubmit` = `hook_event_name`, `prompt`, `source`, `session_id`, `prompt_id`; `PreToolUse` and `PermissionRequest` = `hook_event_name`, `tool_name`, `tool_input`, `tool_use_id`, `session_id`, `prompt_id`; `PostToolUse` = the `PreToolUse` fields plus `tool_response` containing `success`, `output`, and `error`; `Stop` = `hook_event_name`, `stop_hook_active`, `last_assistant_message`, `session_id`, `prompt_id`; `SessionEnd` = `hook_event_name`, `reason`, `session_id`, `prompt_id`. In the smart-mode run the probed `exec` succeeded; in normal mode `PermissionRequest` fired before the expected non-interactive rejection.
- Bundled docs diff: comparing the packaged docs trees for `3000.16.11` and `3000.16.16` showed 42 files in each tree and exactly one differing file, `changelog/stable.mdx`. That diff is the addition of the already validated `3000.16.11` release notes; hook overview/lifecycle, sandbox, subagent, permissions, configuration, plugin, and command reference docs were byte-identical.
- CLI surface probes: `devin doctor` passed 3/3 (27 custom subagent profiles); `devin models list` exited 0 and still lists free `swe-2-1-medium`, `swe-2-1`, `swe-2-1-low`, `swe-2-1-high`, `swe-2-1-xhigh`, `swe-2-1-max`, `swe-2-flash-medium`, `swe-2-flash-high`, and `swe-2-flash-max`; `devin ls --format json` still returns objects with `id`, `working_directory`, `last_activity_at`, `title`, and `state` (with additive display fields); `devin skills list` reported 203 available skills and `devin rules list` 9 available rules, both exit 0; `devin mcp list --json` returned `[]` with exit 0; `devin completion --help` still documents bash, zsh, fish, and PowerShell.
- Permission and sandbox probes: `devin --permission-mode auto version` is still accepted even though `--help` lists `normal` as the canonical value; `devin --permission-mode autonomous` without `--sandbox` exits 1 before session start with `Error: --permission-mode autonomous requires --sandbox` (direct probe output: `.devin/scratch/cli-3000-16-16-probe/autonomous_no_sandbox.err.txt`); `devin sandbox setup` exits 0 while printing the native-Windows WSL 2 prerequisite.
- `devin -p` piped stdin probe: `printf 'Reply exactly: OK' | devin -p --respect-workspace-trust false --model swe-2-1-low` exited 0, printed `OK`, and reached `UserPromptSubmit` in the capture hook. The smart-mode tool probe and normal-mode permission probe also exited 0.
- Validation after the alignment edit: `python -m pytest tests/validation/test_cli_3000_15_14_compatibility.py tests/validation/test_cli_3000_16_11_compatibility.py tests/validation/test_cli_3000_16_16_compatibility.py tests/validation/test_cli_contract_doc.py -q` passed 22/22; `python audit.py` completed with 0 errors; `export.ps1 -DryRun` exited 0 while reporting the expected regression hazard for the not-yet-committed compatibility files; `python scripts/managed-reconcile.py` completed with zero residual repo-to-live drift.

Prior adoption decisions were re-reviewed against the byte-identical hook, sandbox, permissions, configuration, plugin, and subagent packaged docs plus the probes above. No carried decision required reversal in this alignment.

## 3000.16.11 capabilities (verified 2026-12-02, CLI 3000.16.11)

Capabilities and runtime contracts verified in `3000.16.11` (`75828d707425`) since `3000.15.14`. The live stable changelog lists `v3000.16.11` immediately above `v3000.15.14`, so there are no intermediate stable release sections to cover. The packaged changelog inside the installed `3000.16.11` distribution still stops at `3000.15.14`; the feature list below therefore comes from the live stable changelog, while contract statements are grounded in binary diffs and local probes.

| Capability | Decision | Rationale |
|---|---|---|
| `devin completion <shell>` | documented | Verified in `devin completion --help`: bash, zsh, fish, and PowerShell completion scripts. No bundle config surface. |
| Approval to add folders outside the workspace (`/add-dir` flow) | documented | Relevant to git-worktree and multi-root workflows. Approval remains user-controlled; no hook or config migration. |
| `/fork` and `/revert` step pickers; `/model` retirement dates; family-aware `/fast`; `/mode <mode> <prompt>` fix | adopted (passive) | UX and model-picker behavior. Compatible with the free-primary model policy; no config surface. |
| OTEL `skill_activated` events plus subagent IDs and metadata | documented | Telemetry-only. The bundle still ships no collector or `otel` block, so there is nothing to adopt. |
| System-level skills, rules, and `hooks.json` prefer the `Devin` system directory over legacy `Windsurf` | adopted (passive) | System-config hardening. The bundle installs user-level resources, so no migration is needed. |
| Windows Claude Code hooks with `"shell": "powershell"` now receive stdin JSON and preserve exit codes | documented | Foreign hook format only. Bundle hooks are native command hooks; the local probe below reconfirmed stdin JSON and exit behavior. |
| `devin -p` reads piped stdin when no prompt argument is given and prints direct error text | adopted (passive) | Verified empirically: a piped prompt reached `UserPromptSubmit` and the non-interactive session completed with exit 0. Benefits `behavioral-eval.py` and Devin-as-callee integrations. |
| `devin mcp add` input validation and MCP server error propagation | adopted (passive) | MCP surface remains compatible; `devin mcp list --json` returned `[]` with exit 0. |
| Worker state cleanup and cloud/outpost fixes | not applicable | The hidden cloud worker surface has no bundle consumer. |
| Sorted `skills list`/`rules list` tables, `built-in` skill labels, and pipe-clean exits | adopted (passive) | Verified `devin skills list` (200 available) and `devin rules list` (9 available), both exit 0. These tables are human surfaces; machine consumption in the bundle uses `devin ls --format json`, which still returns the documented object shape. |
| Interrupted foreground subagents render as interrupted; tool rows preserve model call order | adopted (passive) | Display and lifecycle correctness only. The bundled subagent docs are byte-identical between `3000.15.14` and `3000.16.11`; the `run_subagent`/`read_subagent` contract shows no drift. |
| Remaining editor, rendering, image conversion, multi-question, export, tmux, and Vim fixes | adopted (passive) | UX or reliability fixes with no bundle config, hook, skill, or migration surface. |

Empirical compatibility evidence 2026-12-02 on the installed `3000.16.11` binary:

- Hook stdin probe: a capture hook registered for `SessionStart`, `UserPromptSubmit`, `PermissionRequest`, `PreToolUse`, `PostToolUse`, `Stop`, and `SessionEnd` in an isolated `.devin/hooks.v1.json` wrote `.devin/scratch/cli-3000-16-11-probe/captures.jsonl`. Captured current fields were: `SessionStart` = `hook_event_name`, `source`, `session_id` (no `prompt_id`); `UserPromptSubmit` = `hook_event_name`, `prompt`, `source`, `session_id`, `prompt_id`; `PreToolUse` and `PermissionRequest` = `hook_event_name`, `tool_name`, `tool_input`, `tool_use_id`, `session_id`, `prompt_id`; `PostToolUse` = the `PreToolUse` fields plus `tool_response` containing `success`, `output`, and `error`; `Stop` = `hook_event_name`, `stop_hook_active`, `last_assistant_message`, `session_id`, `prompt_id`; `SessionEnd` = `hook_event_name`, `reason`, `session_id`, `prompt_id`. In the smart-mode run the probed `exec` succeeded; in normal mode `PermissionRequest` fired before the expected non-interactive rejection.
- Bundled docs diff: comparing the packaged docs trees for `3000.15.14` and `3000.16.11` showed differences only in `changelog/stable.mdx`, `enterprise/system-config.mdx`, and `enterprise/team-settings.mdx`. Hook overview/lifecycle, sandbox, subagent, permissions, configuration, plugin, and command reference docs were byte-identical.
- CLI surface probes: `devin doctor` passed 3/3 (27 custom subagent profiles); `devin models list` exited 0 and still lists free `swe-2-1-medium`, `swe-2-1`, `swe-2-1-low`, `swe-2-1-high`, `swe-2-1-xhigh`, `swe-2-1-max`, `swe-2-flash-medium`, `swe-2-flash-high`, and `swe-2-flash-max`; `devin ls --format json` still returns objects with `id`, `working_directory`, `last_activity_at`, `title`, and `state`.
- Permission and sandbox probes: `devin --permission-mode auto version` is still accepted even though `--help` now lists `normal` as the canonical value; `--permission-mode autonomous` without `--sandbox` exits 1 before session start with `Error: --permission-mode autonomous requires --sandbox` (direct probe output: `.devin/scratch/cli-3000-16-11-probe/autonomous-no-sandbox-check.txt`); `--sandbox` on native Windows exits 1 with the WSL 2 requirement; `devin sandbox setup` exits 0 while printing the same WSL 2 prerequisite.
- Live hook evidence from this working session: `.devin/ledgers/metrics.jsonl` recorded repeated `PreToolUse` and `PostToolUse` consolidated hook runs with exit 0 while this validation was performed, including the silent-error reviewer firing on tool output.
- Validation after the alignment edit: `python -m pytest tests/validation/test_cli_3000_15_14_compatibility.py tests/validation/test_cli_3000_16_11_compatibility.py tests/validation/test_cli_contract_doc.py -q` passed 15/15; `python audit.py` completed with 0 errors and 7 pre-existing drift/policy warnings; `export.ps1 -DryRun` exited 0 while reporting the expected repo/live regression hazard for the dirty compatibility files.

Prior adoption decisions were re-reviewed against the byte-identical hook, sandbox, permissions, configuration, plugin, and subagent packaged docs plus the probes above. No carried decision required reversal in this alignment.

## 3000.15.x capabilities (verified 2026-11-30, CLI 3000.15.14)

Delta 3000.14.30821 -> 3000.15.14 is a single minor, mostly UX/rendering
fixes. Items touching bundle surfaces:

| Capability | Decision | Rationale |
|---|---|---|
| Cloud MCP approvals "Allow for this session" | not applicable | `read_config_from.cloud` is `false`; cloud MCP tools are outside the validated surface. |
| `devin worker start --concurrency N` | not adopted | Outposts/worker surface remains a hidden cloud surface with no bundle consumer (decision carried from 3000.14 validation). |
| `.deb`/`.rpm` packaging | not applicable | Windows install surface; install.ps1 path unchanged. |
| Smart-mode PowerShell recursive-delete refusal | adopted (passive) | CLI-side safety net; complementary to the bundle destructive-gate, no conflict observed. |
| `/<skill>` typed after prompt text invokes skill | adopted (passive) | UX behavior, no config surface. |
| Claude Code skills with unquoted frontmatter load | adopted (passive) | Broadens skill compat; bundle skills already quote frontmatter. |
| `.devin/rules` single-quoted globs | adopted (passive) | Compat widening, no action. |
| Session monitor status labels, rendering fixes | not applicable | UX only, no hook/skill/config surface. |

Empirical compatibility evidence 2026-11-30: hooks verifiably firing on
the installed 3000.15.14 binary throughout a full working session
(destructive-gate blocks, em-dash gate, silent-error review, constraint
pinning); full pytest suite 3693 passed + held-out 1068 passed on this
install; `python audit.py` 0 errors.

## `read_config_from` policy (verified 2026-12-10, CLI 3000.17.16)

`config.json` imports no foreign tool config (`cursor`, `windsurf`, `claude`, `copilot`, `opencode`, `zed` are all `false`): imported skills, hooks, and MCP servers from other agents are not part of the bundle's validated surface. Since `3000.11.228` `cloud` is also `false`: Devin Cloud MCP servers and personal plugins stay out of the CLI's validated surface; organization-required plugins still load per the CLI contract.

`agents_standard` is the exception: it gates only the standard rule files (`AGENTS.md`, `AGENTS.local.md`, `AGENT.md`, `.windsurfrules`), which are Devin CLI's native rules mechanism — the same mechanism the bundle's own `AGENTS.md` uses at the global level. Setting it `false` would silently disable every project-level `AGENTS.md` in repos the bundle is installed into, so the bundle ships `agents_standard: true`.

Since `3000.11.92`, a project's `.devin/config.json` `read_config_from` holds for everything loaded from that project even when the user config enables a provider, skills from a disabled provider can no longer be invoked by name or found by search, `devin rules list` honors `read_config_from`, and `.devin/global_rules.md` + `.devin/rules/` keep loading with `windsurf: false`.

Primary verification commands:

```powershell
devin --version
devin models list
devin doctor
python audit.py
python -m pytest
```

## 3000.11.x capabilities (verified 2026-09-22, CLI 3000.11.1)

Capabilities introduced in `3000.10.31` and `3000.11.1` that interact with bundle surfaces:

| Capability | Decision | Rationale |
|---|---|---|
| `Exec` deny beats broader `allow`/`ask`; `Exec(*)` matches all (3000.10.31) | adopted (passive) | Bundle ships only `Write`/`Read` deny rules for secrets; no `Exec` rules needed. `Exec(*)` is available if a future gate needs it. |
| Recursive rule discovery in `.devin/rules/` + `.windsurf/rules/` | adopted | Verified: `.devin/rules/README.md` listed as a `manual` rule (not always-on). README moved to `.devin/docs/` to keep `devin rules list` clean. |
| `allowed-tools` grants `write` in profiles/skills | adopted | Verified empirically: `implementer` subagent created a file; `researcher` has no write tool. Profiles already express intent — no change. |
| Subagents inherit global + workspace always-on rules | adopted (passive) | Verified: `researcher` quoted global AGENTS.md rule 2. Pinned constraints now reach subagents; small context cost per dispatch. |
| `devin --cloud`/`/cloud`, `/handoff`, `/pickup`, `devin ssh`/`/ssh` | adopted (docs) | New user-facing cloud commands; mapped in `TOOLS-MAP.md`. No config surface. |
| `otel` config block / `OTEL_EXPORTER_OTLP_*` | not adopted | No collector configured; `devin doctor` already validates the env. Revisit if an observability stack is adopted (`observability-quality`). |
| Org/enterprise plugins via Customize | documented | They now load in the CLI subject to the current org; bundle distribution stays on the installer. |
| `/loop` reviews in fresh read-only subagent | adopted (passive) | CLI behavior; no config. |
| Bypass mode skips editor review on file edits | documented | UX change only. |
| Interrupt parks running subagents | documented | Subagents survive interrupt (except Fusion sidekick); affects `afk-loop`/dispatch expectations. |
| PowerShell output/echo fixes; `devin forward` port release (Windows) | adopted (passive) | Upstream fixes; no bundle workarounds existed to remove. |
| ACP session config (model/effort/speed), auth cache | not adopted | Bundle does not run as an ACP server. |
| `AI_AGENT=devin_<version>_agent` in agent shells | adopted (passive) | Informational; hook scripts may key off it. |
| `/login` hidden in cloud sessions; session-lock identifies holder PID | documented | Minor UX/security hardening. |

## 3000.11.92 capabilities (verified 2026-10-15, CLI 3000.11.92)

Capabilities introduced in `3000.11.3` and `3000.11.92` that interact with bundle surfaces:

| Capability | Decision | Rationale |
|---|---|---|
| `agent.subagent_model` (user `config.json`) | adopted | Verified empirically: `subagent_explore` ran on SWE-2 Max with the key set vs SWE-2 High (parent inheritance) without it (`sessions.db` tool-result `subagent/model`). Ships `swe-2-1-max`, matching `default_subagent_model` in `data/bundle-models.json`. Affects `subagent_explore` and custom agents without a `model:` pin only; all bundle agent profiles pin explicitly. |
| `PreCompact`/`PostCompact` hook events (matchers `manual`/`auto`; failures non-blocking) | documented | Ten supported events now; existing `PostCompaction` remains supported and keeps `constraint-pinning.py`. Not adopted as a trigger: `compact-gate.py` decides when to compact, which a compaction notification cannot replace. Lifecycle-hooks docs page does not list them yet; changelog is the primary source. |
| `/goal <objective>` auto-continue (50-turn pause cap; `resume`/`clear`) | adopted (docs) | Runtime-native continuation across turns, overlapping `afk-loop` semantics at UI level; `afk-loop` stays the file-based DAG path. No config surface. |
| Steering: mid-work message feeds the running turn; `Ctrl+Enter` queues | documented | UX; no config. |
| Provider billing: `/billing on|off`, `Ctrl+S`, picker `*` for provider-plan models | documented | Provider plans can make paid models bill to the provider; the free-policy check remains `cost_tier` in `data/bundle-models.json`. |
| `Alt+Enter` session-only model pick; `model_picker.confirm_for_session` | documented | Session-scoped switch matters for the conditional model policy: parent switched to paid unlocks paid subagents for that session. |
| `typewriter` (streamed text without animation) | not adopted | Cosmetic; no basis to override the default. |
| `local_tools_bypass_permissions` | not adopted | Starts every `devin connect` in Bypass Permissions. `deny`/`ask` rules still apply, but the bundle's secure default is explicit approval; enable per-machine if wanted. |
| `DEVIN_SESSIONS_DIR` | not adopted | Env var, not a `config.json` key; same reasoning as `DEVIN_REFUSAL_FALLBACK`. |
| `plugins install owner/repo` accepts skills-only repos; `platforms` manifest field; `PLUGIN_ROOT`/`PLUGIN_DATA` for hooks; non-semver `version` loads | documented | Widens third-party skill/plugin sources (e.g. `anthropics/skills`). Distribution stays on the installer; hook fail-open posture unchanged. |
| MCP: protocol 2026-07-28, `Source:` line in `mcp list`/`get`, `User-Agent` header, remote MCPs via Devin Cloud (Private Preview, enterprise), OAuth eviction notice | adopted (passive) | Server/protocol side; `mcp_config.json` surface unchanged. `Source:` helps attribute servers to config files during `mcp-governance` audits. |
| OSC 7501 status reporting; `disable_osc` | not adopted | Terminal status reporting is harmless; no basis to silence it. |
| `sandbox.excluded.allow` (prompt option runs a command outside the sandbox); `Write(...)` allow auto-approves in autonomous mode | documented | Tightens the documented sandbox model; bundle sandbox guidance unchanged. |
| `devin connect` (hidden): image viewing + file copy local↔VM; rule-forced approvals name the rule | adopted (docs) | Verified present via `devin connect --help`; mapped in `TOOLS-MAP.md`. |
| `devin cloud` bare = cloud session; `cloud drs` subcommand | adopted (docs) | Verified in `--help`; `drs` manages Declarative Repo Setup blueprints/builds (companion to the `declarative-repo-setup` builtin skill). |
| Smart mode asks less; `--cloud` fast failure; proxy covers cloud WS + plugin downloads; NFS session DB fix; `--model` cold-start fix | adopted (passive) | Upstream reliability fixes; no bundle workarounds existed. |
| Rules fixes: `.devin/global_rules.md` + `.devin/rules/` load under `read_config_from.windsurf=false`; `rules list` honors `read_config_from`; always-on+glob rule injected once; mid-session rule dirs load | adopted (passive) | The bundle relies on exactly these paths; verified `devin rules list` clean (4 rules, no stray `manual`). |
| `read_config_from` in project `.devin/config.json` fully honored; disabled-provider skills blocked from invoke/search | adopted (passive) | Strengthens the bundle's `read_config_from` policy below. |
| Hook fixes: foreign `Notification`/`SubagentStop` events no longer disable the whole hooks file; Windsurf-format hooks fire on GPT models | adopted (passive) | Bundle hooks use the native format; resilience improvement only. |
| `/context` token table; `/normal` = `/code` alias in ACP; `/bug` failure reasons; session search by relevance; `/usage` live refresh; `Ctrl+U`/`Ctrl+C` draft handling; force-open held sessions; per-message effort keeps prompt cache | documented | UX/ACP fixes; no config. |
| `3000.11.3`: dedicated-tenant login host recorded for `/handoff`/`/share` links | adopted (passive) | Login fix; re-run `/login` to pick it up on affected tenants. |

## 3000.11.228 capabilities (verified 2026-10-27, CLI 3000.11.228)

Capabilities introduced in `3000.11.205` and `3000.11.228` that interact with bundle surfaces:

| Capability | Decision | Rationale |
|---|---|---|
| `fail_closed: true` hook field | adopted | Verified empirically on a scratch project: a `PreToolUse` hook exiting 1 logged "Hook failed" and let `exec` run without the flag, and answered "Blocked: a required PreToolUse hook failed" with `fail_closed: true`. Ships on both guard matchers (`pre-exec-guard.py`, `pre-write-guard.py`) so a broken gate blocks the action instead of passing it. Observer hooks (PostToolUse, prompt, lifecycle) stay fail-open by design. |
| `read_config_from.cloud` | adopted | Ships `false`: keeps Devin Cloud MCP servers and personal plugins out of the CLI, matching the `read_config_from` policy above. Organization-required plugins still load per the CLI contract. |
| Hook output `stop: "<reason>"` (any event; Claude-format `continue: false`/`stopReason` also read) | documented | New turn-end channel from any event. `stop-guard.py` still blocks via `decision`; no bundle script switched yet. |
| `PostToolUse` `hookSpecificOutput.updatedToolOutput` | documented | Rewrites the tool result before the model reads it (redaction use case). Reserved; no current consumer in the bundle. |
| `/loop` + `agent.model_mixture` removed | noted | Replaced by `/goal`. The bundle never adopted `model_mixture`, and `scheduled-turns` runs `devin -p` one-shots, so no bundle change needed. |
| `DEVIN_SESSION_STORE=files` (experimental) | not adopted | Env var that keeps session history as files on NFS/SMB homes; same reasoning as `DEVIN_SESSIONS_DIR` (env, not a `config.json` key). |
| `agent.verbosity` | adopted = `3` | Integer 0-3 (default 1 = compact single-line tool summaries introduced in 3000.11.205); `3` restores full tool cards/diffs in the transcript. |
| Permission UX: prompt shows the exact rule (`Exec(docker build)`), Allow/Bypass/Deny with grant duration (`Once`/`Session`/`Project`/`Always`) and `e` to edit the command | adopted (passive) | Approval cards now name the matched bundle rule (`Write(**/.env*)` denies etc.). No config surface. |
| `/rename` (no-arg auto-title), `/pickup` cloud summary, `/confetti`, `devin models` listing | adopted (docs) | Mapped in `TOOLS-MAP.md`. |
| Compact tool calls with `Ctrl+O` expansion, `/config` editor redesign, `/context` per-section bars, `/model` Desktop ordering, instant session picker with title search, `/resume` picker over the running session | documented | UX changes; no config. |
| Steering interrupts immediately while preserving long-running command progress | adopted (passive) | Improves the mid-work message path shipped in `3000.11.92`. |
| Session privacy on `devin --cloud`/Desktop connect; `local_exec` credential-path approval without `~`; hook matcher list-of-strings; MCP `server/discover` tolerance; interrupt during MCP connect | adopted (passive) | Security/reliability fixes aligned with the bundle's threat model. |
| `3000.11.228`: session DB partial-migration repair on startup; inline-image (sixel/iTerm2/kitty) crash fix | adopted (passive) | Upstream reliability fixes; no bundle workarounds existed. |

## 3000.11.234 capabilities (verified 2026-10-30, CLI 3000.11.234)

Capabilities and runtime contracts verified in `3000.11.234` (`92c83011d113`) since `3000.11.228`:

| Capability | Decision | Rationale |
|---|---|---|
| `--verbosity <0..3>` CLI flag / `DEVIN_VERBOSITY` env var | documented | Per-run override for `agent.verbosity` (`0` quiet, `1` compact, `2` detailed, `3` verbose). Bundle `config.json` keeps `"verbosity": 3` as the persistent default. |
| Hook stdin correlation IDs (`session_id`, `prompt_id`) | adopted (passive) | Every hook stdin payload carries a session-wide `session_id` and a per-turn `prompt_id` (rotated on each `UserPromptSubmit`; absent before the first user prompt, e.g. `SessionStart`). Available for `_hookrun.py`, ledger correlation, and per-turn caching without extra state files. |
| `PreToolUse` `hookSpecificOutput.updatedInput` | documented | Merges rewritten arguments into `tool_input` before tool execution (e.g. wrapping `exec` commands). Bundle guards currently block or allow without mutating arguments; reserved for transparent command wrappers. |
| `keymap` strict `-`-separated key-spec validation at startup | adopted | Modifiers use `-` (`ctrl-4`, `ctrl-shift-k`); unknown contexts/actions, malformed specs, or intra-context collisions emit startup warnings and fall back to built-in defaults (`global.cancel` `Ctrl+C` cannot be unbound). Aligned in `config.json` (`"queue_message": "ctrl-4"`). |
| `devin desktop [ARGS]...` subcommand and positional `[PATH]...` | adopted (docs) | Launches Devin Desktop matching the CLI channel and forwards path arguments. Mapped in `TOOLS-MAP.md`. |
| `devin acp --agent-type <summarizer\|review>` and `--refusal-fallback <MODEL>` | not adopted | ACP-specific flags (`DEVIN_REFUSAL_FALLBACK` env var remains outside `config.json`). |

## 3000.12.17 capabilities (verified 2026-11-07, CLI 3000.12.17)

Capabilities and runtime contracts verified in `3000.12.17` (`d23bb600ed8f`) since `3000.11.234`:

| Capability | Decision | Rationale |
|---|---|---|
| `/vim` Vim editing in the prompt box (Esc -> Normal mode) | adopted (docs) | UX; no config surface. |
| Model pinning: `Alt+P` in `/model`, `Alt+N` cycles pins | adopted (docs) | Complements the bundle model policy: pin the free `swe-2-*` entries per machine so they surface first in the picker. |
| `permission_mode` settable via `/config`; `--permission-mode` overrides per launch | documented | New persistent config key for the starting permission mode. Bundle `config.json` does not ship it: the CLI default (`auto`) stays the validated surface; pin per-machine via `/config` if wanted. |
| `devin mcp list --json` | adopted (docs) | Machine-readable MCP inventory (enabled state, transport, disabled tools); verified locally (returns `[]` with no servers). Useful for `mcp-governance` audits. |
| Clipboard images: `Alt+V` on Windows, `Ctrl+V`/`Alt+V` in WSL | adopted (docs) | UX; no config. |
| `/resume` shows project + age; `Alt+G` toggles current-dir vs all-projects | documented | UX; no config. |
| Approval prompt `1`/`2`/`3`/`4` = Once/Session/Project/Always | adopted (passive) | Keyboard equivalent of the arrow-key grant picker shipped in 3000.11.205. |
| `/clear` type-ahead prompt queue | documented | UX; no config. |
| `ContextInput` hooks observe relayed text (e.g. subagent reports) | documented | New hook surface per changelog; not yet listed on the lifecycle-hooks docs page. No bundle consumer wired yet. |
| `PostToolUse` hooks receive path to complete output when result is truncated | adopted | Field name verified empirically on 3000.12.43: `tool_response.overflow_path` (captured via a stdin-dumping hook + a 200KB exec result). `silent-error-review.py` now scans the full output file (≤8 MB) when present, catching errors at the truncated tail; fail-soft to the inline copy when unreadable. |
| `UserPromptSubmit` hooks run on `/handoff` task transfer | adopted (passive) | Closes a constraint-drop channel: `constraint-pinning.py` now re-injects pinned constraints when a task moves to a cloud session. |
| `/config` changes apply on `/clear`, `/resume`, `/cloud` without restart | adopted (passive) | Reliability fix. |
| Fixes: plan-approval summary+path, follow-up during pending edit approval, Accept Edits/Smart on Windows network shares + WSL folders, rapid config-save loss, undecodable images no longer fail the turn, `devin -p` continues after denied tool call, log-file failure warns instead of breaking, PowerShell non-ASCII output | adopted (passive) | Upstream fixes; several hit Windows/WSL paths the bundle supports. No workarounds existed to remove. |

## 3000.12.28 capabilities (verified 2026-11-08, CLI 3000.12.28)

Capabilities and runtime contracts verified in `3000.12.28` (`91c3aec41579`) since `3000.12.17`. The public stable changelog tops out at `3000.12.17`; the delta was probed directly on the installed binary.

| Capability | Decision | Rationale |
|---|---|---|
| `devin sandbox` subcommand (`sandbox setup` prints platform prerequisites) | documented | Sandboxing is now a subcommand alongside the `--sandbox` flag/`DEVIN_SANDBOX` env. On Windows it still refuses outside WSL 2 - the constraint the compat doc already records stands. |
| `--respect-workspace-trust [true|false]` | documented | New launch flag: non-interactive (`-p`) mode cannot show the trust prompt and fails in untrusted directories unless `false` is passed; `--cloud` never checks trust. Relevant for scripted `devin -p` invocations in fresh dirs. |
| `devin doctor` passes 3/3 against the live bundle | adopted (passive) | Verified post-upgrade: custom subagent profiles (26), OTEL env, OTEL export. |
| `devin update` on Windows prints manual `irm ... install.ps1` instruction | documented | No in-binary self-update on Windows; the manifest at `static.devin.ai/cli/current/manifest.json` confirmed `3000.12.28` is the latest promoted build. |

## 3000.12.43 capabilities (verified 2026-11-10, CLI 3000.12.43)

Capabilities and runtime contracts verified in `3000.12.43` (`517d03d73926`) since `3000.12.28`. Delta probed directly on the installed binary.

| Capability | Decision | Rationale |
|---|---|---|
| `devin acp` ACP server over stdio | eval pending | Agent Client Protocol host for IDE integration. Three `--agent-type` modes: `summarizer` (no tools, writes `~/.local/share/devin/summaries/<id>.md`), `review` (read-only + shell, diff review), `codemap` (read-only, emits `<CODEMAP>` blocks for the Windsurf code map viewer). `--cloud` relays stdio to the cloud ACP WebSocket. Bundle mapping: `review` overlaps reviewer/qa-ci dispatches, `codemap` overlaps `scripts/graph-query.py` code-graph, `summarizer` overlaps compact/handoff tooling - evals run 2026-11-10: review correct on seeded bug (#453, no adoption - protocol surface is the differentiator), codemap not viable vs graph-query (#454), summarizer schema adopted into skills/handoff (#455, PR #460). |
| `--model` / `DEVIN_MODEL`, `--refusal-fallback` / `DEVIN_REFUSAL_FALLBACK` | documented | `acp` exposes model override + an ordered fallback chain for provider policy refusals (Anthropic content/cyber, OpenAI cyber). Env vars propagate to the ACP child the REPL spawns, so they also govern `devin` and `devin -p`. Orthogonal to `BUNDLE_*` model routing - refusal fallback is a provider-policy path, not a cost tier. |
| ACP session modes + client fs gateway | verified 2026-11-10 | `session/new` returns modes accept-edits/smart/ask/plan/bypass; `session/set_mode` switches live. In ask/plan modes the agent does NOT read the filesystem itself - it issues `fs/read_text_file` requests to the client, which is the filesystem gateway (client-gated read-only oracle). Clients that declare `fs.readTextFile` must answer or the session deadlocks silently (no error, no timeout - observed twice). Confirmed working: ask-mode pulse.py summary with `file:///` citation, 159 output tokens. Spike client: `.devin/scratch/acp-spike/client.py`. |
| `devin desktop` | adopted (passive) | Launches the Devin Desktop app matching the CLI channel; passthrough args. |
| `devin forward` | documented | SSH tunnel from a cloud session box forwarding each port to localhost - cloud dev servers reachable at `http://localhost:<port>`. Cloud-lane only. |
| `devin migrate hooks` / `migrate workflows` | documented | Imports `.windsurf/hooks.json` into `.devin/hooks.v1.json` and converts workflow files into skills. Useful when onboarding Windsurf-era projects; no bundle action needed (hooks already canonical). |
| `devin cloud drs` | spec drafted, live blocked | Declarative Repo Setup - environment blueprints, sandbox sessions and builds for cloud sessions. Org lacks DRS entitlement (whoami OK, blueprint-list -> Organization not found); draft blueprint spec at `.devin/docs/DRS-BLUEPRINT-SPEC.md` (#456). |
| `devin setup` wizard, `devin uninstall` | adopted (passive) | Interactive onboarding / full removal flows. |

## 3000.14.30821 capabilities (verified 2026-11-18, CLI 3000.14.30821)

Capabilities and runtime contracts verified in `3000.14.30821` (`a09cd7f323ee`), covering `3000.12.43` -> `3000.14.30821` (`3000.12.57` fixes, `3000.13.4` daemon milestone, `3000.14.30821` fixes). `static.devin.ai/cli/current/manifest.json` confirms `3000.14.30821` is the latest promoted build.

| Capability | Decision | Rationale |
|---|---|---|
| Daemon process model: local sessions run in a background process; close/reopen CLI without stopping; multiple clients attach | adopted | Verified: `devin daemon status` reports `running (pid N), N session(s) loaded`; headless `devin --process-model=daemon -p` auto-starts the daemon and unloads the session on exit. Improves `devin-N`/launcher resilience (terminal close no longer kills sessions). |
| `devin daemon start\|stop\|status` | documented | New subcommand; daemon self-exits ~10min after last client. |
| `--process-model daemon\|in-process` flag + `process_model` config key | documented | Verified both modes under `-p`. Arg-parse quirk: `--process-model daemon` (space form) parses `daemon` as the subcommand - use `--process-model=daemon` or place the flag before positionals. Bundle `config.json` does not pin `process_model`; CLI default (`daemon`) is the validated surface. |
| `.kiro/skills/` discovery (project + `~/.kiro/skills/`) gated by `read_config_from.kiro` | adopted (off) | Verified empirically: a probe skill in `~/.kiro/skills/` appeared in `devin skills list`; with `read_config_from.kiro: false` via `--config` it disappears. `config.json` now ships `"kiro": false`, consistent with all other foreign config sources (cursor/windsurf/claude/copilot/opencode/zed/cloud). |
| `devin ls` / `devin -r` / `/resume` -> interactive session monitor | adopted (passive) | `devin ls --format json` still returns the same shape (`id`, `working_directory`, `last_activity_at`, `title`, `state`) - `devin-N.ps1` shared-cache path unaffected. |
| Stalled model stream retried after 40s (was 4min "Running tools") | adopted (passive) | Upstream fix; benefits long unattended `scheduled-turns`/AFK runs. |
| `devin worker` (hidden): Outposts worker for queued cloud sessions; org picker when configured org unavailable | documented | Hidden subcommand (not in `--help`, runnable in all channels). No bundle consumer; cloud-lane only. |
| Sandbox + enterprise domain allowlist = hard limit; cloud MCP "ask" tools run once with approved args | documented | Enterprise policy surfaces; no bundle config. |
| Overflow files older than 7 days deleted at startup (3000.12.57) | adopted (passive) | Stops `devin.exe-overflows/` accumulation noted in hook workflows. |
| Fixes: AGENTS.md/CLAUDE.md load after `cd` into repo; malformed MCP/hooks entries no longer hide siblings; non-UTF8 env var crash; `/rename` quote stripping; picker cursor stability; Vim `yy`/`dd`/`J` | adopted (passive) | Upstream fixes; rules-after-`cd` closes a rules-loading gap on Windows workflows. |
| kitty/Ghostty prompt image thumbnails | documented | Terminal UX; no config. |
| `devin doctor` 3/3, `devin rules list` + `devin skills list` resolve bundle surface, compat tests 6/6 | adopted (passive) | Re-verified on `3000.14.30821` against the live bundle. |

## Model policy (verified 2026-12-10, CLI 3000.17.16)

`config.json` reads the primary model from `BUNDLE_DEFAULT_MODEL` (with `data/bundle-models.json` as the canonical registry). `devin models list` for the validated CLI reports the current free and paid models; the bundle's free-primary policy is enforced by choosing a `cost_tier: free` entry as the parent and matching subagent models from `data/bundle-models.json`. On `3000.17.16`, `devin models list` exited 0 and still marked the SWE-2.1 and SWE-2 Flash non-lightning entries used by the bundle as `Free`.

The bundle default parent model is `swe-2-1-max` and the default subagent model is `swe-2-1-max` (migrated 2026-11-25 to the SWE-2.1 generation - strictly dominant over SWE-2 at equal speed/cost; comparison in MODEL-GUIDE.md), with `swe-2-1-medium` as the lighter alternative. Short aliases that resolve to paid entries (see `data/bundle-models.json` aliases) are avoided.

Alternatives evaluated:

| Alternative | Result |
|---|---|
| Keep the CLI's default paid router | Valid model, but contradicts the bundle's explicit free-primary policy. |
| Pin `swe-2-high` | Matched the documented policy and the CLI model registry at decision time; selected then, superseded 2026-11-25 by the SWE-2.1 migration (`swe-2-1-max`, strictly dominant). |
| Omit the model | Delegates selection to local defaults and makes installs nondeterministic. |

Custom subagents are pinned to `swe-2-1-max` / `swe-2-1-high` / flash lanes (see `data/bundle-models.json` and MODEL-GUIDE.md per-role rationale). Since `3000.11.92`, `agent.subagent_model` in `config.json` pins the fallback model for `subagent_explore` and any custom agent without its own `model:`; the template ships `swe-2-1-max`, matching `default_subagent_model`. The `tools` frontmatter key is accepted as an alias for `allowed-tools` in recent CLI versions, but this bundle keeps `allowed-tools` as its canonical spelling.

## Lifecycle hooks (verified 2026-12-10, CLI 3000.17.16)

The global installer merges hooks from `config.json` into the user-level configuration. `hooks.v1.json` remains the project-level template.

The eleven supported events are:

- `PreToolUse`: `tool_name`, `tool_input`, `tool_use_id`.
- `PostToolUse`: `tool_name`, `tool_input`, `tool_use_id`, `tool_response`.
- `PermissionRequest`: `tool_name`, `tool_input`, `tool_use_id`.
- `UserPromptSubmit`: `prompt`, `source`.
- `Stop`: `stop_hook_active`, plus `last_assistant_message` in recent CLI versions.
- `PostCompaction`: `summary`.
- `SessionStart`: `source`.
- `SessionTitle` (since 3000.17.16): `title`, `prompt`; `hookSpecificOutput.sessionTitle` replaces the generated title. Not fired in cloud sessions or for `/rename`-generated titles.
- `SessionEnd`: `reason`.
- `PreCompact` (since 3000.11.92): fires before compaction; `manual`/`auto` trigger matchers; failures do not block compaction. Since 3000.17.16 its payload also carries `context_usage_percent`, `context_tokens`, and `context_window_size` according to the official changelog. The packaged lifecycle-hooks page still omits it.
- `PostCompact` (since 3000.11.92): fires after compaction; same matchers and non-blocking semantics. Distinct from `PostCompaction`, which remains supported.

The `tool_use_id`, `UserPromptSubmit.source`, and `SessionTitle` entries are current-field confirmations from the `3000.17.16` probe. `SessionTitle` is newly confirmed in this release; the other entries are carried confirmations, not claimed as new in that release. The bundled hook docs do not provide per-version field introduction history.

Blocking `PreToolUse` hooks return exit code 2 and a top-level JSON decision containing `decision: block` and a reason. Since recent CLI releases, a blocked call reports its reason while the turn and sibling calls continue.

Since `3000.11.205`, a hook entry can set `fail_closed: true` to block the guarded action when the hook itself fails to run; the bundle ships it on the two `PreToolUse` guard matchers only (verified empirically). `stop: "<reason>"` in hook output ends the turn from any event, `PreToolUse` `hookSpecificOutput.updatedInput` merges rewritten arguments before execution, and `PostToolUse` `hookSpecificOutput.updatedToolOutput` rewrites the tool result before the model reads it. Every hook stdin payload also includes `session_id` (session-stable) and `prompt_id` (rotated per user prompt; absent on `SessionStart`).

`memory-stop.py` accepts both `Stop` and `SessionEnd`; it consumes `SessionEnd.reason` without blocking. Stop handlers tolerate `last_assistant_message` without parsing transcripts.

## Plugins (verified 2026-12-10, CLI 3000.17.16)

Native plugins and Agent Plugins 1.0.0 are supported in recent CLI versions. Native plugin manifests use `.devin-plugin/plugin.json`; Agent Plugins use `plugin.json` at the plugin root.

Since `3000.11.1`, optional organization and enterprise plugins installed through Customize also load in the CLI (subject to the current organization). Since `3000.11.92`: `plugins install owner/repo` accepts skills-only repos without a plugin manifest; plugin manifests can scope to `platforms` (`cloud`/`local`); plugin hooks resolve `PLUGIN_ROOT` and `PLUGIN_DATA` (data surviving updates); non-semver `version` strings load instead of being rejected. This does not change the bundle's distribution path.

The bundle does **not** ship as a plugin — `install.ps1`/`install.sh` remain the distribution path, for two reasons:

- **Plugin hooks are fail-open** (docs: "don't rely on them for crucial guardrails yet"). The bundle's hooks are guardrails, so they keep shipping via `hooks.v1.json` + rendered user config — deterministic, not best-effort.
- Plugins do not install `docs/`, `data/`, ledger conventions, or the `hooks.v1.json` project template — the installer covers the full surface.

The isolated fixture at `tests/fixtures/devin-plugin-prototype/.devin-plugin/plugin.json` contains no skills or MCP servers. It was accepted by `devin plugins install --local` under earlier validated CLI versions, and a first invocation without `--local` correctly refused to sync a local path to Devin Cloud; the local registration was removed after verification. The plugin interface has no changelog entries between documented releases, so the fixture remains valid under the current CLI.

## Sandbox and permissions (verified 2026-12-10, CLI 3000.17.16)

`devin --sandbox` (Research Preview) gives OS-level isolation for `exec` — writable roots, network filtering — and pairs with `--permission-mode autonomous`. It is the recommended way to run the bundle unattended on managed projects. Platform constraint: on Windows the sandbox requires Devin running inside WSL 2; sessions that pass `--sandbox` refuse to start outside WSL.

In `3000.17.16`, `--help` lists `normal` as the canonical default mode and `autonomous` as a sandbox-only mode. The legacy `auto` spelling is still accepted as an alias (verified with `devin --permission-mode auto version`). `--permission-mode autonomous` without `--sandbox` exits 1 before session start, and `--sandbox` on native Windows exits 1 with the WSL 2 requirement. The bundle template does not pin `permission_mode`, so the CLI default remains the validated surface.

Since `3000.11.92`, sandbox permission prompts can offer `sandbox.excluded.allow` (run a command outside the sandbox permanently), and `Write(...)` allow rules auto-approve matching file edits in autonomous mode.

The user-level `config.json` template ships native deny rules that cover the destructive-gate's secret-file cases at CLI level (a deny rule always wins, no prompt):

```json
"permissions": {
  "deny": ["Write(**/.env*)", "Write(**/credentials*)", "Read(**/.env*)"]
}
```

Command-pattern analysis (`rm -rf`, force-push, pipe-to-shell) stays in the Python destructive gate — `permissions` rules match tool/path scopes, not command content.

## Installer verification (verified 2026-12-10, CLI 3000.17.16)

Run installers only against redirected temporary homes during automated compatibility checks. A valid simulation installs all skills and leaves the real user configuration untouched.

Windows uses a process-local temporary `APPDATA`. Unix uses a process-local temporary `XDG_CONFIG_HOME` or `HOME`, according to the installer contract.

## Primary sources (verified 2026-12-10, CLI 3000.17.16)

- Devin CLI stable changelog: https://docs.devin.ai/cli/changelog/stable
- Plugins: https://docs.devin.ai/cli/extensibility/plugins
- Lifecycle hooks: https://docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks
