# CLI envelope contract v2

JSON responses from bundle extension wrappers follow a shared envelope
so agents can identify provenance and version at call time.

Scope note: `extensions/*` wrappers only. `scripts/` tools emit ad-hoc
JSON consumed by hooks/repo runs (drift already covered by the install
ledger's `scripts/` tracking); hook-internal JSON goes to the hook
runtime, not agents.

## Shape

Success and error responses are flat JSON objects. Every response carries:

```json
{
  "api_version": 2,
  "status": "ok | missing | error | rejected | timeout | degraded",
  "meta": {
    "answered_by": {
      "bundle": "3.21.0",
      "wrapper": "<extension-name>"
    }
  }
}
```

Domain fields stay flat alongside (`command`, `stdout`, `stderr`,
`duration_s`, `action`, `result`, `error`, `ok`, ...). `ok` is kept where
a wrapper already emitted it; `status` remains the primary signal.
Consumers MUST ignore unknown keys (forward-compatible).

## Provenance

`meta.answered_by.bundle` is the bundle version read from the nearest
`manifest.json` ancestor of the running file. It resolves identically
from the repo layout (`extensions/<name>/wrapper.py`) and the live
install (`%APPDATA%/devin/extensions/<name>/wrapper.py`), because
`manifest.json` sits at the install root in both. A stale live copy is
thus identifiable at call time instead of only at ledger reconcile
(the class fixed in #582).

Only a JSON object with a `"name"` key counts as the bundle manifest:
malformed JSON, non-dict JSON (`null`, `[]`), and unrelated files yield
`bundle: ""` (honest unknown, never fabricated). The walk uses
`Path(__file__).absolute()` so a junctioned/symlinked install reports
the version of the tree it was invoked from, not the resolved target.

## Implementation pattern (uniform)

Every covered wrapper carries the same three-function block:

- `_bundle_version()` - cached manifest lookup described above.
- `_answered_by()` - returns `{"bundle": ..., "wrapper": "<name>"}`.
- `_stamp(payload)` - in-place: forces `api_version = 2`, replaces a
  non-dict `meta` with `{}`, then `setdefault("answered_by", ...)` so a
  passthrough payload's own `answered_by` is preserved.

`_stamp` runs at every JSON funnel: inside `envelope()` builders
*after* `env.update(extra)` (so `extra` cannot clobber the contract
keys), inside `emit()`/`_out()`/final-print for ad-hoc payloads, and on
help/usage JSON paths (routed through `emit()`). Non-dict payloads pass
through untouched.

The helpers are duplicated per wrapper on purpose: extensions install
as flat self-contained dirs, no shared import path exists. Exception:
files inside the same dir that already cross-import share the helpers
through a per-dir module - `scrape-tools/st_common.py`,
`computer-use/cu_envelope.py`, `laya-tools/laya_envelope.py`,
`asr/asr_envelope.py`, `ai-tools/ai_envelope.py`,
`media-tools/media_envelope.py`, `remotion-render/remotion_envelope.py`,
`image-forensics/forensics_envelope.py`,
`design-intelligence/design_envelope.py`,
`ui-dsl/ui_envelope.py`, and `scripts/bundle_envelope.py`
(`bind(wrapper)` for per-file names).
Deduplicated after independent review - one fix site per dir instead
of ~70 identical copies. Dirs with only 1-2 emitters keep a local
copy (ppisp-prep, harness-tree, mesh-utils,
laya-compactor, diagram-tools, code-graph, blender-operator,
api-bridge, workflow-packs).

## Covered entry points

Dedicated wrappers: agent-reach, voicebox, hyperframes, gcal (offline ICS-only since 2026-12-19),
offsec-tools, rea-ops, rz-ops, stock-footage, blender-operator,
comfyui-operator, laya-tools.

output-evidence (#749): `store.py` stamps all five
subcommands (put/query/recall/stats/gc); errors, including argparse usage
errors, always emit `{"ok": false}` envelopes and exit non-zero. `--root`
is accepted before or after the subcommand. Inline recall supports byte
ranges through `--start` and `--tail`; `--out` remains the complete-file
path and rejects ranged modes.

Utility CLIs (wave 5, #604): `scrape-tools/{scrape,parse,dom_elements}.py`
(shared stamp via `st_common.emit`) and `asr/{bootstrap,transcribe}.py`
(shared `asr_envelope._emit`).

`skill-docs/scripts/skill_docs.py`: `search`, `get`, `resolve`, `manifest`,
and `doctor` emit the same envelope. `resolve` is the progressive-discovery
fast path: one query returns the best skill body, `base_dir`, hash, and a
bounded alternatives list. In progressive homes a sibling `skills-library/`
is the corpus; otherwise the active `skills/` tree remains the default.

`code-graph/query.py`: `--json` keeps the historical bare-array output;
`--envelope` (top-level or per-subcommand) wraps results in
`{"ok", "result": [...], api_version, meta}`, and the missing-index
exit also emits a stamped `{"ok": false, "status": "missing"}` JSON
under `--json`/`--envelope`.

computer-use (wave 6, #604): the 8 skill-invoked entry CLIs -
`terminal.py`, `screenshot.py`, `mouse.py`, `type_text.py`, `record.py`,
`profile.py`, `env.py`, `browser.py` - stamp every `print(json.dumps(..))`
site via a local `_dumps(payload, **kw)` funnel (`json.dumps` composed
with `_stamp`). Shared modules that emit on a CLI's behalf are stamped
too: `cu_motion.py` (JsonParser usage errors), `cu_target.py`
(typed rejections), `cu_actions.py` (exception wrapper),
`cu_scope.py` (window-discovery CLI), and `cu_session_dispatch.py`
(daemon-unavailable paths under `$CU_SESSION=1`). The remaining
`__main__`-only utility CLIs (`cu_bench`, `cu_dom_picker`, `cu_events`,
`cu_notify`, `cu_ocr`, `cu_overlay`, `cu_probe`, `cu_session`,
`cu_taskrunner`, `cu_wgc`) are stamped as well - the extension's whole
JSON-on-stdout surface now carries v2.

Skill-referenced extension CLIs (wave 8, #604): `ai-tools` (9 files),
`media-tools` (9), `remotion-render` (3), `design-intelligence` (3),
`image-forensics` (3) - same `_dumps` funnel. Wave-8 media-tools count
was 6; `media-tools/ansi_wallpaper.py` (terminal ANSI/ASCII wallpaper
objective, media-driven-improvements issue 01) is the seventh,
`media-tools/media_verify.py` (post-render verification harness, issue
08) the eighth, and `media-tools/media_preflight.py` (heavy-media
generation preflight contract, synthesis R7) the ninth, all using the
shared `media_envelope` funnel. Non-stdout `json.dumps`
(e.g. `look_ledger` jsonl ledger writes) is intentionally NOT stamped;
only stdout JSON is the agent contract. Three crash-on-missing-arg bugs
were fixed in passing (`metadata.py`, `plan_check.py` no-args IndexError,
`look_ledger.py` unhandled file errors) - all now emit `{"ok": false}`
JSON with non-zero exit.

Remaining emitters (wave 9, #604): `laya-compactor`, `ppisp-prep`,
`mesh-utils`, `api-bridge`, `diagram-tools`,
`harness-tree`, plus `scripts/graph-query.py` (agent-facing
graph-before-grep retrieval). `ns.py resume` gained a JSON error path
(FileNotFoundError crash -> `{"ok": false}` + exit 1).

Final sweep (wave 10, #604): `extensions/laya-tools` sub-tools
(fit_calibration, layad, capture_eval, doc_coverage, eval_decisions,
explore, filebool, laya_worker, review_gate, bootstrap),
`extensions/blender-operator/camera_blocking.py`,
`extensions/code-graph/detect_changes.py`, and the nine
skill-referenced non-hook `scripts/` tools (check-tools,
context-budget, decision-queue, done-evaluator, focus, install-ledger,
dep-audit, spec-consistency, subagent-trace). `fit_calibration.py` and
`capture_eval.py` gained JSON error paths (OSError tracebacks ->
`{"ok": false}` + non-zero exit). This closes the agent-facing emit
surface: every `print(json.dumps` outside `system-control`'s separate
contract and hook-runtime infrastructure now carries v2.

Completeness wave (#610 follow-up): `pulse.py`, `simplify-scan.py`,
`changelog-refs.py`, `ui-dsl/ui_dsl.py` (benchmark + `{"ok":
false}` on unreadable input), `fold_store.py save`,
`devin-manager`/`devin-config` `devin-manager.py scan` (also fixed a
crash on JSON-array artifacts),
`youtube-fetcher/fetch.py`, `structured-knowledge-extraction/extract.py`,
`knowledge-modeling/search.py`, `grilling/scripts/stop-server.py`,
`scripts/review-provenance.py`, and `scripts/review-findings.py`.
`grilling/start-server.py` relays the spawned server's first line
verbatim (passthrough, deliberately unstamped).
`scripts/untrusted-content-gate.py` is a
hybrid hook/probe surface: hook output remains hook-protocol JSON, while
its offline `--probe webfetch --json` self-test is the stamped PROBES
contract row. `scripts/worktree-registry.py` is probed through its
missing-root stamped error path. `scripts/fleet-monitor.py` is probed
through its missing-summary-file stamped error path;
`scripts/run-ledger.py` through `--open-blockers` on a missing ledger;
`scripts/fanout-gate.py` through `--active 0 --report`;
`scripts/managed-reconcile.py` through its missing-live-root stamped
error path (`--live nonexistent-probe-live --no-audit`).
`scripts/tool-category-curation.py` is probed through `pending` on a
missing registry, a deterministic stamped error path with no writes.
`scripts/probe-host-capabilities.py` is probed through `--json`, which is
read-only and offline by default because network probing is explicit opt-in.
`scripts/cli-release-probe.py` is probed through its invalid version-label
error path, which emits stamped JSON before creating probe artifacts.
`scripts/session-janitor.py` is probed through `inventory` on a missing
database, a deterministic stamped error path; deletion flows only run
behind explicit `--apply` and are exercised in `tests/test_session_janitor.py`
against fixture databases and a fake `devin` binary, never the live CLI db.
`scripts/self_improvement_cloud.py` is probed through its missing prompt-file
stamped error path. Real cloud execution is explicit `--execute`; the default
dry-run creates no cloud session and no prompt artifact.
`scripts/github_webflow_commit.py` is probed through its missing input-file
stamped rejection path. Real GitHub mutation is explicit `--execute`; the
default dry-run performs no GitHub request and never prints file contents.
`scripts/agent_pipeline_preflight.py` is probed through its missing fixture
stamped error path. Live scanning is read-only against GitHub; state output is
limited to an explicit role-owned state directory.
`scripts/agent_merge_policy.py` is probed through its missing policy/fixture
stamped error path. The merge gate is read-only and never performs a merge.
`scripts/agent_pipeline_controller.py` is probed through its missing policy
stamped error path. It is dry-run by default; only explicit `--execute` may
launch one local Devin CLI role session.
`scripts/agent_pipeline_supervisor.py` is probed through its invalid repository
stamped rejection path. It sequences controller roles and only passes execution
through when `--execute` is explicit without `--dry-run`.
`scripts/agent_merge_execute.py` is probed through its invalid repository
stamped rejection path. It is dry-run by default; only explicit `--execute`
may perform the gated squash merge.
`tests/held-out/test_envelope_completeness.py`
now scans every CLI in extensions/scripts/skills: stamped files must be
in PROBES or explicitly excluded; unmarked JSON emitters must be
documented in UNSTAMPED; stale entries fail.

Media OSINT canonical extraction CLI
(`extensions/media-tools/media_osint.py`) is probed through the missing
links-file `prepare` error path. Its sibling modules
(`media_osint_common.py`, `media_osint_stages.py`, and
`media_osint_pipeline.py`) are implementation modules, not separate CLI
emitters; all agent-facing stdout funnels through `media_osint.py`.

## Adding a wrapper

1. Copy the `_bundle_version()` + `_answered_by()` + `_stamp()` block
   from any wrapped extension; call `_stamp(...)` at every JSON output
   funnel, including help/usage paths. If the extension already has a
   shared module (e.g. `st_common.py`), host the trio there once and
   route sibling prints through `emit(payload)`.
2. Add a `(path, argv, wrapper-name)` row to `PROBES` in
   `tests/test_envelope_contract_v2.py` - the test runs the wrapper in
   a real subprocess and asserts `api_version == 2`,
   `answered_by.wrapper`, and `answered_by.bundle == manifest.json`
   version. Pick an argv that emits JSON without side effects.
3. Probe live: run the wrapper once and confirm
   `meta.answered_by.bundle` equals `manifest.json` version.

## Out of scope

- `system-control` `sc_*` suite: governed by `sc_contract.py`
  (`SCHEMA_VERSION`), a separate wire contract. Evaluate separately.
- `code-graph/query.py --json` bare-array output: kept for
  back-compat; the opt-in `--envelope` flag is the contract path.
- `scripts/*.py` hook-protocol emitters (26 files): their stdout JSON is
  consumed by the Devin CLI hook runtime (permission decisions, nudges,
  gates), not parsed by agents as tool output - infrastructure, not an
  "answered_by" surface. This includes hook-protocol payloads outside
  the hook registry (`skill-picker.py`, `refine-review-prompt.py`,
  `token-saver.py`, `rl-resume-detect.py`): they print
  `hookSpecificOutput`/gate `decision` objects, not tool output.
  `pulse.py` was formerly in this class but now emits a stamped dict
  report - see PROBES.
- Bare-array JSON outputs are not envelope carriers: `_stamp` only
  stamps dicts, so `skills/*/scripts/query-memory.py --json`,
  `fold_store.py list|grep`, and any list-shaped emit stay as-is
  (`fold_store.py save` emits a dict and IS stamped - wave 11 fix).
- Protocol surfaces, not tool output: `computer-use/mcp_server.py`
  (JSON-RPC loop - extra keys could break strict MCP clients),
  `computer-use/cu_session.py` `--worker`/daemon transports (JSON-lines
  stdin/stdout pipe and loopback socket - inner script payloads are
  already self-stamped by their own `_dumps`), and
  `system-control/sc_cli.py` `_emit` (SCHEMA_VERSION contract) use
  `sys.stdout.write(json.dumps(...))`/raw `json.dumps` deliberately
  unstamped.
- `busybar`: no stdout-JSON emitters (`push.py` json.dumps is an HTTP
  payload, `listen.py` is a daemon listener).
- `system-control/sc_bench.py`: internal microbenchmark over the
  sc_* internals (perf numbers dict, `{"ok": false}` exits 2). Not an
  agent-facing tool - same separate-contract domain as sc_cli.
- `media-tools/jxl_bootstrap.py`: network bootstrap (downloads the
  cjxl binary with checksum verification) - every path fetches; no
  offline argv exists to probe. Excluded from PROBES; its emits still
  carry the stamp machinery.
- `computer-use/cu_taskrunner.py list`: bare-array output - covered
  instead via `stop <missing-id>` dict probe.
- `scripts/render-user-hooks.py`: stdout IS the generated hooks config
  document (piped into user config.json or `--merge`). Stamping would
  inject contract keys into a deliverable payload - config-document
  surface, not tool output.
- `.devin/evals/**/run_eval.py`: eval-harness test reports - dev-facing
  infrastructure, same class as `tests/`.
- `--detail brief|compact|full`: implemented on `stock-footage search`
  (default `full`). Note `full` output also gained an additive
  `result.detail` echo key - consumers ignoring unknown keys are
  unaffected. `install-ledger reconcile` defaults to `compact`: exact
  five-state counts plus at most 50 rows per state, with explicit
  `omitted_rows` and `truncated`; `--detail full` restores the uncapped
  legacy row lists for automation that needs every path.
  `subagent-trace --summary` defaults to `compact` and five returned rows:
  exact attention counts plus bounded lane rows without provenance,
  correlation internals, or source paths; `--detail full` restores those
  internals and `--max-records 0` remains the uncapped automation input.
  Passthrough wrappers otherwise defer verbosity to upstream tools.

## References

- Issue #593, PRs #594 (pilot), #595 (rollout waves 1-3), #601
  (runtime-verified guard + hardened provenance)
- Astryx CLI contract inspiration: `meta.answeredBy`, `apiVersion`
  (meta/astryx packages/cli/README)
