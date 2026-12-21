"""Chain orchestrator regression tests for media-osint.

The canonical mechanical sequence is prepare -> download -> inventory ->
captions -> frames -> ocr -> asr -> language-audit -> reasr -> language-audit ->
coverage. Operator omission of the post-ASR stages was the evidenced root
process failure (ledger 2026-12-20, C52B): the chain subcommand exists so
there is one command, not nine decisions.
"""
import base64
import json
import types
from pathlib import Path

# Valid 8x8 JPEG (solid color) so the adaptive visual sampler's PIL stage
# can decode fake frames; identical bytes emulate a static video, which
# correctly collapses to a single deduped tile.
FAKE_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQFxQYGBcUFhYaHSUfGhsj"
    "HBYWICwgIyYnKSopGR8tMC0oMCUoKSj/2wBDAQcHBwoIChMKChMoGhYaKCgoKCgoKCgoKCgoKCgoKCgoKCgo"
    "KCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCj/wAARCAAIAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEA"
    "AAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEI"
    "I0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4"
    "eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo"
    "6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQA"
    "AQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNE"
    "RUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3"
    "uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDziiiivCPpT//Z")

from media_osint_helpers import (
    _json, _links, _load, _ns, _write_json,
)

SID = "Abc123"


def _seed_cache(cache, sid=SID, desc="English video about the harness",
                duration=10):
    """Fake yt-dlp payload writer: media plus trackless info.json."""
    info = {"id": sid, "title": "Harness explainer", "description": desc,
            "webpage_url": "https://example.test", "duration": duration}
    _write_json(cache / f"{sid}.info.json", info)
    (cache / f"{sid}.mp4").write_bytes(b"video")


def _fake_subprocess(cache, transcribed=None, fail_ffmpeg=False):
    """Router faking yt-dlp, ffmpeg, and the transcriber in one callable.

    transcribed: mapping of transcript output filename stem behavior; default
    writes valid English transcripts for every invocation.
    """
    def fake_run(cmd, **kw):
        exe = Path(str(cmd[0])).name.lower()
        joined = " ".join(str(c) for c in cmd)
        if "ffmpeg" in exe or "ffmpeg" in joined.split()[0]:
            if fail_ffmpeg:
                return types.SimpleNamespace(returncode=1, stdout="", stderr="boom")
            target = Path(cmd[-1])
            target.parent.mkdir(parents=True, exist_ok=True)
            if "%" in target.name:
                # probe-pass printf pattern: emit a handful of identical
                # frames (static content -> zero scene cuts)
                stem = target.name.split("%")[0]
                for n in range(1, 5):
                    (target.parent / f"{stem}{n:05d}.jpg").write_bytes(FAKE_JPEG)
            elif target.suffix == "-":
                pass  # null-muxer invocations write nothing
            else:
                target.write_bytes(FAKE_JPEG)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if kw.get("stdout") is not None and hasattr(kw["stdout"], "write"):
            # transcriber invocation: stdout is an open file handle
            kw["stdout"].write(json.dumps({
                "ok": True, "text": "hello this is a harness transcript with enough words",
                "detected_lang": "en", "lang_confidence": 0.99}))
            return types.SimpleNamespace(returncode=0)
        if "yt-dlp" in exe or exe == "yt-dlp":
            # emit the media plus info.json the real yt-dlp would write
            out_template = str(cmd[cmd.index("-o") + 1]) if "-o" in cmd else ""
            cache_dir = Path(out_template).parent if out_template else cache
            cache_dir.mkdir(parents=True, exist_ok=True)
            _seed_cache(cache_dir)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    return fake_run


def _chain_args(tmp_path, links=None, out=None, cache=None, **extra):
    out = out or tmp_path / "out"
    cache = cache or tmp_path / "cache"
    base = dict(out=str(out), media_cache=str(cache), links=None,
                lang_map=None, model="small", workers=1)
    base.update(extra)
    if links is not None:
        base["links"] = str(links)
    return _ns(**base), out, cache


def test_chain_runs_canonical_sequence_end_to_end(tmp_path, monkeypatch):
    mod = _load()
    assert hasattr(mod, "cmd_chain"), "chain subcommand missing"
    links = _links(tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    cache = tmp_path / "cache"
    monkeypatch.setattr(
        __import__("subprocess"), "run", _fake_subprocess(cache))
    args, out, _ = _chain_args(tmp_path, links=links)
    payload, rc = mod.cmd_chain(args)
    assert rc == 0, payload
    assert payload["ok"] is True
    names = [row["stage"] for row in payload["result"]["stages"]]
    assert names == [
        "prepare", "download", "inventory", "captions", "frames", "ocr",
        "asr", "language-audit", "reasr", "language-audit-post-reasr",
        "coverage"]
    assert all(row["rc"] == 0 for row in payload["result"]["stages"])
    for artifact in (
            "source_map.json", "acquisition-report.json", "inventory.json",
            "captions-report.json", "frames-report.json",
            "ocr-report.json", "asr-batch-report.json",
            "asr-language-audit.json",
            "asr-reasr-report.json", "coverage-report.json",
            "chain-report.json"):
        assert (out / artifact).is_file(), artifact
    report = _json(out / "chain-report.json")
    assert report["ok"] is True
    assert report["failing_stages"] == []
    assert report["coverage_ok"] is True


def test_chain_continues_and_reports_all_stage_failures(tmp_path, monkeypatch):
    """Row-level stage failure is accounted evidence, not a stop condition:
    every stage row must be present, the failure must surface in
    failing_stages, and coverage adjudicates the batch red."""
    mod = _load()
    links = _links(tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    cache = tmp_path / "cache"
    monkeypatch.setattr(
        __import__("subprocess"), "run", _fake_subprocess(cache, fail_ffmpeg=True))
    args, out, _ = _chain_args(tmp_path, links=links)
    payload, rc = mod.cmd_chain(args)
    assert rc != 0
    assert payload["ok"] is False
    names = [row["stage"] for row in payload["result"]["stages"]]
    assert names == [
        "prepare", "download", "inventory", "captions", "frames", "ocr",
        "asr", "language-audit", "reasr", "language-audit-post-reasr",
        "coverage"]
    assert payload["result"]["failing_stages"] == ["frames", "coverage"]
    assert payload["result"]["coverage_ok"] is False
    report = _json(out / "chain-report.json")
    assert report["ok"] is False
    assert report["failing_stages"] == ["frames", "coverage"]


def test_chain_skips_prepare_when_source_map_exists(tmp_path, monkeypatch):
    mod = _load()
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    out.mkdir(parents=True)
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 1, "rows": [{
            "url": "https://www.instagram.com/alice/reel/Abc123/", "id": SID,
            "platform": "instagram", "download": True,
            "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    (out / "download-links.txt").write_text(
        "https://www.instagram.com/alice/reel/Abc123/\n", encoding="utf-8")
    monkeypatch.setattr(
        __import__("subprocess"), "run", _fake_subprocess(cache))
    args = _ns(out=str(out), media_cache=str(cache), links=None,
               lang_map=None, model="small", workers=1)
    payload, rc = mod.cmd_chain(args)
    assert rc == 0, payload
    prepare_row = payload["result"]["stages"][0]
    assert prepare_row["stage"] == "prepare"
    assert prepare_row["skipped"] is True


def test_chain_requires_links_when_unprepared(tmp_path):
    mod = _load()
    args, out, _ = _chain_args(tmp_path, links=None)
    payload, rc = mod.cmd_chain(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "links" in payload.get("error", "")
    assert not (out / "source_map.json").exists()


def test_chain_resume_is_idempotent(tmp_path, monkeypatch):
    mod = _load()
    links = _links(tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    cache = tmp_path / "cache"
    monkeypatch.setattr(
        __import__("subprocess"), "run", _fake_subprocess(cache))
    args, out, _ = _chain_args(tmp_path, links=links)
    payload, rc = mod.cmd_chain(args)
    assert rc == 0, payload
    payload2, rc2 = mod.cmd_chain(args)
    assert rc2 == 0, payload2
    assert payload2["ok"] is True
    asr_report = _json(out / "asr-batch-report.json")
    assert asr_report["results"][0]["status"] == "skipped-existing"


def test_chain_write_plan_reasr_second_audit_flow(tmp_path, monkeypatch):
    """The evidenced failure chain: metadata/ASR mismatch must flow through
    write-plan -> reasr -> second audit -> corrected canonical without any
    operator intervention."""
    mod = _load()
    links = _links(tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    cache = tmp_path / "cache"

    desc = "Como usar uma máquina grátis para transcrever vídeos"
    def fake_run(cmd, **kw):
        exe = Path(str(cmd[0])).name.lower()
        joined = " ".join(str(c) for c in cmd)
        if "ffmpeg" in exe or "ffmpeg" in joined.split()[0]:
            target = Path(cmd[-1])
            target.parent.mkdir(parents=True, exist_ok=True)
            if "%" in target.name:
                stem = target.name.split("%")[0]
                for n in range(1, 5):
                    (target.parent / f"{stem}{n:05d}.jpg").write_bytes(FAKE_JPEG)
            elif target.suffix == "-":
                pass
            else:
                target.write_bytes(FAKE_JPEG)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if kw.get("stdout") is not None and hasattr(kw["stdout"], "write"):
            lang = "en"
            if "--lang" in cmd:
                lang = str(cmd[cmd.index("--lang") + 1])
            if lang == "auto":
                lang = "en"
            kw["stdout"].write(json.dumps({
                "ok": True, "text": ("transcricao forcada em portugues com palavras suficientes" if lang == "pt" else "hello this is english speech with enough words"),
                "detected_lang": lang, "lang_confidence": 0.99}))
            return types.SimpleNamespace(returncode=0)
        if "yt-dlp" in exe or exe == "yt-dlp":
            out_template = str(cmd[cmd.index("-o") + 1]) if "-o" in cmd else ""
            cache_dir = Path(out_template).parent if out_template else cache
            cache_dir.mkdir(parents=True, exist_ok=True)
            info = {"id": SID, "title": "máquina grátis", "description": desc,
                    "webpage_url": "https://example.test", "duration": 10}
            _write_json(cache_dir / f"{SID}.info.json", info)
            (cache_dir / f"{SID}.mp4").write_bytes(b"video")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(__import__("subprocess"), "run", fake_run)
    args, out, _ = _chain_args(tmp_path, links=links)
    payload, rc = mod.cmd_chain(args)
    assert rc == 0, payload
    audit = _json(out / "asr-language-audit.json")
    row = audit["rows"][0]
    assert row["status"] == "corrected", row
    assert row["canonical_transcript"] == f"transcripts/{SID}.pt.json"
    reasr_report = _json(out / "asr-reasr-report.json")
    assert reasr_report["count"] == 1
    coverage = _json(out / "coverage-report.json")
    assert coverage["ok"] is True
