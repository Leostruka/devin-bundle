"""Captions-first evidence lane regression tests (dossier F1).

Contract: for YouTube-family sources with original-language caption tracks,
cmd_asr must materialize the transcript from captions with zero GPU work
instead of invoking the transcriber. Fallback to GPU ASR whenever the
original-track evidence is absent, unparseable, or disabled.
"""
import json
import subprocess
import types
from pathlib import Path

from media_osint_helpers import (
    _inventory_batch, _json, _load, _ns, _write_json,
)

VTT = """WEBVTT

00:00:00.620 --> 00:00:06.620
Galera, a primeira versao do Skydive para o meu aplicativo

00:00:06.620 --> 00:00:11.000
esta quase pronto, faltam detalhes finais.
"""


def _caption_batch(tmp_path, sid="YtOrig12345"):
    """Inventory batch whose meta advertises a pt-orig automatic caption
    track, with the VTT payload present in the media cache."""
    out, cache = _inventory_batch(
        tmp_path, sid=sid, desc="Video em portugues sobre paraquedismo")
    info = {
        "id": sid, "title": "t", "language": "pt",
        "webpage_url": "https://youtu.be/" + sid,
        "automatic_captions": {"pt-orig": [{"ext": "vtt"}]},
        "subtitles": {},
    }
    meta_dir = out / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    _write_json(meta_dir / f"{sid}.info.json", info)
    (cache / f"{sid}.pt-orig.vtt").write_text(VTT, encoding="utf-8")
    _write_json(out / "inventory.json", {
        "ok": True, "count": 1, "rows": [{
            "id": sid, "description": "d", "video_exists": True,
            "media_exists": True, "media_kind": "video",
            "media_path": str(cache / f"{sid}.mp4"), "duration_seconds": 11}]})
    return out, cache, sid


def _fail_if_called(cmd, **kw):
    raise AssertionError("transcriber must not be invoked for original-track sources")


def test_captions_first_materializes_transcript_without_gpu(tmp_path, monkeypatch):
    mod = _load()
    out, cache, sid = _caption_batch(tmp_path)
    monkeypatch.setattr(subprocess, "run", _fail_if_called)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=True)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    transcript = _json(out / "transcripts" / f"{sid}.json")
    assert transcript["ok"] is True
    assert transcript["backend"] == "captions-first"
    assert "primeira versao do Skydive" in transcript["text"]
    assert transcript["detected_lang"] == "pt"
    assert transcript.get("language_provenance"), "provenance required for audit trust"


def test_captions_first_report_accounts_zero_gpu_seconds(tmp_path, monkeypatch):
    mod = _load()
    out, cache, sid = _caption_batch(tmp_path)
    monkeypatch.setattr(subprocess, "run", _fail_if_called)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=True)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    result = payload["result"]
    assert result["captions_first_count"] == 1
    assert result["gpu_seconds_total"] == 0.0
    row = [r for r in result["results"] if r["id"] == sid][0]
    assert row["status"] == "captions-first"
    assert row["rc"] == 0
    report = _json(out / "asr-batch-report.json")
    assert report["captions_first_count"] == 1


def test_captions_first_segments_carry_real_timestamps(tmp_path, monkeypatch):
    mod = _load()
    out, cache, sid = _caption_batch(tmp_path)
    monkeypatch.setattr(subprocess, "run", _fail_if_called)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=True)
    mod.cmd_asr(args)
    transcript = _json(out / "transcripts" / f"{sid}.json")
    segs = transcript["segments"]
    assert len(segs) == 2
    assert abs(segs[0]["start"] - 0.62) < 0.01
    assert abs(segs[0]["end"] - 6.62) < 0.01
    assert abs(segs[1]["start"] - 6.62) < 0.01
    assert all(isinstance(s["text"], str) and s["text"] for s in segs)


def test_no_original_track_falls_back_to_gpu(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    _write_json(out / "inventory.json", {
        "ok": True, "count": 1, "rows": [{
            "id": "Abc123", "description": "d", "video_exists": True,
            "media_exists": True, "media_kind": "video",
            "media_path": str(cache / "Abc123.mp4"), "duration_seconds": 10}]})
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        kw["stdout"].write(json.dumps({"ok": True, "text": "hello",
                                       "detected_lang": "en"}))
        kw["stderr"].write("")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=True)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    assert called, "GPU transcriber must run when no original track exists"
    assert payload["result"]["captions_first_count"] == 0
    assert payload["result"]["gpu_seconds_total"] >= 0.0


def test_captions_first_disabled_flag_forces_gpu(tmp_path, monkeypatch):
    mod = _load()
    out, cache, sid = _caption_batch(tmp_path)
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        kw["stdout"].write(json.dumps({"ok": True, "text": "gpu text",
                                       "detected_lang": "pt"}))
        kw["stderr"].write("")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=False)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    assert called, "captions_first=False must keep the GPU path"
    assert payload["result"]["captions_first_count"] == 0


def test_missing_payload_falls_back_to_gpu(tmp_path, monkeypatch):
    mod = _load()
    out, cache, sid = _caption_batch(tmp_path)
    # advertise the track but delete the payload file
    (cache / f"{sid}.pt-orig.vtt").unlink()
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        kw["stdout"].write(json.dumps({"ok": True, "text": "gpu fallback",
                                       "detected_lang": "pt"}))
        kw["stderr"].write("")
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=True)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    assert called, "missing payload must not produce a captions-first transcript"
    transcript = _json(out / "transcripts" / f"{sid}.json")
    assert transcript.get("backend") != "captions-first"


YOUTUBE_ROLLING_VTT = """WEBVTT
Kind: captions
Language: en

00:00:00.100 --> 00:00:03.290 align:start position:0%

Your<00:00:00.300><c> whole</c><00:00:00.700><c> desktop</c>

00:00:03.290 --> 00:00:03.300 align:start position:0%
Your whole desktop


00:00:03.300 --> 00:00:07.090 align:start position:0%
Your whole desktop
shell<00:00:03.400><c> in</c><00:00:04.400><c> 15</c><00:00:05.300><c> megabytes</c>

00:00:07.090 --> 00:00:07.100 align:start position:0%
shell in 15 megabytes


00:00:07.100 --> 00:00:08.390 align:start position:0%
shell in 15 megabytes
of RAM.
"""


def test_rolling_youtube_vtt_is_deduped(tmp_path, monkeypatch):
    mod = _load()
    out, cache, sid = _caption_batch(tmp_path)
    (cache / f"{sid}.pt-orig.vtt").write_text(YOUTUBE_ROLLING_VTT, encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", _fail_if_called)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=5, transcriber=None, captions_first=True)
    payload, rc = mod.cmd_asr(args)
    assert rc == 0, payload
    transcript = _json(out / "transcripts" / f"{sid}.json")
    text = transcript["text"]
    assert text.count("Your whole desktop") == 1, f"rolling duplication leaked: {text}"
    assert text.count("shell in 15 megabytes") == 1, f"rolling duplication leaked: {text}"
    assert "of RAM." in text
