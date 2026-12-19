"""Human curation CLI for ISSUE-07 gold artifacts."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "tool-category-curation.py"
SOURCE = ROOT / "data" / "tool-categories.json"


def _registry(tmp_path):
    """Curatable fixture: the live registry was fully arbitrated by the user
    on 2026-12-09, so a raw copy has nothing left to curate. These tests
    exercise the CLI machinery, not the live state, so the fixture reverses
    gold approvals back to pending_user, clears the live arbitration queue,
    and rebuilds arbitration pendings only from the write-once decision
    records (which preserve pending_text, options, blocks, and evidence
    exactly). Clearing first keeps newly registered live pendings from
    leaking into this controlled fixture as the registry evolves."""
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    for category in data["categories"].values():
        for entry in category.get("gold_corpus", []):
            approval = entry.get("approval")
            if isinstance(approval, dict) and approval.get("status") in ("approved", "rejected"):
                entry["approved"] = False
                entry.pop("user_rank", None)
                entry["user_notes"] = ""
                approval.update({
                    "status": "pending_user",
                    "approved_by": None,
                    "approved_at": None,
                    "evidence": "",
                })
        arbitration = category.get("human_arbitration")
        if not isinstance(arbitration, dict):
            continue
        arbitration["pending"] = []
        arbitration["pending_details"] = []
        decisions = arbitration.get("decisions") or []
        if not decisions:
            continue
        for decision in decisions:
            arbitration["pending"].append(decision["pending_text"])
            arbitration["pending_details"].append({
                "id": decision["id"],
                "pending_index": len(arbitration["pending"]) - 1,
                "decision_options": decision["decision_options"],
                "blocks": decision["blocks"],
                "evidence": decision["supporting_evidence"],
            })
        arbitration["decisions"] = []
    target = tmp_path / "tool-categories.json"
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + chr(10), encoding="utf-8")
    return target


def _run(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)


def _payload(proc):
    return json.loads(proc.stdout)


def test_pending_lists_gold_artifact_waiting_for_user(tmp_path):
    reg = _registry(tmp_path)
    proc = _run("pending", "--registry", str(reg))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "tool-category-curation"
    rows = payload["result"]["pending"]
    assert any(
        row["category"] == "code-graph" and row["index"] == 0
        and row["approval"]["status"] == "pending_user"
        for row in rows)


def test_pending_includes_informed_curation_fields(tmp_path):
    reg = _registry(tmp_path)
    proc = _run("pending", "--registry", str(reg))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    rows = _payload(proc)["result"]["pending"]
    row = next(row for row in rows if row["category"] == "video-render")
    for field in ("techniques", "subgoals", "agent_notes", "negative_constraints"):
        assert field in row
        assert row[field], field
    assert any("structural" in item for item in row["negative_constraints"])


def test_approve_requires_evidence(tmp_path):
    reg = _registry(tmp_path)
    proc = _run("approve", "code-graph", "--index", "0", "--registry", str(reg))
    assert proc.returncode != 0
    payload = _payload(proc)
    assert payload["ok"] is False
    assert "evidence" in payload["error"]["message"]


def test_decision_requires_user_notes(tmp_path):
    reg = _registry(tmp_path)
    proc = _run(
        "approve", "code-graph", "--index", "0", "--registry", str(reg),
        "--evidence", "user approval in conversation")
    assert proc.returncode != 0
    payload = _payload(proc)
    assert payload["ok"] is False
    assert "user-notes" in payload["error"]["message"]


def test_approve_records_user_provenance_and_notes(tmp_path):
    reg = _registry(tmp_path)
    proc = _run(
        "approve", "code-graph", "--index", "0", "--registry", str(reg),
        "--evidence", "user approval in conversation 2026-12-09",
        "--user-rank", "1", "--user-notes", "matches the quality bar")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(reg.read_text(encoding="utf-8"))
    entry = data["categories"]["code-graph"]["gold_corpus"][0]
    assert entry["approved"] is True
    assert entry["approval"]["status"] == "approved"
    assert entry["approval"]["approved_by"] == "user"
    assert entry["approval"]["approved_at"]
    assert entry["approval"]["evidence"] == "user approval in conversation 2026-12-09"
    assert entry["user_rank"] == 1
    assert entry["user_notes"] == "matches the quality bar"


def test_decision_is_not_overwritten_without_explicit_reset(tmp_path):
    reg = _registry(tmp_path)
    first = _run(
        "approve", "code-graph", "--index", "0", "--registry", str(reg),
        "--evidence", "user approval in conversation",
        "--user-notes", "initial human review")
    assert first.returncode == 0
    second = _run(
        "reject", "code-graph", "--index", "0", "--registry", str(reg),
        "--evidence", "attempted overwrite")
    assert second.returncode != 0
    data = json.loads(reg.read_text(encoding="utf-8"))
    entry = data["categories"]["code-graph"]["gold_corpus"][0]
    assert entry["approved"] is True
    assert entry["approval"]["evidence"] == "user approval in conversation"


def test_reject_records_negative_user_decision(tmp_path):
    reg = _registry(tmp_path)
    proc = _run(
        "reject", "code-graph", "--index", "0", "--registry", str(reg),
        "--evidence", "user rejection in conversation",
        "--user-notes", "benchmark is not the desired gold artifact")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(reg.read_text(encoding="utf-8"))
    entry = data["categories"]["code-graph"]["gold_corpus"][0]
    assert entry["approved"] is False
    assert entry["approval"]["status"] == "rejected"
    assert entry["approval"]["approved_by"] == "user"
    assert entry["user_notes"] == "benchmark is not the desired gold artifact"


def test_invalid_index_fails_without_mutation(tmp_path):
    reg = _registry(tmp_path)
    before = reg.read_text(encoding="utf-8")
    proc = _run(
        "approve", "code-graph", "--index", "99", "--registry", str(reg),
        "--evidence", "user approval in conversation")
    assert proc.returncode != 0
    assert reg.read_text(encoding="utf-8") == before


def test_pending_lists_machine_readable_arbitration_details(tmp_path):
    reg = _registry(tmp_path)
    proc = _run("pending", "--registry", str(reg))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = _payload(proc)["result"]
    rows = result["arbitration"]
    assert result["arbitration_count"] == len(rows)
    row = next(
        row for row in rows
        if row["category"] == "code-graph" and row["pending_index"] == 0)
    assert row["id"] == "trail-code-reference-or-reject"
    assert "keep_non_adopted_reference" in row["decision_options"]
    assert "integration" in row["blocks"]
    assert any("trail-lsp-report" in item for item in row["evidence"])
    assert "Trail-Code" in row["text"]


def test_arbitrate_rejects_option_not_declared_for_pending_item(tmp_path):
    reg = _registry(tmp_path)
    before = reg.read_text(encoding="utf-8")
    proc = _run(
        "arbitrate", "code-graph", "--id", "trail-code-reference-or-reject",
        "--decision", "adopt_now", "--evidence", "user decision in conversation",
        "--user-notes", "do not bypass the declared options",
        "--registry", str(reg))
    assert proc.returncode != 0
    payload = _payload(proc)
    assert payload["ok"] is False
    assert "decision_options" in payload["error"]["message"]
    assert reg.read_text(encoding="utf-8") == before


def test_arbitrate_records_self_contained_decision_and_reindexes_queue(tmp_path):
    reg = _registry(tmp_path)
    proc = _run(
        "arbitrate", "code-graph", "--id", "trail-code-reference-or-reject",
        "--decision", "keep_non_adopted_reference",
        "--evidence", "user decision in conversation 2026-12-09",
        "--user-notes", "precision is useful but recall and integration cost are insufficient",
        "--registry", str(reg))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = _payload(proc)
    assert payload["ok"] is True
    result = payload["result"]
    assert result["decision"]["id"] == "trail-code-reference-or-reject"
    assert result["decision"]["decision"] == "keep_non_adopted_reference"
    assert result["decision"]["decided_by"] == "user"
    assert result["decision"]["decision_evidence"] == "user decision in conversation 2026-12-09"

    data = json.loads(reg.read_text(encoding="utf-8"))
    arbitration = data["categories"]["code-graph"]["human_arbitration"]
    assert len(arbitration["pending"]) == 1
    assert not any("Trail-Code" in item for item in arbitration["pending"])
    details = arbitration["pending_details"]
    assert [item["id"] for item in details] == ["codegraph-gold-corpus-approval"]
    assert details[0]["pending_index"] == 0
    assert len(arbitration["decisions"]) == 1
    decision = arbitration["decisions"][0]
    assert decision["pending_index_at_decision"] == 0
    assert "Trail-Code" in decision["pending_text"]
    assert decision["decision"] in decision["decision_options"]
    assert "integration" in decision["blocks"]
    assert any("trail-lsp-report" in item for item in decision["supporting_evidence"])
    assert decision["user_notes"].startswith("precision is useful")

    pending = _run("pending", "--registry", str(reg))
    assert pending.returncode == 0
    assert _payload(pending)["result"]["arbitration_count"] == 6  # +1: raea rejection decision record 2026-12-19


def test_arbitrate_is_write_once_by_stable_id(tmp_path):
    reg = _registry(tmp_path)
    args = (
        "arbitrate", "code-graph", "--id", "trail-code-reference-or-reject",
        "--decision", "keep_non_adopted_reference",
        "--evidence", "user decision in conversation",
        "--user-notes", "initial human arbitration",
        "--registry", str(reg))
    first = _run(*args)
    assert first.returncode == 0
    after_first = reg.read_text(encoding="utf-8")
    second = _run(*args)
    assert second.returncode != 0
    payload = _payload(second)
    assert payload["ok"] is False
    assert "already" in payload["error"]["message"]
    assert reg.read_text(encoding="utf-8") == after_first


def test_arbitrate_requires_user_notes(tmp_path):
    reg = _registry(tmp_path)
    before = reg.read_text(encoding="utf-8")
    proc = _run(
        "arbitrate", "code-graph", "--id", "trail-code-reference-or-reject",
        "--decision", "reject", "--evidence", "user decision in conversation",
        "--registry", str(reg))
    assert proc.returncode != 0
    assert "user-notes" in _payload(proc)["error"]["message"]
    assert reg.read_text(encoding="utf-8") == before
