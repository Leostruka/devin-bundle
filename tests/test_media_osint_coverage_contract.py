"""Coverage and CLI failure-contract regression tests for media-osint."""
import json

from media_osint_helpers import (
    _coverage_batch, _image_coverage_batch, _json, _language_batch, _load,
    _ns, _run, _write_json,
)


def test_coverage_default_brief_omits_rows(tmp_path):
    out, _ = _coverage_batch(tmp_path)
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    result = json.loads(proc.stdout)["result"]
    assert result["detail"] == "brief"
    assert result["row_count"] == 1
    assert result["acquired_media_count"] == 1
    assert result["acquired_video_count"] == 1
    assert result["acquired_image_count"] == 0
    assert "rows" not in result
    assert result["full_report"].endswith("coverage-report.json")


def test_coverage_compact_replaces_sheet_paths_with_counts(tmp_path):
    out, _ = _coverage_batch(tmp_path)
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    result = json.loads(proc.stdout)["result"]
    assert result["detail"] == "compact"
    row = result["rows"][0]
    assert row["sheet_count"] == 1
    assert "sheets" not in row
    assert row["transcript"] == "transcripts/DgweM0sib8_.json"


def test_coverage_image_only_media_needs_sheet_but_not_transcript(tmp_path):
    out, _ = _image_coverage_batch(tmp_path)
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    result = json.loads(proc.stdout)["result"]
    row = result["rows"][0]
    assert row["acquisition"] == "acquired"
    assert row["sheet_count"] == 1
    assert row["transcript"] == "not-applicable"
    assert result["transcript_count"] == 0
    assert result["transcript_not_applicable_count"] == 1
    assert result["acquired_media_count"] == 1
    assert result["acquired_video_count"] == 0
    assert result["acquired_image_count"] == 1
    assert result["problem_count"] == 0


def test_coverage_full_preserves_exact_row_schema(tmp_path):
    out, _ = _coverage_batch(tmp_path)
    proc = _run(["coverage", "--out", str(out), "--detail", "full"])
    assert proc.returncode == 0, proc.stdout
    result = json.loads(proc.stdout)["result"]
    assert result["detail"] == "full"
    assert result["rows"][0]["sheets"] == ["frames/DgweM0sib8__01.jpg"]


def test_coverage_accepts_exact_trailing_underscore_sheet(tmp_path):
    out, _ = _coverage_batch(tmp_path)
    proc = _run(["coverage", "--out", str(out), "--detail", "full"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["result"]["sheet_count"] == 1
    assert payload["result"]["rows"][0]["sheets"] == [
        "frames/DgweM0sib8__01.jpg"]


def test_coverage_reports_missing_sheet_or_transcript(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    (out / "frames" / "Normal123_01.jpg").unlink()
    (out / "transcripts" / "Normal123.json").unlink()
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    problems = payload["result"]["problems"]
    assert any("sheet" in p for p in problems)
    assert any("transcript" in p for p in problems)


def test_coverage_surfaces_frame_extraction_errors(tmp_path):
    out, _ = _coverage_batch(tmp_path)
    report = _json(out / "frames-report.json")
    report["results"][0]["errors"] = [{"page": 2, "rc": 1, "stderr": "boom"}]
    _write_json(out / "frames-report.json", report)
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("frame extraction error" in p for p in payload["result"]["problems"])


def test_coverage_malformed_auxiliary_report_is_explicit(tmp_path):
    out, _ = _coverage_batch(tmp_path)
    (out / "frames-report.json").write_text("{bad", encoding="utf-8")
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("invalid json in" in p and "frames-report.json" in p
               for p in payload["result"]["problems"])
    assert payload["result"]["artifact_error_count"] >= 1


def test_coverage_rejects_sheet_paths_outside_batch(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"jpg")
    report = _json(out / "frames-report.json")
    report["results"][0]["sheets"] = [str(outside)]
    _write_json(out / "frames-report.json", report)
    proc = _run(["coverage", "--out", str(out), "--detail", "full"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("sheet path escapes batch" in p
               for p in payload["result"]["problems"])
    assert payload["result"]["rows"][0]["sheets"] == []


def test_coverage_validates_language_audit_canonical_transcript(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "asr-language-audit.json", {
        "ok": True, "rows": [{
            "id": "Normal123", "status": "auto-ok",
            "canonical_transcript": "transcripts/does-not-exist.json"}],
    })
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("canonical transcript missing or invalid" in p
               for p in payload["result"]["problems"])


def test_coverage_surfaces_invalid_forced_language_audit_state(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "asr-language-audit.json", {
        "ok": False, "rows": [{
            "id": "Normal123", "status": "invalid-forced-transcript",
            "canonical_transcript": "transcripts/Normal123.json"}],
    })
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("invalid-forced-transcript" in p
               for p in payload["result"]["problems"])


def test_coverage_explicit_asr_failure_is_accounted(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    (out / "transcripts" / "Normal123.json").unlink()
    _write_json(out / "asr-batch-report.json", {
        "ok": False,
        "results": [{"id": "Normal123", "status": "timeout", "rc": 124}],
    })
    _write_json(out / "asr-language-audit.json", {
        "ok": False, "rows": [{
            "id": "Normal123", "status": "no-transcript"}],
    })
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["transcript"] == "failed-explicit"
    assert payload["result"]["transcript_failure_count"] == 1


def test_coverage_explicit_acquisition_failure_is_accounted(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Good123")
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 2, "rows": [
            {"url": "u1", "id": "Good123", "platform": "instagram",
             "download": True, "duplicate_input": False, "prior_cards": []},
            {"url": "u2", "id": "Fail123", "platform": "instagram",
             "download": True, "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    _write_json(out / "acquisition-report.json", {
        "ok": False, "records": [
            {"id": "Good123", "status": "downloaded"},
            {"id": "Fail123", "status": "failed"}]})
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["result"]["acquisition_failure_count"] == 1
    row = [r for r in payload["result"]["rows"] if r["id"] == "Fail123"][0]
    assert row["acquisition"] == "failed-explicit"


def test_coverage_prior_card_reuse_is_accounted(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Good123")
    data = _json(out / "source_map.json")
    data["rows"].append({"url": "u2", "id": "Prior123", "platform": "instagram",
                         "download": False, "duplicate_input": False,
                         "prior_cards": ["old/cards/Prior123.md"]})
    data["input_count"] = 2
    _write_json(out / "source_map.json", data)
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    row = [r for r in payload["result"]["rows"] if r["id"] == "Prior123"][0]
    assert row["acquisition"] == "prior-card-reuse"


def test_coverage_dl_error_matching_uses_exact_media_ids(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 2, "rows": [
            {"url": "u-good", "id": "Fail", "platform": "instagram",
             "download": True, "duplicate_input": False, "prior_cards": []},
            {"url": "u-bad", "id": "Fail123X", "platform": "instagram",
             "download": True, "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    _write_json(out / "acquisition-report.json", {
        "ok": False,
        "records": [{"id": "Fail123X", "status": "failed", "returncode": 1}]})
    (out / "dl_errors.log").write_text(
        "Fail123X | download | yt-dlp rc=1 | u-bad\n", encoding="utf-8")
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = [r for r in payload["result"]["rows"] if r["id"] == "Fail"][0]
    assert row["acquisition"] == "missing-acquisition"
    assert any("Fail: download selected" in p
               for p in payload["result"]["problems"])


def test_coverage_wrong_shape_source_map_is_explicit_error(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "source_map.json").write_text("[]", encoding="utf-8")
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "internal error" not in payload.get("error", "")


def test_coverage_rejects_invalid_source_map_media_id(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 1, "rows": [{
            "url": "u", "id": "../evil", "platform": "instagram",
            "download": True, "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    _write_json(out / "inventory.json", {
        "ok": True, "rows": [{"id": "../evil", "video_exists": True}]})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("invalid media id" in p for p in payload["result"]["problems"])


def test_coverage_rejects_empty_source_map(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 0, "rows": [], "errors": []})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["result"]["input_count"] == 0
    assert any("empty source map" in p for p in payload["result"]["problems"])


def test_malformed_inventory_json_returns_error_not_traceback(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "inventory.json").write_text("{bad", encoding="utf-8")
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode != 0
    assert "Traceback" not in proc.stderr
    assert json.loads(proc.stdout)["ok"] is False


def test_utf8_description_survives_roundtrip(tmp_path):
    out, _ = _language_batch(tmp_path, desc="Certificação e memória são úteis")
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode in (0, 1)
    report = _json(out / "asr-language-audit.json")
    assert "Certificação" in report["rows"][0]["description_excerpt"]


def test_all_ok_false_payloads_exit_nonzero(tmp_path):
    out = tmp_path / "missing"
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_coverage_missing_required_stage_artifact_is_explicit(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    (out / "inventory.json").unlink()
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("inventory.json" in p and "missing file" in p
               for p in payload["result"]["problems"])
    assert payload["result"]["artifact_error_count"] >= 1


def test_coverage_nonempty_reasr_plan_requires_reasr_report(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "asr-language-plan.json", {
        "ok": True, "count": 1,
        "rows": [{"id": "Normal123", "lang": "pt", "reason": "mismatch"}]})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("asr-reasr-report.json" in p and "missing file" in p
               for p in payload["result"]["problems"])


def test_coverage_empty_reasr_plan_makes_report_optional(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "asr-language-plan.json", {"ok": True, "count": 0, "rows": []})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout


def test_coverage_require_cards_applies_to_reuse_and_failed_rows(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Good123")
    card = out / "cards" / "Good123.md"
    card.parent.mkdir(exist_ok=True)
    card.write_text("card", encoding="utf-8")
    data = _json(out / "source_map.json")
    data["rows"].extend([
        {"url": "u2", "id": "Prior123", "platform": "instagram",
         "download": False, "duplicate_input": False,
         "prior_cards": ["old/cards/Prior123.md"]},
        {"url": "u3", "id": "Fail123", "platform": "instagram",
         "download": True, "duplicate_input": False, "prior_cards": []}])
    data["input_count"] = 3
    _write_json(out / "source_map.json", data)
    acq = (_json(out / "acquisition-report.json")
           if (out / "acquisition-report.json").exists() else {"records": []})
    acq["records"] = [{"id": "Fail123", "status": "failed"}]
    _write_json(out / "acquisition-report.json", acq)
    proc = _run(["coverage", "--out", str(out), "--require-cards"])
    assert proc.returncode != 0
    problems = json.loads(proc.stdout)["result"]["problems"]
    assert any("Prior123: card missing" in p for p in problems)
    assert any("Fail123: card missing" in p for p in problems)


def test_coverage_require_notes_marks_no_media_rows_not_possible(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Good123")
    note = out / "frames" / "Good123.notes.md"
    note.write_text("notes", encoding="utf-8")
    data = _json(out / "source_map.json")
    data["rows"].append({"url": "u2", "id": "Fail123", "platform": "instagram",
                         "download": True, "duplicate_input": False, "prior_cards": []})
    data["input_count"] = 2
    _write_json(out / "source_map.json", data)
    acq = (_json(out / "acquisition-report.json")
           if (out / "acquisition-report.json").exists() else {"records": []})
    acq["records"] = [{"id": "Fail123", "status": "failed"}]
    _write_json(out / "acquisition-report.json", acq)
    proc = _run(["coverage", "--out", str(out), "--require-notes", "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    row = [r for r in json.loads(proc.stdout)["result"]["rows"]
           if r["id"] == "Fail123"][0]
    assert row["notes"] == "not-possible"


def test_coverage_malformed_reasr_report_is_explicit(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    (out / "asr-reasr-report.json").write_text("{bad", encoding="utf-8")
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("asr-reasr-report.json" in p and "invalid json" in p
               for p in payload["result"]["problems"])


def test_coverage_nonempty_reasr_plan_accepts_completed_report(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "asr-language-plan.json", {
        "ok": True, "count": 1,
        "rows": [{"id": "Normal123", "lang": "pt", "reason": "mismatch"}]})
    _write_json(out / "asr-reasr-report.json", {
        "ok": True, "results": [{"id": "Normal123", "lang": "pt", "rc": 0}]})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout


def test_coverage_missing_dl_errors_log_is_explicit(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    (out / "dl_errors.log").unlink()
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("dl_errors.log" in p and "missing file" in p
               for p in payload["result"]["problems"])
    assert payload["result"]["artifact_error_count"] >= 1


def test_coverage_accepts_documented_no_download_noop_artifacts(tmp_path):
    mod = _load()
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    out.mkdir()
    _write_json(out / "source_map.json", {
        "ok": True, "rows": [{
            "id": "Prior123", "download": False, "duplicate_input": False,
            "prior_cards": ["old/cards/Prior123.md"]}],
        "errors": []})
    (out / "download-links.txt").write_text("", encoding="utf-8")
    dl_args = _ns(out=str(out), media_cache=str(cache), timeout=5,
                  socket_timeout=5, format="worst", dry_run=False)
    payload, rc = mod.cmd_download(dl_args)
    assert rc == 0
    inv_args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(inv_args)
    assert rc == 0
    frame_args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(frame_args)
    assert rc == 0
    asr_args = _ns(out=str(out), media_cache=str(cache), model="small",
                   workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(asr_args)
    assert rc == 0
    audit_args = _ns(out=str(out), lang_map=None, write_plan=True)
    payload, rc = mod.cmd_language_audit(audit_args)
    assert rc == 0
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["result"]["problem_count"] == 0
    assert payload["result"]["rows"][0]["acquisition"] == "prior-card-reuse"


def test_coverage_valid_transcript_without_language_audit_row_is_not_canonical(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "asr-language-audit.json", {"ok": True, "rows": []})
    proc = _run(["coverage", "--out", str(out), "--detail", "compact"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("language audit row missing" in p
               for p in payload["result"]["problems"])
    assert payload["result"]["rows"][0]["transcript"] == "none"


def test_coverage_corrected_rows_require_reasr_report_even_when_plan_empty(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "transcripts" / "Normal123.pt.json", {
        "ok": True, "text": "Isto é português", "detected_lang": "pt"})
    _write_json(out / "asr-language-audit.json", {
        "ok": True, "rows": [{
            "id": "Normal123", "status": "corrected",
            "canonical_transcript": "transcripts/Normal123.pt.json"}]})
    _write_json(out / "asr-language-plan.json", {"ok": True, "count": 0, "rows": []})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("asr-reasr-report.json" in p and "missing file" in p
               for p in payload["result"]["problems"])


def test_coverage_corrected_rows_accept_reasr_report(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "transcripts" / "Normal123.pt.json", {
        "ok": True, "text": "Isto é português", "detected_lang": "pt"})
    _write_json(out / "asr-language-audit.json", {
        "ok": True, "rows": [{
            "id": "Normal123", "status": "corrected",
            "canonical_transcript": "transcripts/Normal123.pt.json"}]})
    _write_json(out / "asr-reasr-report.json", {
        "ok": True, "results": [{
            "id": "Normal123", "lang": "pt", "status": "ok", "rc": 0}]})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout


def test_coverage_stage_artifact_non_object_rows_are_explicit(tmp_path):
    out, _ = _coverage_batch(tmp_path, sid="Normal123")
    _write_json(out / "inventory.json", {"ok": True, "rows": ["bad"]})
    proc = _run(["coverage", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "internal error" not in payload.get("error", "")
    assert any("inventory.json" in p and "entries must be objects" in p
               for p in payload["result"]["problems"])
