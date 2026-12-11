# Compaction threshold policy (ISSUE_08 C6)

validated_by: none (prose-only)

Decides when the agent is told to compact vs clear, and where each
threshold lives. Two cooperating mechanisms:

| Layer | File | Surface | Role |
|---|---|---|---|
| Agent-visible notice | `scripts/context-pressure.py` | `PostToolUse` via `post-exec.py` | WARN/CRITICAL/CLEAR text injected as additionalContext |
| Decision gate | `scripts/compact-gate.py` | `PostToolUse` (write/edit direct + exec/mcp via `post-exec.py`), `PostCompaction`, `UserPromptSubmit` (when wired) | laya shadow/assist recommendation: continue/prune/fold/handoff/clear |

## The measurable trigger: `p`

`p = (rules_tokens + mcp_tokens + tool_output_tokens + calls*200) / window`

- `tool_output_tokens`, `calls`: cumulative counters in
  `%APPDATA%\devin\context-pressure.json`, written by context-pressure.py
  on every PostToolUse(exec|mcp_call_tool).
- `rules_tokens`: size of AGENTS.md (repo or live, first found).
- `mcp_tokens`: `len(mcpServers) * 3000` when mcp_config.json exists.
- `window`: `context_window` of the `is_default_parent` model in
  `data/bundle-models.json`.

`p` is a proxy for live-context fill ratio, biased high (full tool outputs
counted even when the CLI truncates; user prompt + model output tokens not
counted). High-bias is the safe direction: thresholds fire early, never late.

## Thresholds and where they live

| Key | Value | Home | Meaning |
|---|---|---|---|
| `warn_pct` | 60 | `data/context-budget.json` -> `thresholds` (fallback `WARN_PCT` in context-pressure.py) | first agent-visible notice |
| `critical_pct` | 75 | same | "clear or compact soon" |
| `clear_recommended_pct` | 80 | same | "clear or compact now" |
| `eval_floor` | 0.25 | `.devin/laya/profile.json` -> `compact_gate` (fallback `DEFAULTS`) | below this the gate never evals, keeping laya calls near zero on fresh sessions |
| `compact_at` | 0.70 | same | eval every call; floor action escalates to `prune` |
| `force_at` | 0.80 | same | floor `prune` regardless of boundary state |
| `compact_to` | 0.40 | same | target residual for compact.py runs (informational) |
| `k_calls` | 8 | same | min calls between evals (rate limiter, not a trigger) |
| `cooldown_turns` | 10 | same | turns a notice suppresses repeats (rate limiter) |

Rationale chain: `eval_floor` (25%) sits far below `warn_pct` (60%) so the
gate gathers shadow decisions while pressure is still cheap. `compact_at`
(70%) sits between warn and critical, so the gate starts recommending just
past the first visible warning. `force_at` (80%) equals the
clear-recommended boundary where lost-in-the-middle is documented severe.

## Compact vs clear (Rule 18)

Default **clear**; compact only to preserve in-flight task intent. In the
gate this is encoded by the boundary classifier
(`compact-boundary-v1`: mid_task / stage_resolved / task_shifted):
`task_shifted` at pressure maps to handoff/clear rather than compacting
dead context; `mid_task` below force suppresses escalation past `fold`.

## Epoch reset on PostCompaction (C120, 2026-11-25)

The marker previously reset only on `session_id` change, >12h staleness,
or manual `--reset`. Real compactions (`PostCompaction` event) did not
reset it, so `tool_output_tokens` accumulated across epochs and `p`
inflated without bound. Observed **p = 20.6** in
`.devin/laya/shadow.jsonl`, with 179/603 evals at physically impossible
`p > 1.0` and 260 `prune` actions mostly triggered by residue.

Fix: `PostCompaction` hooks now include
`python scripts/context-pressure.py` (deletes the marker; next PostToolUse
recreates it for the same `session_id`) and `python
scripts/compact-gate.py` (clears digest/calls/turns/cooldown, keeps
`session_id`). Wired in `hooks.v1.json`, rendered to live config.json.
Held-out: `tests/test_compact_gate_thresholds.py` (3 tests).

## Observed state (2026-11-25, `scripts/laya-shadow-report.py`)

- 603 compact-gate evals across 8 sessions; actions only
  `continue` (343) / `prune` (260). `fold`, `handoff`, `clear` never
  chosen; `boundary` = `__none__` 603/603.
- Abstains dominate: `daemon_unreachable` 317 + `daemon_unavailable` 13
  (55% offline), `no_match` 165, `deadline_exceeded` 54, engine errors 54.
- Consequence: mode selection is currently the floor heuristic; the
  boundary model has not yet earned a real decision. Thresholds above are
  therefore calibrated to the heuristic path, not to model behavior.

## Calibration procedure

1. `python scripts/laya-shadow-report.py`, distribution check.
2. Correlate per-session max `p` with how the session actually ended
   (clean finish / clear / compact / crash). Sessions ending cleanly far
   below `compact_at` argue for lowering; sessions suffering lost-in-the-
   middle above `compact_at` argue it is correctly placed or high.
3. Change thresholds only in `.devin/laya/profile.json` /
   `data/context-budget.json` with the session sample cited. Never tune to
   a single hand-picked session (A2: held-out evidence or it did not
   happen). Pre-C120 data is poisoned by marker inflation; calibrate only
   on post-fix logs.

## Known limits

- `p` cannot see user-prompt tokens, model output tokens, or CLI-side
  truncation; it tracks tool-side accumulation only.
- A retrieval-probe harness (plant a fact early, query at rising `p`) is
  not built; `p` remains the proxy. If built, it belongs under
  `tests/held-out/` and would drive `compact_at` from measured retrieval
  degradation rather than convention.
- Post-compaction residual (`compact_to` target, compaction summary size)
  is not re-seeded. Post-reset `p` reads near zero until new outputs
  accumulate: mild under-estimate, safe direction.
