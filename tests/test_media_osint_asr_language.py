"""ASR, language-audit, and reASR regression tests for media-osint."""
import importlib
import json
import subprocess
import types
from pathlib import Path

from media_osint_helpers import (
    _inventory_batch, _json, _language_batch, _load, _ns, _run, _write_json,
)


def test_asr_batch_skips_existing_nonempty_transcript(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    target = out / "transcripts" / "Abc123.json"
    _write_json(target, {"ok": True, "text": "already"})
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0
    assert payload["result"]["skipped_count"] == 1
    assert called == []


def test_asr_all_existing_transcripts_noop_does_not_require_transcriber(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    _write_json(out / "transcripts" / "Abc123.json", {"ok": True, "text": "already"})
    missing = tmp_path / "missing-transcriber.py"
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=str(missing))
    payload, rc = mod.cmd_asr(args)
    assert rc == 0
    assert payload["result"]["skipped_count"] == 1


def test_asr_image_only_batch_is_explicit_no_audio_noop(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(
        tmp_path, media_suffix=".jpg", media_bytes=b"jpeg", duration=None)
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc == 0, payload
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    result = payload["result"]
    assert result["count"] == 0
    assert result["noop_reason"] == "no-audio-media"
    assert result["results"] == []
    report = _json(out / "asr-batch-report.json")
    assert report["noop_reason"] == "no-audio-media"


def test_asr_batch_captures_json_and_stderr(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        kw["stdout"].write(json.dumps({"ok": True, "text": "hello",
                                       "detected_lang": "en"}))
        kw["stderr"].write("noise")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0
    assert _json(out / "transcripts" / "Abc123.json")["detected_lang"] == "en"
    assert "noise" in (out / "transcripts" / "Abc123.stderr").read_text(
        encoding="utf-8")


def test_asr_zero_rc_with_invalid_json_is_failed_output(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        kw["stdout"].write("{bad")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc != 0
    row = payload["result"]["results"][0]
    assert row["status"] == "invalid-output"
    assert row["rc"] == 1


def test_asr_timeout_removes_partial_transcript_but_keeps_stderr(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        kw["stdout"].write("{partial")
        kw["stderr"].write("timeout diagnostic")
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 5))

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc != 0
    row = payload["result"]["results"][0]
    assert row["status"] == "timeout"
    assert not (out / "transcripts" / "Abc123.json").exists()
    assert "timeout diagnostic" in (out / "transcripts" / "Abc123.stderr").read_text(
        encoding="utf-8")


def test_asr_nonzero_removes_partial_transcript(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        kw["stdout"].write("{partial")
        return types.SimpleNamespace(returncode=2)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc != 0
    assert payload["result"]["results"][0]["status"] == "error"
    assert not (out / "transcripts" / "Abc123.json").exists()


def test_asr_missing_media_after_inventory_is_explicit_row_failure(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    (cache / "Abc123.mp4").unlink()
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc != 0
    assert called == []
    row = payload["result"]["results"][0]
    assert row["status"] == "missing-media"
    assert row["rc"] == 1


def test_asr_missing_transcriber_is_explicit_preflight_failure(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    missing = tmp_path / "missing-transcriber.py"
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=str(missing))
    payload, rc = mod.cmd_asr(args)
    assert rc != 0
    assert payload["status"] == "missing"
    assert "transcriber" in payload["error"]


def test_transcribe_output_directory_error_is_row_failure(tmp_path, monkeypatch):
    _load()
    pipeline = importlib.import_module("media_osint_pipeline")
    media = tmp_path / "media.mp4"
    media.write_bytes(b"video")
    target = tmp_path / "blocked" / "transcripts" / "Abc123.json"
    original_mkdir = Path.mkdir

    def deny_mkdir(self, *args, **kwargs):
        if self == target.parent:
            raise OSError("mkdir denied")
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", deny_mkdir)
    row = pipeline.transcribe_one(
        "Abc123", media, target, target.with_suffix(".stderr"),
        tmp_path / "transcriber.py", "small", "auto", 5)
    assert row["status"] == "os-error"
    assert row["rc"] == 1
    assert "mkdir denied" in row["error"]


def test_language_audit_flags_pt_metadata_en_auto_and_writes_plan(tmp_path):
    out, _ = _language_batch(tmp_path)
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    result = payload["result"]
    assert result["needs_review_count"] == 1
    assert result["rows"][0]["expected_lang"] == "pt"
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"][0]["lang"] == "pt"


def test_language_audit_malformed_transcript_is_distinct(tmp_path):
    out, _ = _language_batch(tmp_path)
    (out / "transcripts" / "Pt12345.json").write_text("{bad", encoding="utf-8")
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "invalid-transcript"
    assert "invalid json" in row["error"]
    assert payload["result"]["invalid_transcript_count"] == 1
    assert payload["result"]["no_transcript_count"] == 0


def test_language_audit_malformed_forced_transcript_is_explicit(tmp_path):
    out, _ = _language_batch(tmp_path)
    (out / "transcripts" / "Pt12345.pt.json").write_text("{bad", encoding="utf-8")
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "invalid-forced-transcript"
    assert "invalid json" in row["forced_error"]
    assert payload["result"]["invalid_forced_count"] == 1


def test_language_audit_corrected_forced_pt_is_green(tmp_path):
    out, _ = _language_batch(tmp_path)
    _write_json(out / "transcripts" / "Pt12345.pt.json", {
        "ok": True, "text": "Isto é português", "detected_lang": "pt"})
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "corrected"
    assert row["canonical_transcript"] == "transcripts/Pt12345.pt.json"


def test_language_audit_override_covers_empty_metadata(tmp_path):
    out, _ = _language_batch(tmp_path, sid="EmptyDesc", desc="")
    _write_json(tmp_path / "lang-map.json", {"EmptyDesc": "pt"})
    proc = _run(["language-audit", "--out", str(out),
                 "--lang-map", str(tmp_path / "lang-map.json"),
                 "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["result"]["rows"][0]["expected_lang"] == "pt"
    assert payload["result"]["rows"][0]["language_source"] == "override"


def test_language_override_rejects_pathlike_language_code(tmp_path):
    out, _ = _language_batch(tmp_path, sid="EmptyDesc", desc="")
    _write_json(tmp_path / "lang-map.json", {"EmptyDesc": "../../pt"})
    proc = _run(["language-audit", "--out", str(out),
                 "--lang-map", str(tmp_path / "lang-map.json"),
                 "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["status"] == "rejected"
    assert not (out / "transcripts" / "EmptyDesc..%2F..%2Fpt.json").exists()
    assert not list((out / "transcripts").glob("*./../../pt.json"))


def test_language_audit_music_is_low_signal_not_mismatch(tmp_path):
    out, _ = _language_batch(tmp_path, desc="Como usar uma máquina grátis")
    _write_json(out / "transcripts" / "Pt12345.json", {
        "ok": True, "text": "[Music]", "detected_lang": "en"})
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["status"] == "low-signal"
    assert row["canonical_transcript"] == "transcripts/Pt12345.json"


def test_metadata_language_does_not_treat_dot_com_as_portuguese():
    mod = _load()
    lang, scores = mod.metadata_language(
        "See github.com/example for the model and your harness")
    assert lang == "en"
    assert scores["pt"] == 0


def test_reasr_wrong_shape_plan_is_explicit_error(tmp_path):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    (out / "asr-language-plan.json").write_text("[]", encoding="utf-8")
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_reasr(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "internal error" not in payload.get("error", "")


def test_reasr_empty_plan_noop_does_not_require_transcriber(tmp_path):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    _write_json(out / "asr-language-plan.json", {"ok": True, "count": 0, "rows": []})
    missing = tmp_path / "missing-transcriber.py"
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=str(missing))
    payload, rc = mod.cmd_reasr(args)
    assert rc == 0
    assert payload["result"]["noop_reason"] == "no-reasr-needed"


def test_reasr_existing_forced_transcripts_noop_does_not_require_transcriber(tmp_path):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    _write_json(out / "transcripts" / "Pt12345.pt.json", {
        "ok": True, "text": "Isto é português", "detected_lang": "pt"})
    _write_json(out / "asr-language-plan.json", {
        "ok": True, "rows": [{"id": "Pt12345", "lang": "pt"}]})
    missing = tmp_path / "missing-transcriber.py"
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=str(missing))
    payload, rc = mod.cmd_reasr(args)
    assert rc == 0
    assert payload["result"]["skipped_count"] == 1


def test_reasr_rejects_pathlike_plan_identifiers(tmp_path):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    _write_json(out / "asr-language-plan.json", {
        "ok": True, "rows": [{"id": "../evil", "lang": "pt"}]})
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_reasr(args)
    assert rc != 0
    assert payload["status"] == "rejected"
    assert not (tmp_path / "evil.pt.json").exists()


def test_reasr_empty_plan_is_explicit_noop(tmp_path):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    _write_json(out / "asr-language-plan.json", {"ok": True, "count": 0, "rows": []})
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_reasr(args)
    assert rc == 0
    assert payload["ok"] is True
    assert payload["result"]["count"] == 0
    assert payload["result"]["noop_reason"] == "no-reasr-needed"


def test_reasr_missing_media_after_inventory_is_explicit(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    inventory = _json(out / "inventory.json")
    inventory["rows"][0]["media_path"] = str(cache / "deleted-after-inventory.mp4")
    _write_json(out / "inventory.json", inventory)
    _write_json(out / "asr-language-plan.json", {
        "ok": True, "rows": [{"id": "Pt12345", "lang": "pt"}]})
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        kw["stdout"].write(json.dumps({"ok": True, "detected_lang": "pt"}))
        kw["stderr"].write("")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_reasr(args)
    assert rc != 0
    assert payload["result"]["results"][0]["status"] == "missing-media"
    assert called == []


def test_reasr_uses_language_plan_and_writes_suffix(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _language_batch(tmp_path)
    audit_args = _ns(out=str(out), lang_map=None, write_plan=True)
    mod.cmd_language_audit(audit_args)

    def fake_run(cmd, **kw):
        assert "--lang" in cmd
        assert "pt" in cmd
        kw["stdout"].write(json.dumps({"ok": True, "text": "português",
                                       "detected_lang": "pt"}))
        kw["stderr"].write("")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_reasr(args)
    assert rc == 0
    assert (out / "transcripts" / "Pt12345.pt.json").exists()
    assert _json(out / "asr-reasr-report.json")["ok_count"] == 1


def test_language_audit_forced_corrects_unknown_expected(tmp_path):
    out, _ = _language_batch(tmp_path, desc="")
    _write_json(out / "transcripts" / "Pt12345.pt.json", {
        "ok": True, "text": "Isto é português", "detected_lang": "pt"})
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "corrected"
    assert row["canonical_transcript"] == "transcripts/Pt12345.pt.json"


def test_language_audit_same_language_forced_is_present_not_corrected(tmp_path):
    out, _ = _language_batch(tmp_path, desc="")
    _write_json(out / "transcripts" / "Pt12345.en.json", {
        "ok": True, "text": "English transcript", "detected_lang": "en"})
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "forced-present"
    assert row["canonical_transcript"] == "transcripts/Pt12345.en.json"


def test_language_audit_invalid_forced_unknown_expected_plans_forced_lang(tmp_path):
    out, _ = _language_batch(tmp_path, desc="")
    (out / "transcripts" / "Pt12345.pt.json").write_text("{bad", encoding="utf-8")
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "invalid-forced-transcript"
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"][0]["lang"] == "pt"


def test_language_audit_same_lang_forced_does_not_mask_metadata_mismatch(tmp_path):
    out, _ = _language_batch(tmp_path)
    _write_json(out / "transcripts" / "Pt12345.en.json", {
        "ok": True, "text": "Still English", "detected_lang": "en"})
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "needs-review"
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"][0]["lang"] == "pt"


def test_language_audit_echo_labelled_auto_en_without_confidence_is_untrusted(tmp_path):
    out, _ = _language_batch(
        tmp_path, desc="English video about the harness", auto_lang="en")
    transcript = _json(out / "transcripts" / "Pt12345.json")
    transcript.pop("lang_confidence", None)
    _write_json(out / "transcripts" / "Pt12345.json", transcript)
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["status"] == "untrusted-auto-language"
    assert row["auto_language_trusted"] is False
    assert payload["result"]["untrusted_auto_language_count"] == 1
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"] == []


def test_language_audit_numeric_confidence_is_trusted_detection_evidence(tmp_path):
    out, _ = _language_batch(
        tmp_path, desc="English video about the harness", auto_lang="en")
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["status"] == "auto-ok"
    assert row["auto_language_trusted"] is True


def test_language_audit_explicit_detection_provenance_is_trusted(tmp_path):
    out, _ = _language_batch(
        tmp_path, desc="English video about the harness", auto_lang="en")
    transcript = _json(out / "transcripts" / "Pt12345.json")
    transcript.pop("lang_confidence", None)
    transcript["language_provenance"] = "whisper-auto-detection"
    _write_json(out / "transcripts" / "Pt12345.json", transcript)
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["status"] == "auto-ok"
    assert row["auto_language_trusted"] is True


def test_language_audit_forced_correction_overrides_untrusted_echo_auto(tmp_path):
    out, _ = _language_batch(tmp_path)
    transcript = _json(out / "transcripts" / "Pt12345.json")
    transcript.pop("lang_confidence", None)
    _write_json(out / "transcripts" / "Pt12345.json", transcript)
    _write_json(out / "transcripts" / "Pt12345.pt.json", {
        "ok": True, "text": "Isto é português", "detected_lang": "pt"})
    proc = _run(["language-audit", "--out", str(out)])
    assert proc.returncode == 0, proc.stdout
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["status"] == "corrected"
    assert row["canonical_transcript"] == "transcripts/Pt12345.pt.json"


def test_language_audit_pt_metadata_does_not_plan_from_untrusted_echo_en(tmp_path):
    out, _ = _language_batch(tmp_path)
    transcript = _json(out / "transcripts" / "Pt12345.json")
    transcript.pop("lang_confidence", None)
    _write_json(out / "transcripts" / "Pt12345.json", transcript)
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    row = payload["result"]["rows"][0]
    assert row["expected_lang"] == "pt"
    assert row["detected_lang"] == "en"
    assert row["status"] == "untrusted-auto-language"
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"] == []


def test_language_audit_dub_signature_yields_dub_suspect_without_plan(tmp_path):
    out, _ = _language_batch(tmp_path)
    _write_json(out / "meta" / "Pt12345.info.json", {
        "id": "Pt12345", "language": "en-US",
        "webpage_url": "https://example.test"})
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    result = payload["result"]
    row = result["rows"][0]
    assert row["status"] == "dub-suspect"
    assert row["info_language"] == "en-US"
    assert row["canonical_transcript"] == "transcripts/Pt12345.json"
    assert result["dub_suspect_count"] == 1
    assert result["needs_review_count"] == 0
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"] == []


def test_language_audit_info_language_disagreeing_keeps_needs_review(tmp_path):
    out, _ = _language_batch(
        tmp_path, desc="English video about the harness", auto_lang="fr")
    _write_json(out / "meta" / "Pt12345.info.json", {
        "id": "Pt12345", "language": "en"})
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["status"] == "needs-review"
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"][0]["lang"] == "en"


def test_language_audit_without_info_language_keeps_legacy_mismatch(tmp_path):
    out, _ = _language_batch(tmp_path)
    _write_json(out / "meta" / "Pt12345.info.json", {"id": "Pt12345"})
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode != 0
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["status"] == "needs-review"
    assert row["info_language"] == ""


def test_language_audit_title_strengthens_metadata_heuristic(tmp_path):
    desc = ("MIGUEL NICOLELIS - Flow #684 https://youtu.be/PJL9FWYUaD4 "
            "SEJA MEMBRO: https://www.youtube.com/channel/UC4ncvgh5hFr5O83MH7/join")
    out, _ = _language_batch(tmp_path, desc=desc)
    inv = _json(out / "inventory.json")
    inv["rows"][0]["title"] = "O MAIOR ESCÂNDALO DA HISTÓRIA PRESTER A EXPLODIR"
    _write_json(out / "inventory.json", inv)
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    row = json.loads(proc.stdout)["result"]["rows"][0]
    assert row["expected_lang"] == "pt"


def test_language_audit_dub_real_batch_signature_end_to_end(tmp_path):
    desc = ("MIGUEL NICOLELIS - Flow #684 https://youtu.be/PJL9FWYUaD4 "
            "SEJA MEMBRO: https://www.youtube.com/channel/UC4ncvgh5hFr5O83MH7/join")
    out, _ = _language_batch(tmp_path, desc=desc, auto_lang="en")
    inv = _json(out / "inventory.json")
    inv["rows"][0]["title"] = "O MAIOR ESCÂNDALO DA HISTÓRIA PRESTER A EXPLODIR"
    _write_json(out / "inventory.json", inv)
    _write_json(out / "meta" / "Pt12345.info.json", {
        "id": "Pt12345", "language": "en-US"})
    proc = _run(["language-audit", "--out", str(out), "--write-plan"])
    assert proc.returncode == 0
    result = json.loads(proc.stdout)["result"]
    row = result["rows"][0]
    assert row["status"] == "dub-suspect"
    assert row["expected_lang"] == "pt"
    assert row["detected_lang"] == "en"
    assert result["dub_suspect_count"] == 1
    plan = _json(out / "asr-language-plan.json")
    assert plan["rows"] == []
