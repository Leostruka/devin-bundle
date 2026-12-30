"""Envelope contract v2 coverage guard (#593, hardened #601).

Every agent-facing wrapper listed in .devin/docs/CLI-CONTRACT.md must
emit api_version=2 plus meta.answered_by provenance on its JSON
responses. Each wrapper is probed in a real subprocess on a safe,
side-effect-free invocation; the parsed stdout must carry the markers.
Static text checks cannot see runtime breakage (e.g. a manifest that
parses but is not a dict), so this is the authoritative guard.

When adding a new wrapper, extend PROBES and the contract doc.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_VERSION = json.loads(
    (ROOT / "manifest.json").read_text(encoding="utf-8"))["version"]

# (wrapper path, argv that yields a JSON envelope without side effects,
#  expected answered_by.wrapper)
PROBES = [
    ("scripts/check-export-regression.py", [], "check-export-regression"),
    ("scripts/validate-skill-intake.py", ["nonexistent-probe.json", "--json"],
     "validate-skill-intake"),
    ("scripts/ops-status.py", ["--json"], "ops-status"),
    ("scripts/validate-eval-manifest.py", ["nonexistent-probe.json", "--json"],
     "validate-eval-manifest"),
    ("scripts/build-capability-index.py", ["--json"], "build-capability-index"),
    ("scripts/probe-host-capabilities.py", ["--json"], "probe-host-capabilities"),
    ("scripts/cli-release-probe.py",
     ["--out", "{tmp_path}/cli-release-probe-out", "--version-label", "bad/../x"],
     "cli-release-probe"),
    ("scripts/probe-model-pricing.py", ["--json", "--no-write", "--timeout", "5"],
     "probe-model-pricing"),
    ("scripts/tool-category-curation.py",
     ["pending", "--registry", "nonexistent-probe.json"],
     "tool-category-curation"),
    ("scripts/sync-live.py", ["x", "--dry-run", "--live", "z"], "sync-live"),
    ("scripts/session-janitor.py", ["inventory", "--db", "nonexistent-probe.db"],
     "session-janitor"),
    ("scripts/hook-cost-report.py",
     ["--metrics", "nonexistent-metrics.jsonl", "--json"],
     "hook-cost-report"),
    ("scripts/autonomy-preflight.py",
     ["--mode", "sandbox", "--write-root", ".", "--json"],
     "autonomy-preflight"),
    ("scripts/ratchet-gate.py",
     ["--config", "nonexistent-ratchets.json", "--check"],
     "ratchet-gate"),
    # missing root is the offline deterministic stamped error path
    ("scripts/worktree-registry.py",
     ["inspect", "--root", "nonexistent", "--json"],
     "worktree-registry"),
    ("scripts/untrusted-content-gate.py",
     ["--probe", "webfetch", "--json"],
     "untrusted-content-gate"),
    ("scripts/delegation_contract.py",
     ["validate", "nonexistent-probe.json", "--json"],
     "delegation-contract"),
    # missing summary file is the offline deterministic stamped error path
    ("scripts/fleet-monitor.py",
     ["--no-devin-ls", "--summary-file", "nonexistent-probe.json",
      "--state-dir", "probe-state"], "fleet-monitor"),
    ("scripts/run-ledger.py",
     ["--ledger", "nonexistent-probe.jsonl", "--open-blockers", "--json"],
     "run-ledger"),
    ("scripts/fanout-gate.py", ["--active", "0", "--report"], "fanout-gate"),
    ("extensions/devin-memory/wrapper.py", ["--json", "status"], "devin-memory"),
    ("extensions/devin-memory/distill.py",
     ["sessions", "--db", "nonexistent-probe.db"], "devin-memory-distill"),
    ("extensions/agent-reach/wrapper.py", [], "agent-reach"),
    ("extensions/voicebox/wrapper.py", [], "voicebox"),
    ("extensions/media-tools/beat_analyze.py",
     ["nonexistent-input.wav", "--license", "X", "--origin", "Y"],
     "media-tools"),
    ("extensions/ui-oracle/oracle.py",
     ["capture", "--endpoint", "127.0.0.1:9"], "ui-oracle"),
    ("extensions/hyperframes/wrapper.py", [], "hyperframes"),
    ("extensions/gcal/wrapper.py", [], "gcal"),
    ("extensions/offsec-tools/wrapper.py", ["capabilities"], "offsec-tools"),
    ("extensions/rea-ops/wrapper.py", ["capabilities"], "rea-ops"),
    ("extensions/workflow-packs/packs.py",
     ["lint", "nonexistent-pack-dir"], "workflow-packs"),
    ("extensions/rz-ops/wrapper.py", ["capabilities"], "rz-ops"),
    ("extensions/stock-footage/fetch.py",
     ["search", "--query", "contract-probe"], "stock-footage"),
    ("extensions/blender-operator/wrapper.py", ["status"],
     "blender-operator"),
    ("extensions/comfyui-operator/wrapper.py", ["status"],
     "comfyui-operator"),
    ("extensions/output-evidence/store.py",
     ["--root", "nonexistent-probe-root", "stats"],
     "output-evidence-store"),
    ("extensions/laya-tools/laya_cli.py", ["--self-test"], "laya-tools"),
    # wave-5 utility CLIs (#604): SSRF-denied URL, missing-dep, missing
    # file, and binary-missing paths all emit JSON offline.
    ("extensions/scrape-tools/scrape.py",
     ["http://127.0.0.1/", "--css", "x"], "scrape-tools"),
    ("extensions/scrape-tools/parse.py",
     ["manifest.json", "--css", "x"], "scrape-tools"),
    ("extensions/scrape-tools/dom_elements.py",
     ["nonexistent.json"], "scrape-tools"),
    ("extensions/asr/bootstrap.py", ["--model", "bad!"], "asr"),
    ("extensions/asr/transcribe.py", ["manifest.json"], "asr"),
    # --envelope is opt-in: result envelope when index exists, stamped
    # missing-index JSON otherwise - deterministic contract either way.
    ("extensions/code-graph/query.py",
     [".", "files", "zzz-probe", "--envelope"], "code-graph"),
    # wave-6 computer-use (#604): the 8 skill-invoked entry CLIs plus
    # cu_motion's shared JsonParser error path all emit stamped JSON on
    # dependency-free paths (binding lookup, usage error, doctor report).
    ("extensions/computer-use/terminal.py", ["info"], "computer-use"),
    ("extensions/computer-use/screenshot.py", [], "computer-use"),
    ("extensions/computer-use/mouse.py", [], "computer-use"),
    ("extensions/computer-use/type_text.py", [], "computer-use"),
    ("extensions/computer-use/record.py", [], "computer-use"),
    ("extensions/computer-use/profile.py", ["bogus"], "computer-use"),
    ("extensions/computer-use/env.py", ["doctor"], "computer-use"),
    ("extensions/computer-use/browser.py", ["status"], "computer-use"),
    # __main__-only utility CLIs (wave-7 sweep of the same extension):
    # daemon-absent error path is deterministic on any host.
    ("extensions/computer-use/cu_events.py", ["drain"], "computer-use"),
    # cu_confirm status is deterministic offline: daemon-absent stamped
    # JSON on any host (F8 confirm substrate).
    ("extensions/computer-use/cu_confirm.py", ["status"], "computer-use"),
    # wave-8 skill-referenced extension CLIs (#604): every argv below is
    # an offline deterministic path - usage error, missing input, or a
    # self-test/validate mode. jxl_bootstrap is excluded from probes
    # (its only JSON path performs a toolchain install); the static
    # marker check still covers it.
    ("extensions/ai-tools/abliterator.py", [], "ai-tools"),
    ("extensions/ai-tools/adapter_expand.py", ["--self-test"], "ai-tools"),
    ("extensions/ai-tools/bitnet_adapter.py", ["--self-test"], "ai-tools"),
    ("extensions/ai-tools/dory_sweep.py",
     ["--cases", "nope", "--loops", "1"], "ai-tools"),
    ("extensions/ai-tools/heldout_batch.py",
     ["--manifest", "nope"], "ai-tools"),
    ("extensions/ai-tools/offload_plan.py",
     ["--backend", "bitnet.cpp"], "ai-tools"),
    ("extensions/ai-tools/prompt_compiler.py", [], "ai-tools"),
    ("extensions/ai-tools/vllm_tpu_runner.py",
     ["--check-only"], "ai-tools"),
    ("extensions/ai-tools/weight_patch.py", [], "ai-tools"),
    ("extensions/media-tools/ascii_mancer.py", [], "media-tools"),
    ("extensions/media-tools/ansi_wallpaper.py",
     ["--input", "nonexistent-probe.png", "--out", "{tmp_path}/probe.ansi"],
     "media-tools"),
    ("extensions/media-tools/media_verify.py",
     ["nope.mp4", "--plan", "nope.json"], "media-tools"),
    ("extensions/media-tools/media_preflight.py",
     ["nope.json"], "media-tools"),
    ("extensions/media-tools/media_osint.py",
     ["prepare", "--links", "nonexistent-probe-links.txt",
      "--out", "{tmp_path}/media-osint-probe"], "media-tools"),
    ("extensions/code-graph/precise.py",
     ["nonexistent-root-probe"], "code-graph"),
    ("extensions/media-tools/grainrad.py", [], "media-tools"),
    ("extensions/media-tools/jxl.py",
     ["identify", "nope"], "media-tools"),
    ("extensions/media-tools/playblast_ingest.py",
     ["nope.mp4"], "media-tools"),
    ("extensions/media-tools/update_tooooools_db.py",
     ["--dry-run"], "media-tools"),
    ("extensions/remotion-render/composite.py",
     ["-o", "{tmp_path}/probe-composite.out", "a.png", "b.png"],
     "remotion-render"),
    ("extensions/remotion-render/plan_check.py", [], "remotion-render"),
    ("extensions/remotion-render/render.py",
     ["--workdir", "nope", "plan.json"], "remotion-render"),
    ("extensions/design-intelligence/design_lint.py",
     ["nonexistent", "--json"], "design-intelligence"),
    ("extensions/design-intelligence/look_ledger.py",
     ["compare", "nope", "nope2"], "design-intelligence"),
    ("extensions/design-intelligence/validate_csv.py",
     ["--json"], "design-intelligence"),
    ("extensions/image-forensics/eval_set.py",
     ["--real", "nope", "--synth", "nope"], "image-forensics"),
    ("extensions/image-forensics/metadata.py", [], "image-forensics"),
    ("extensions/image-forensics/verdict.py",
     ["nope"], "image-forensics"),
    # wave-9 remaining extension emitters + graph-query (#604): doctor
    # reports, missing-input errors, resume/diff on absent state - all
    # offline deterministic.
    ("extensions/laya-compactor/compact.py",
     ["-o", "{tmp_path}/probe-compact.out", "nope"], "laya-compactor"),
    ("extensions/ppisp-prep/photo_qc.py", ["nope"], "ppisp-prep"),
    ("extensions/ppisp-prep/ppisp_runner.py", ["doctor"], "ppisp-prep"),
    # GPU training harness: --doctor is the offline no-training surface.
    ("extensions/ppisp-prep/synth_harness.py", ["--doctor"], "ppisp-prep"),
    ("extensions/mesh-utils/meshops.py", ["doctor"], "mesh-utils"),
    ("extensions/api-bridge/bridge.py", ["doctor"], "api-bridge"),
    ("extensions/api-bridge/bridge.py",
     ["init-lean-config", "{tmp_path}/lean-home", "--profile", "empty"],
     "api-bridge"),
    ("extensions/diagram-tools/plantuml_renderer.py",
     ["--self-test"], "diagram-tools"),
    ("extensions/harness-tree/ns.py",
     ["resume", "nonexistent"], "harness-tree"),
    ("extensions/harness-tree/tree.py",
     ["diff", "nope", "nope2"], "harness-tree"),
    ("scripts/graph-query.py", ["probe-test"], "graph-query"),
    # wave-10 (#604): laya-tools sub-tools, missed ext files, and
    # skill-referenced non-hook scripts. All offline deterministic.
    ("extensions/laya-tools/fit_calibration.py",
     ["--manifest", "nope"], "laya-tools"),
    ("extensions/laya-tools/layad.py", [], "laya-tools"),
    ("extensions/laya-tools/capture_eval.py",
     ["--draft", "nope", "--config", "x", "--out",
      "{tmp_path}/capture-eval.out"], "laya-tools"),
    ("extensions/laya-tools/doc_coverage.py",
     ["--changed", "x", "--map", "nope"], "laya-tools"),
    ("extensions/laya-tools/eval_decisions.py",
     ["--manifest", "nope", "--mode", "evaluate", "--out",
      "{tmp_path}/eval-decisions.out"], "laya-tools"),
    ("extensions/laya-tools/shadow_compare.py",
     ["--incumbent", "nope", "--challenger", "nope2", "--cases", "nope3"],
     "laya-tools"),
    ("extensions/laya-tools/explore.py",
     ["--keywords", "x", "--question", "q"], "laya-tools"),
    ("extensions/laya-tools/filebool.py",
     ["--glob", "nope", "--question", "q"], "laya-tools"),
    ("extensions/laya-tools/laya_worker.py", [], "laya-tools"),
    ("extensions/laya-tools/review_gate.py", [], "laya-tools"),
    ("extensions/laya-tools/bootstrap.py", ["--dry-run"], "laya-tools"),
    ("extensions/blender-operator/camera_blocking.py",
     ["--out", "{tmp_path}/camera-probe"], "blender-operator"),
    ("extensions/code-graph/detect_changes.py", [], "code-graph"),
    ("scripts/check-tools.py", ["--json"], "check-tools"),
    ("scripts/context-budget.py", ["--json"], "context-budget"),
    ("scripts/decision-queue.py", ["--pending"], "decision-queue"),
    ("scripts/done-evaluator.py", [], "done-evaluator"),
    ("scripts/focus.py", ["report", "--json"], "focus"),
    ("scripts/install-ledger.py", ["reconcile"], "install-ledger"),
    ("scripts/sync-manifest.py", ["--check"], "sync-manifest"),
    ("scripts/generate-skill-tiers.py", ["--check"], "generate-skill-tiers"),
    # missing live root is the offline deterministic stamped error path
    ("scripts/managed-reconcile.py",
     ["--live", "nonexistent-probe-live", "--no-audit"],
     "managed-reconcile"),
    ("scripts/behavioral-eval.py", ["validate", "nonexistent.case.json"],
     "behavioral-eval"),
    ("scripts/dep-audit.py", [], "dep-audit"),
    ("scripts/spec-consistency.py", ["nonexistent"], "spec-consistency"),
    ("scripts/review-provenance.py", ["nonexistent"], "review-provenance"),
    ("scripts/review-findings.py",
     ["tests/fixtures/review-ledger.md", "--json"], "review-findings"),
    ("scripts/subagent-trace.py", [], "subagent-trace"),
    # issue-612 adaptive git/github engine: offline-safe battery; --timeout
    # bounds each git/gh probe so the subprocess run stays fast without
    # network or gh auth.
    ("scripts/phase-zero.py", ["--timeout", "5"], "phase-zero"),
    ("scripts/self_improvement_cloud.py",
     ["--dry-run", "--prompt-file", "nonexistent-probe.md"],
     "self-improvement-cloud"),
    ("scripts/github_webflow_commit.py",
     ["--repo", "owner/repo", "--branch", "improvement/probe",
      "--file", "nonexistent-probe.txt", "--message", "probe"],
     "github-webflow-commit"),
    ("scripts/agent_pipeline_preflight.py",
     ["--repo", "owner/repo", "--role", "implementer",
      "--fixture", "nonexistent-probe.json"],
     "agent-pipeline-preflight"),
    ("scripts/agent_merge_policy.py",
     ["--repo", "owner/repo", "--fixture", "nonexistent-probe.json",
      "--policy", "nonexistent-policy.json"],
     "agent-merge-policy"),
    ("scripts/agent_pipeline_controller.py",
     ["--repo", "owner/repo", "--role", "radar",
      "--state-dir", "probe-state", "--policy", "nonexistent-policy.json"],
     "agent-pipeline-controller"),
    ("scripts/agent_pipeline_supervisor.py",
     ["--repo", "invalid-repo-shape", "--once"],
     "agent-pipeline-supervisor"),
    ("scripts/agent_merge_execute.py",
     ["--repo", "invalid-repo-shape", "--pr", "1"],
     "agent-merge-execute"),
    # wave-11 (#604): last dict-JSON emitters in scripts/. Remaining
    # unstamped prints are hook-protocol output or bare arrays.
    ("scripts/roadmap-board.py", ["--json"], "roadmap-board"),
    ("scripts/ship-metrics.py", ["report"], "ship-metrics"),
    ("scripts/rules-coverage.py", ["nonexistent"], "rules-coverage"),
    # held-out completeness pass: stamped CLIs that had no probe row
    # (caught by tests/held-out/test_envelope_completeness.py).
    ("extensions/computer-use/cu_bench.py", ["--dry-run"], "computer-use"),
    ("extensions/computer-use/cu_dom_picker.py",
     ["--snapshot", "nope", "--goal", "x"], "computer-use"),
    ("extensions/computer-use/cu_notify.py", ["t", "m"], "computer-use"),
    ("extensions/computer-use/cu_ocr.py",
     ["find", "x", "--window", "0"], "computer-use"),
    ("extensions/computer-use/cu_overlay.py", ["--hold", "1"], "computer-use"),
    ("extensions/computer-use/cu_probe.py", ["--at", "0,0"], "computer-use"),
    ("extensions/computer-use/cu_scope.py", ["--list"], "computer-use"),
    ("extensions/computer-use/cu_taskrunner.py",
     ["stop", "nonexistent"], "computer-use"),
    ("extensions/computer-use/cu_wgc.py", ["caps"], "computer-use"),
    ("extensions/design-intelligence/search.py",
     ["x", "--json"], "design-intelligence"),
    # holistic-review pass: tool emitters misfiled as hook-protocol
    # (pulse, simplify-scan), literal-JSON emitters (changelog-refs),
    # sys.stdout.buffer.write skill CLIs, and ui-dsl.
    ("scripts/pulse.py", ["--dry-run"], "pulse"),
    ("scripts/simplify-scan.py",
     ["--root", "nonexistent"], "simplify-scan"),
    ("scripts/changelog-refs.py", [], "changelog-refs"),
    ("extensions/ui-dsl/ui_dsl.py",
     ["benchmark", "--fixture", "nonexistent"], "ui-dsl"),
    # emit error path: missing input -> stamped ok:false envelope
    ("extensions/ui-dsl/ui_dsl.py",
     ["emit", "--input", "nonexistent.dsl", "--format", "a2ui"],
     "ui-dsl"),
    ("skills/youtube-fetcher/scripts/fetch.py",
     ["validate", "dQw4w9WgXcQ"], "youtube-fetcher"),
    # --dry-run prints the stamped record envelope with no ledger write
    ("scripts/log-refinement.py",
     ["--type", "hook", "--target", "probe", "--change", "c",
      "--evidence", "e", "--dry-run"], "log-refinement"),
    # fixture-mini project: scan cost is O(.devin size); the repo tree grew
    # contention-flaky under xdist (C157 class, 90s timeout). Contract under
    # test is the envelope stamp, not scan performance on big trees.
    ("skills/devin-config/scripts/devin-manager.py",
     ["scan", "tests/fixtures/devin-scan-mini"], "devin-config"),
    ("skills/structured-knowledge-extraction/scripts/extract.py",
     ["search", "x", "nonexistent-proj"],
     "structured-knowledge-extraction"),
    ("skills/knowledge-modeling/scripts/extract.py",
     ["search", "x", "nonexistent-proj"], "knowledge-modeling"),
    ("skills/grilling/scripts/stop-server.py",
     ["nonexistent"], "grilling"),
    ("skills/skill-docs/scripts/skill_docs.py",
     ["manifest"], "skill-docs"),
    ("skills/skill-docs/scripts/skill_docs.py",
     ["resolve", "mcp", "--alternatives", "1"], "skill-docs"),
    ("skills/leo/scripts/leo_menu.py",
     ["menu", "--root", "."], "leo-menu"),
    ("skills/mcp-governance/scripts/mcp-pin.py",
     ["check", "--config", "nonexistent.json"], "mcp-pin"),
]

# Keys that could turn a probe into a real network call.
PROBE_ENV = {k: v for k, v in os.environ.items()
             if k not in ("PEXELS_API_KEY", "PIXABAY_API_KEY")}


def test_all_listed_wrappers_exist():
    missing = [w for w, _, _ in PROBES if not (ROOT / w).is_file()]
    assert not missing, f"wrapper paths missing: {missing}"


def test_probe_output_paths_use_tmp_isolation():
    """Parallel probes must not share user-named output paths."""
    offenders = []
    for rel, argv, wrapper in PROBES:
        for i, arg in enumerate(argv[:-1]):
            if arg in ("--out", "-o", "--output", "--output-json",
                       "--output-md"):
                target = argv[i + 1]
                if not target.startswith("{tmp_path}/"):
                    offenders.append((rel, wrapper, arg, target))
    assert not offenders, f"shared probe output paths: {offenders}"


def test_wrappers_emit_api_version_and_provenance():
    """Static marker check - cheap smoke; the subprocess probes below
    are the authoritative runtime guard. Files that stamp via a shared
    helper (st_common.emit/_emit) don't carry the literals themselves."""
    markers = ('"api_version"', "'api_version'", "_bundle_version",
               "_stamp(", "st_common.emit(", "_emit(", "_envelope")
    for rel, _, _ in PROBES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert any(m in text for m in markers), \
            f"{rel}: no contract v2 stamp site found"


@pytest.mark.parametrize("rel,argv,wrapper", PROBES,
                         ids=[w for _, _, w in PROBES])
def test_wrapper_emits_contract_v2(rel, argv, wrapper, tmp_path):
    env = PROBE_ENV
    if wrapper == "devin-memory":
        state = str(tmp_path / "local-state")
        env = dict(PROBE_ENV, LOCALAPPDATA=state, XDG_STATE_HOME=state)
    run_argv = [arg.replace("{tmp_path}", str(tmp_path)) for arg in argv]
    proc = subprocess.run(
        [sys.executable, str(ROOT / rel)] + run_argv,
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=90, env=env, cwd=str(ROOT))
    payload = json.loads(proc.stdout)
    assert payload.get("api_version") == 2, \
        f"{wrapper}: api_version={payload.get('api_version')!r}"
    answered = payload.get("meta", {}).get("answered_by", {})
    assert answered.get("wrapper") == wrapper, \
        f"{wrapper}: answered_by.wrapper={answered.get('wrapper')!r}"
    assert answered.get("bundle") == MANIFEST_VERSION, \
        f"{wrapper}: answered_by.bundle={answered.get('bundle')!r} " \
        f"(manifest {MANIFEST_VERSION})"


# Files whose JSON stdout must route through the stamp. Derived from
# PROBES plus emit-only siblings that share the same _dumps funnel.
def _stamped_files():
    import glob
    out = set(rel for rel, _, _ in PROBES)
    out.add("skills/context-hygiene/scripts/fold_store.py")
    for rel in list(out):
        d = os.path.dirname(rel)
        if d.startswith("extensions/"):
            out.update(g.replace(os.sep, "/") for g in glob.glob(
                os.path.join(d, "*.py"), root_dir=str(ROOT)))
    return sorted(out)


@pytest.mark.parametrize("rel", _stamped_files(),
                         ids=[os.path.basename(r) for r in _stamped_files()])
def test_no_unstamped_stdout_pattern(rel):
    """Guard the two bypass classes found in review: direct
    `print(json.dumps(...))` and assign-then-print `x=json.dumps();
    print(x)`. Both must route through `_dumps`/`_stamp`."""
    import ast
    src = (ROOT / rel).read_text(encoding="utf-8")
    if ("_BUNDLE_VERSION_CACHE" not in src and "_envelope" not in src
            and "st_common" not in src and "_emit" not in src):
        pytest.skip(f"{rel}: not a stamped emitter")
    tree = ast.parse(src)
    assigns = {}
    stamped_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Attribute) \
                and node.value.func.attr == "dumps":
            assigns[node.targets[0].id] = node.lineno
        # names routed through the stamp funnel: _stamp(x) / emit(x) /
        # y = _stamp(x) / y = _dumps(x) - dump of those names is stamped
        if isinstance(node, ast.Call) and isinstance(
                node.func, ast.Name) and node.func.id in (
                "_stamp", "_dumps", "emit", "_emit"):
            for a in node.args:
                if isinstance(a, ast.Name):
                    stamped_names.add(a.id)
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) \
                and isinstance(node.value, ast.Call) \
                and isinstance(node.value.func, ast.Name) \
                and node.value.func.id in ("_stamp", "_dumps",
                                           "emit", "_emit"):
            stamped_names.add(node.targets[0].id)
        if isinstance(node, ast.Call) and isinstance(
                node.func, ast.Name) and node.func.id == "print":
            for a in node.args:
                # Hook-protocol output (hookSpecificOutput/decision JSON
                # for the CLI) is not envelope-v2 CLI output - stamp only
                # applies to agent-facing tool JSON (C84 context-budget).
                seg = ast.get_source_segment(src, a) or ""
                if "hookSpecificOutput" in seg or '"decision"' in seg:
                    continue
                if isinstance(a, ast.Call) and isinstance(
                        a.func, ast.Attribute) and a.func.attr == "dumps":
                    pytest.fail(
                        f"{rel}:{a.lineno} print(json.dumps(...)) bypasses "
                        "_dumps funnel")
                if isinstance(a, ast.Name) and a.id in assigns:
                    pytest.fail(
                        f"{rel}:{a.lineno} print({a.id}) of json.dumps "
                        f"assigned at :{assigns[a.id]} bypasses _dumps")
        # stdout-channel writes containing an unstamped dumps/dump
        # call - the third bypass class (buffer.write, stdout.write,
        # writelines, os.write, json.dump(..., sys.stdout))
        STDOUT_WRITE_OK = {
            # documented bare-array --json back-compat (CLI-CONTRACT);
            # --envelope is the stamped route
            "extensions/code-graph/query.py",
            # daemon stdin/stdout pipe transport - raw JSON-lines;
            # inner script payloads self-stamp via their own _dumps
            "extensions/computer-use/cu_session.py",
        }
        if rel in STDOUT_WRITE_OK:
            continue
        if isinstance(node, ast.Call):
            fn = node.func
            stdout_write = False
            if isinstance(fn, ast.Attribute) and fn.attr in (
                    "write", "writelines"):
                recv = fn.value
                if isinstance(recv, ast.Attribute) and recv.attr == "stdout":
                    stdout_write = True  # sys.stdout.write / .buffer.write
                elif isinstance(recv, ast.Attribute) and recv.attr == "buffer" \
                        and isinstance(recv.value, ast.Attribute) \
                        and recv.value.attr == "stdout":
                    stdout_write = True
            if isinstance(fn, ast.Attribute) and fn.attr == "write" \
                    and isinstance(fn.value, ast.Name) and fn.value.id == "os":
                stdout_write = True  # os.write(...)
            if isinstance(fn, ast.Attribute) and fn.attr == "dump" \
                    and isinstance(fn.value, ast.Name) and fn.value.id == "json" \
                    and any(isinstance(a, ast.Attribute) and a.attr == "stdout"
                            for a in node.args[1:]):
                stdout_write = True  # json.dump(x, sys.stdout)
            if stdout_write:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and isinstance(
                            sub.func, ast.Attribute) and sub.func.attr in (
                            "dumps", "dump"):
                        stamped_call = any(
                            isinstance(a, ast.Call) and isinstance(
                                a.func, ast.Name) and a.func.id in (
                                "_stamp", "_dumps", "emit", "_emit")
                            for a in sub.args) or any(
                            isinstance(a, ast.Name)
                            and a.id in stamped_names
                            for a in sub.args)
                        if not stamped_call:
                            pytest.fail(
                                f"{rel}:{sub.lineno} stdout write of "
                                "unstamped json.dumps/dump bypasses "
                                "_dumps funnel")


def test_fold_store_save_emits_contract_v2(tmp_path):
    """fold_store save needs stdin + FOLD_STORE_DIR (writes a record
    file) so it can't ride the shared PROBES runner."""
    env = dict(PROBE_ENV, FOLD_STORE_DIR=str(tmp_path))
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "skills/context-hygiene/scripts/fold_store.py"),
         "save", "probe", "--summary", "p"],
        input="x", capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=30, env=env, cwd=str(ROOT))
    payload = json.loads(proc.stdout)
    assert payload.get("api_version") == 2
    answered = payload.get("meta", {}).get("answered_by", {})
    assert answered.get("wrapper") == "fold_store"
    assert answered.get("bundle") == MANIFEST_VERSION
