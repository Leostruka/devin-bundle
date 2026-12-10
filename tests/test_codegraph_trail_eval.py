"""Pinned Trail-Code evaluation evidence for the codegraph category.

The external tool is not a dependency of this repository. These tests pin the
versioned evidence artifacts and the adapter semantics; they do not install or
invoke Trail-Code except for CLI contracts that fail before tool discovery.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / ".devin" / "evals" / "codegraph"
HARNESS = EVAL / "bench_trail_code.py"
REPORT = EVAL / "trail-report-20261209.json"
COST = EVAL / "trail-code-cost-20261209.json"
LSP_REPORT = EVAL / "trail-lsp-report-20261209.json"
LSP_COST = EVAL / "trail-code-lsp-cost-20261209.json"
REPORT_20261210 = EVAL / "trail-report-20261210.json"
COST_20261210 = EVAL / "trail-code-cost-20261210.json"
LSP_REPORT_20261210 = EVAL / "trail-lsp-report-20261210.json"
LSP_COST_20261210 = EVAL / "trail-code-lsp-cost-20261210.json"
LATENCY_20261210 = EVAL / "latency-repeats-20261210.json"


def load_harness():
    spec = importlib.util.spec_from_file_location("bench_trail_code", HARNESS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_trail_report_is_versioned_local_evidence():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["tool"] == {
        "id": "trail-code",
        "package": "@trailhq/trail-code",
        "version": "0.30.5",
        "license": "MIT",
        "node": "v26.5.0",
    }
    assert report["telemetry"]["do_not_track"] == "1"
    assert report["telemetry"]["trail_init"] == "not run"
    assert len(report["tasks"]) == 11
    assert report["reproduction"]["harness"] == ".devin/evals/codegraph/bench_trail_code.py"
    assert "--no-gitignore" in report["reproduction"]["build"]
    assert "--no-ignore" in report["reproduction"]["build"]
    assert report["aggregate"]["macro_precision"] == 1.0
    assert report["aggregate"]["macro_recall"] == 0.72
    assert report["aggregate"]["mean_query_latency_ms"] == 695.0
    assert report["aggregate"]["max_query_latency_ms"] == 746.1
    assert sum(len(row["trail_code"]["noise"]) for row in report["tasks"]) == 0
    assert sum(len(row["trail_code"]["missed"]) for row in report["tasks"]) == 10


def test_trail_recall_split_explains_the_tradeoff():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    defs = [row for row in report["tasks"] if row["type"] == "defs"]
    refs = [row for row in report["tasks"] if row["type"] == "refs"]
    assert len(defs) == 5
    assert len(refs) == 6
    assert round(sum(row["trail_code"]["recall"] for row in defs) / len(defs), 3) == 1.0
    assert round(sum(row["trail_code"]["recall"] for row in refs) / len(refs), 3) == 0.486


def test_trail_cost_and_integration_evidence_are_explicit():
    cost = json.loads(COST.read_text(encoding="utf-8"))
    assert cost["package_install"]["node_modules_disk_mb"] == 310
    assert cost["package_install"]["package_disk_mb"] == 39
    assert cost["graph_build"]["cold_elapsed_s"] == 7.06
    assert cost["graph_build"]["files_parsed"] == 772
    assert cost["graph_build"]["graph_disk_mb"] == 51
    assert cost["graph_build"]["repo_status_after"] == "clean"
    observations = "\n".join(cost["integration_observations"])
    assert ".gitignore" in observations
    assert "--no-gitignore" in observations
    assert "trail init was not run" in observations
    assert "MSVC" in cost["package_install"]["source_build"]
    assert cost["telemetry_status"]["summary"] == "telemetry off because DO_NOT_TRACK is set"
    assert cost["telemetry_status"]["update_check"] == "off because DO_NOT_TRACK is set"


def test_refs_adapter_excludes_definition_locations():
    module = load_harness()
    payload = {"matches": [{
        "symbol": {"path": "extensions/example.py"},
        "hits": [{"path": "extensions/use.py", "relation": "calls"}],
    }]}
    assert module.extract_returned(payload, "defs") == {"extensions/example.py"}
    assert module.extract_returned(payload, "refs") == {"extensions/use.py"}


def test_refs_adapter_excludes_import_edges():
    module = load_harness()
    payload = {"matches": [{
        "symbol": {"path": "extensions/example.py"},
        "hits": [
            {"path": "importer.py", "relation": "imports"},
            {"path": "use.py", "relation": "references"},
        ],
    }]}
    assert module.extract_returned(payload, "refs") == {"use.py"}


def test_scoring_oracle_is_sensitive_to_mutated_trail_output():
    module = load_harness()
    payload = {"matches": [{
        "symbol": {"path": "extensions/example.py"},
        "hits": [{"path": "a.py", "relation": "calls"}, {"path": "b.py", "relation": "calls"}],
    }]}
    gold = {"a.py", "b.py"}
    full = module.score(module.extract_returned(payload, "refs"), gold)
    mutated = {"matches": [{
        "symbol": {"path": "extensions/example.py"},
        "hits": [{"path": "a.py", "relation": "calls"}],
    }]}
    reduced = module.score(module.extract_returned(mutated, "refs"), gold)
    assert full["recall"] == 1.0
    assert reduced["recall"] == 0.5
    assert reduced["missed"] == ["b.py"]


def test_harness_refuses_overwrite_before_external_tool_discovery(tmp_path):
    out = tmp_path / "report.json"
    out.write_text("{}", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(HARNESS), "--out", str(out),
         "--trail-cli", str(tmp_path / "missing-trail.js"),
         "--graph", str(tmp_path / "missing-graph")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)
    assert proc.returncode == 2
    envelope = json.loads(proc.stdout)
    assert envelope["ok"] is False
    assert "refusing overwrite" in envelope["error"]


def test_trail_evidence_has_no_workspace_absolute_paths():
    for path in (REPORT, COST):
        text = path.read_text(encoding="utf-8")
        assert "D:/" not in text
        assert "D:\\" not in text
        assert "ai_workspace" not in text


def test_trail_lsp_report_is_versioned_local_evidence():
    report = json.loads(LSP_REPORT.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["tool"]["version"] == "0.30.5"
    assert report["telemetry"]["do_not_track"] == "1"
    assert len(report["tasks"]) == 11
    assert report["aggregate"]["macro_precision"] == 1.0
    assert report["aggregate"]["macro_recall"] == 0.826
    assert report["aggregate"]["mean_query_latency_ms"] == 699.8
    assert report["aggregate"]["max_query_latency_ms"] == 760.1
    assert sum(len(row["trail_code"]["noise"]) for row in report["tasks"]) == 0
    assert sum(len(row["trail_code"]["missed"]) for row in report["tasks"]) == 6
    refs = [row for row in report["tasks"] if row["type"] == "refs"]
    assert round(sum(row["trail_code"]["recall"] for row in refs) / len(refs), 3) == 0.681


def test_trail_lsp_cost_is_explicit():
    cost = json.loads(LSP_COST.read_text(encoding="utf-8"))
    assert cost["pyright_install"]["version"] == "1.1.414"
    assert cost["pyright_install"]["license"] == "MIT"
    assert cost["pyright_install"]["node_modules_disk_mb"] == 93
    assert cost["graph_build"]["cold_elapsed_s"] == 77.15
    assert cost["graph_build"]["lsp_resolved_edges"] == 1237
    assert cost["graph_build"]["graph_disk_mb"] == 51
    assert cost["comparison_to_structural_build"]["lsp_build_slowdown_x"] == 10.9
    observations = "\n".join(cost["integration_observations"])
    assert "pyright-langserver was not present" in observations
    assert "Dynamic loading" in observations


def _recall_split(report):
    defs = [row for row in report["tasks"] if row["type"] == "defs"]
    refs = [row for row in report["tasks"] if row["type"] == "refs"]
    return (
        round(sum(row["trail_code"]["recall"] for row in defs) / len(defs), 3),
        round(sum(row["trail_code"]["recall"] for row in refs) / len(refs), 3),
    )


def test_trail_expanded_corpus_report_is_versioned_local_evidence():
    report = json.loads(REPORT_20261210.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["bench_version"] == 2
    assert report["tool"]["version"] == "0.30.5"
    assert report["telemetry"]["do_not_track"] == "1"
    assert len(report["tasks"]) == 20
    assert report["aggregate"]["macro_precision"] == 0.95
    assert report["aggregate"]["macro_recall"] == 0.721
    assert sum(len(row["trail_code"]["noise"]) for row in report["tasks"]) == 0
    assert sum(len(row["trail_code"]["missed"]) for row in report["tasks"]) == 15
    assert _recall_split(report) == (1.0, 0.492)
    zero = next(row for row in report["tasks"] if row["id"] == "refs-dispatch-table-01")
    assert zero["trail_code"]["recall"] == 0.0


def test_trail_expanded_cost_and_scope_are_explicit():
    cost = json.loads(COST_20261210.read_text(encoding="utf-8"))
    assert cost["package_install"]["node_modules_disk_mb"] == 310
    assert cost["package_install"]["package_disk_mb"] == 39
    assert cost["graph_build"]["cold_elapsed_s"] == 12.18
    assert cost["graph_build"]["files_parsed"] == 786
    assert cost["graph_build"]["nodes"] == 10686
    assert cost["graph_build"]["edges"] == 24315
    assert cost["graph_build"]["graph_disk_mb"] == 52
    assert "--only-dir" in cost["graph_build"]["command_shape"]
    assert ".devin/scratch" in "\n".join(cost["integration_observations"])
    assert cost["telemetry_status"]["summary"] == "telemetry off because DO_NOT_TRACK is set"


def test_trail_lsp_expanded_report_is_versioned_local_evidence():
    report = json.loads(LSP_REPORT_20261210.read_text(encoding="utf-8"))
    assert report["ok"] is True
    assert report["bench_version"] == 2
    assert len(report["tasks"]) == 20
    assert report["aggregate"]["macro_precision"] == 0.95
    assert report["aggregate"]["macro_recall"] == 0.829
    assert sum(len(row["trail_code"]["noise"]) for row in report["tasks"]) == 0
    assert sum(len(row["trail_code"]["missed"]) for row in report["tasks"]) == 9
    assert _recall_split(report) == (1.0, 0.689)


def test_trail_lsp_expanded_cost_is_explicit():
    cost = json.loads(LSP_COST_20261210.read_text(encoding="utf-8"))
    assert cost["pyright_install"]["version"] == "1.1.414"
    assert cost["pyright_install"]["node_modules_disk_mb"] == 93
    assert cost["graph_build"]["cold_elapsed_s"] == 61.74
    assert cost["graph_build"]["files_parsed"] == 786
    assert cost["graph_build"]["lsp_resolved_edges"] == 1263
    assert cost["comparison_to_structural_build"]["lsp_build_slowdown_x"] == 5.1
    observations = "\n".join(cost["integration_observations"])
    assert "pyright-langserver was not present" in observations
    assert "bare dispatch-table references" in observations


def test_rotated_latency_repeats_count_errors_and_startup_floor():
    data = json.loads(LATENCY_20261210.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert len(data["rows"]) == 40
    assert all(row["rc"] == 0 for row in data["rows"])
    for task_summary in data["summary"].values():
        assert all(item["runs"] == 5 for item in task_summary.values())
        assert all(item["errors"] == 0 for item in task_summary.values())
    refs = data["summary"]["refs-crossfile-02"]
    assert refs["baseline"]["output_bytes_max"] == 3
    assert refs["precise"]["median_ms"] < refs["trail_structural"]["median_ms"]
    floor = data["startup_floor_probe"]
    assert floor["trail_version_median_ms"] == 548.8
    assert floor["python_query_help_median_ms"] == 103.6
    assert "Node CLI startup" in floor["inference"]
