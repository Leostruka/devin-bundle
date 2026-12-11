import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_mirage_probe_evidence_is_repo_only_and_conservative():
    path = ROOT / ".devin/evals/vision-perception/mirage-probe-20261209.json"
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["tool"]["package_version"] == "4.3.1"
    assert data["tool"]["package_license"] == "Apache-2.0"
    assert data["tool"]["model_sha256"].startswith("4249a0f7515272ff")
    assert data["latency"]["warm_complex_screen_median_ms"] == 2574.92
    assert min(data["latency"]["warm_complex_screen_ms"]) > 2500
    socks = next(row for row in data["task_results"] if row["id"] == "socks-caption")
    assert any("misclassified as trophies" in item for item in socks["negative_findings"])
    blank = next(row for row in data["task_results"] if row["id"] == "blank-mutant")
    assert any("hallucinated" in item for item in blank["negative_findings"])
    assert data["human_judgment"]["required"] is True
    assert data["human_judgment"]["user_decision"] is None
    assert "Do not integrate Mirage" in data["human_judgment"]["notes"]
    assert "D:/" not in text
    assert "ai_workspace" not in text


def test_vision_perception_registry_records_mirage_as_non_adopted_probe():
    data = json.loads((ROOT / "data/tool-categories.json").read_text(encoding="utf-8"))
    category = data["categories"]["vision-perception"]
    assert category["status"] == "provisional"
    assert category["extensions"] == []
    mirage = next(item for item in category["alternatives"] if item["id"] == "mirage")
    assert mirage["license"] == "Apache-2.0"
    assert "Not adopted or integrated" in mirage["notes"]
    assert "1.217s" in mirage["notes"]
    assert ".devin/evals/vision-perception/mirage-acceleration-context-20261210.json" in mirage["evidence"]
    decisions = category["human_arbitration"]["decisions"]
    mirage_decision = next(
        item for item in decisions if item["id"] == "mirage-reference-or-gold-benchmark")
    assert mirage_decision["decision"] == "approve_user_gold_benchmark"
    assert mirage_decision["decided_by"] == "user"
    assert "computer-use integration" in mirage_decision["pending_text"]
    pending = next(
        item for item in category["human_arbitration"]["pending_details"]
        if item["id"] == "mirage-gold-corpus-and-acceleration-requirements")
    assert "gold_benchmark_execution" in pending["blocks"]
    assert "computer_use_integration" in pending["blocks"]


def test_mirage_acceleration_context_investigation_blocks_gold_benchmark():
    path = ROOT / ".devin" / "evals" / "vision-perception" / "mirage-acceleration-context-20261210.json"
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["schema_version"] == 1
    assert data["status"] == "gold_benchmark_blocked"
    assert data["tool"]["package_version"] == "4.3.1"
    assert data["tool"]["engine_version"] == "4.2.2"
    assert data["tool"]["model_sha256"].startswith("4249a0f7515272ff")
    assert data["host"]["cpu"] == "12th Gen Intel(R) Core(TM) i5-12500H"
    assert data["host"]["logical_cpus"] == 16
    assert "NVIDIA" in data["host"]["gpu"]

    api = data["acceleration"]["api_surface"]
    assert api["cpu_thread_control"] is True
    assert api["gpu_device_option"] is False
    assert api["gpu_extra_is_training"] is True
    binary = data["acceleration"]["windows_binary_static_triage"]
    assert binary["sha256"].startswith("b0e7cdb1258a")
    assert "KERNEL32.dll" in binary["imported_dlls"]
    assert binary["gpu_runtime_imports"] == []
    for term in ("CUDA", "Vulkan", "DirectML", "DirectX", "OpenCL", "GPU"):
        assert binary["exact_token_counts"][term] == 0

    scaling = data["acceleration"]["thread_scaling"]
    assert scaling["image"] == "code-screen"
    by_threads = {row["threads"]: row for row in scaling["rows"]}
    assert by_threads[1]["median_measured_ms"] == 3584.45
    assert by_threads[12]["median_measured_ms"] == 1217.73
    assert scaling["best_threads"] == 12
    assert scaling["best_median_measured_ms"] == 1217.73
    assert scaling["realtime_suitable"] is False

    resolution = data["context"]["resolution_scaling"]
    assert [row["width"] for row in resolution["rows"]] == [180, 360, 720, 1440]
    assert resolution["fixed_canvas_evidence"] == "suggestive_not_proof"
    assert data["context"]["model_config"]["canvas"] == 512
    assert data["context"]["model_config"]["max_tokens"] == 1536
    assert data["context"]["input_token_accounting"] == "not established"
    budgets = {row["max_tokens"]: row for row in data["context"]["max_token_probe"]["rows"]}
    assert budgets[8]["object_count"] == 0
    assert budgets[128]["object_count"] == 7
    assert budgets[512]["payload_equal_default"] is True

    gold = data["gold_benchmark"]
    assert gold["blocked"] is True
    assert any("user-approved gold corpus" in item for item in gold["blocking_inputs"])
    assert any("acceleration/context requirements" in item for item in gold["blocking_inputs"])
    assert data["integration"]["adopted"] is False
    assert data["integration"]["computer_use_integrated"] is False
    assert "D:/" not in text
    assert "ai_workspace" not in text
