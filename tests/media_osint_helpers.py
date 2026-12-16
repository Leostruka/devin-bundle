"""Shared deterministic fixtures for media-OSINT CLI regression tests."""
import argparse
import importlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "media-tools" / "media_osint.py"


def _load():
    sys.path.insert(0, str(ROOT / "extensions" / "media-tools"))
    return importlib.import_module("media_osint")


def _run(argv, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=cwd)


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


def _links(tmp_path, urls):
    p = tmp_path / "links.txt"
    p.write_text("\n".join(urls) + "\n", encoding="utf-8")
    return p


def _ns(**kw):
    return argparse.Namespace(**kw)


def _prepare_batch(tmp_path, urls=None):
    mod = _load()
    if urls is None:
        urls = [
            "https://www.instagram.com/alice/reel/Abc123/",
            "https://www.instagram.com/alice/reel/Abc123/",
            "https://youtu.be/abcdefghijk",
        ]
    links = _links(tmp_path, urls)
    out = tmp_path / "out"
    args = _ns(links=str(links), out=str(out),
               research_root=str(tmp_path / "research"), force=False)
    payload, rc = mod.cmd_prepare(args)
    return mod, payload, rc, out


def _inventory_batch(tmp_path, sid="Abc123", desc="English video about the harness",
                     media_suffix=".mp4", media_bytes=b"video", duration=10):
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    for d in (out / "meta", cache, out / "transcripts", out / "frames"):
        d.mkdir(parents=True, exist_ok=True)
    info = {"id": sid, "title": "t", "description": desc,
            "webpage_url": "https://example.test"}
    if duration is not None:
        info["duration"] = duration
    _write_json(cache / f"{sid}.info.json", info)
    (cache / f"{sid}{media_suffix}").write_bytes(media_bytes)
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 1, "rows": [{
            "url": "https://example.test/reel/x/", "id": sid,
            "platform": "instagram", "download": True,
            "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    return out, cache


def _language_batch(tmp_path, sid="Pt12345", desc="Como usar uma máquina grátis", auto_lang="en"):
    out, cache = _inventory_batch(tmp_path, sid=sid, desc=desc)
    _write_json(out / "inventory.json", {
        "ok": True, "count": 1, "rows": [{
            "id": sid, "description": desc, "video_exists": True,
            "media_exists": True, "media_kind": "video",
            "media_path": str(cache / f"{sid}.mp4"), "duration_seconds": 10}]})
    _write_json(out / "transcripts" / f"{sid}.json", {
        "ok": True, "text": "This is an English-looking translation",
        "detected_lang": auto_lang, "lang_confidence": 0.99})
    return out, cache


def _coverage_batch(tmp_path, sid="DgweM0sib8_"):
    out, cache = _language_batch(tmp_path, sid=sid, desc="English video about the harness", auto_lang="en")
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 1, "rows": [{
            "url": "https://www.instagram.com/reel/x/", "id": sid,
            "platform": "instagram", "download": True,
            "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    sheet = out / "frames" / f"{sid}_01.jpg"
    sheet.write_bytes(b"jpg")
    _write_json(out / "frames-report.json", {
        "ok": True, "results": [{"id": sid, "sheets": [f"frames/{sid}_01.jpg"],
                                  "errors": []}]})
    _write_json(out / "acquisition-report.json", {
        "ok": True, "records": [{"id": sid, "status": "downloaded"}]})
    _write_json(out / "asr-batch-report.json", {
        "ok": True, "results": [{"id": sid, "status": "ok", "rc": 0}]})
    _write_json(out / "asr-language-audit.json", {
        "ok": True, "rows": [{
            "id": sid, "status": "auto-ok",
            "canonical_transcript": f"transcripts/{sid}.json"}]})
    (out / "dl_errors.log").write_text("", encoding="utf-8")
    return out, cache


def _image_coverage_batch(tmp_path, sid="DgZgaiIg2iI"):
    out, cache = _inventory_batch(
        tmp_path, sid=sid, media_suffix=".jpg", media_bytes=b"jpeg",
        duration=None)
    media_path = cache / f"{sid}.jpg"
    _write_json(out / "inventory.json", {
        "ok": True, "count": 1, "rows": [{
            "id": sid, "description": "image post", "video_exists": False,
            "media_exists": True, "media_kind": "image",
            "media_path": str(media_path), "size_bytes": 4}]})
    _write_json(out / "source_map.json", {
        "ok": True, "input_count": 1, "rows": [{
            "url": "https://www.instagram.com/p/x/", "id": sid,
            "platform": "instagram", "download": True,
            "duplicate_input": False, "prior_cards": []}],
        "errors": []})
    sheet = out / "frames" / f"{sid}_01.jpg"
    sheet.write_bytes(b"jpg")
    _write_json(out / "frames-report.json", {
        "ok": True, "results": [{
            "id": sid, "media_kind": "image",
            "sheets": [f"frames/{sid}_01.jpg"], "errors": []}]})
    _write_json(out / "acquisition-report.json", {
        "ok": True, "records": [{
            "id": sid, "status": "downloaded", "media_kind": "image"}]})
    _write_json(out / "asr-batch-report.json", {
        "ok": True, "noop_reason": "no-audio-media", "results": []})
    _write_json(out / "asr-language-audit.json", {"ok": True, "rows": []})
    (out / "dl_errors.log").write_text("", encoding="utf-8")
    return out, cache
