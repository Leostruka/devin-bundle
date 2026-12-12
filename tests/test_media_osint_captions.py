"""Captions-digest contract tests for media-osint."""
import json
import subprocess

from media_osint_helpers import _json, _load, _ns, _run, _write_json

VTT = """WEBVTT

00:00:01.000 --> 00:00:02.000
Olá <i>mundo</i>

00:00:03.000 --> 00:00:04.500
segunda linha
"""


def _caption_batch(tmp_path):
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    (out / "meta").mkdir(parents=True)
    cache.mkdir()
    _write_json(out / "meta" / "Video12345.info.json", {
        "id": "Video12345", "language": "pt",
        "subtitles": {"en": [{"ext": "vtt", "url": "https://captions.invalid/en"}]},
        "automatic_captions": {
            "en-orig": [{"ext": "vtt", "url": "https://captions.invalid/en-orig"}],
            "pt-orig": [{"ext": "vtt", "url": "https://captions.invalid/pt-orig"}],
        },
    })
    _write_json(out / "meta" / "NoCaps123.info.json", {
        "id": "NoCaps123", "language": "en", "subtitles": {},
        "automatic_captions": {},
    })
    (cache / "Video12345.pt-orig.vtt").write_text(VTT, encoding="utf-8")
    return out, cache


def test_captions_digest_prefers_original_track_and_marks_none(tmp_path, monkeypatch):
    mod = _load()

    def forbidden_subprocess(*args, **kwargs):
        raise AssertionError("captions stage must not spawn network/tool subprocesses")

    monkeypatch.setattr(subprocess, "run", forbidden_subprocess)
    out, cache = _caption_batch(tmp_path)
    payload, rc = mod.cmd_captions(_ns(out=str(out), media_cache=str(cache)))
    assert rc == 0
    assert payload["result"]["present_count"] == 1
    assert payload["result"]["none_count"] == 1
    digest = (out / "captions.md").read_text(encoding="utf-8")
    assert digest.count("## ") == 2
    assert "track: pt-orig" in digest
    assert "kind: automatic" in digest
    assert "original_track: yes" in digest
    assert "- [00:00:01.000] Olá mundo" in digest
    assert "- [00:00:03.000] segunda linha" in digest
    assert "## NoCaps123\ncaptions: none" in digest
    assert "https://captions.invalid" not in digest


def test_captions_digest_is_idempotent_and_writes_machine_report(tmp_path):
    mod = _load()
    out, cache = _caption_batch(tmp_path)
    args = _ns(out=str(out), media_cache=str(cache))
    first, rc1 = mod.cmd_captions(args)
    before = (out / "captions.md").read_text(encoding="utf-8")
    second, rc2 = mod.cmd_captions(args)
    assert (rc1, rc2) == (0, 0)
    assert (out / "captions.md").read_text(encoding="utf-8") == before
    report = _json(out / "captions-report.json")
    row = [row for row in report["rows"] if row["id"] == "Video12345"][0]
    assert row["status"] == "present"
    assert row["line_count"] == 2


def test_captions_malformed_info_json_is_explicit_failure(tmp_path):
    mod = _load()
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    (out / "meta").mkdir(parents=True)
    cache.mkdir()
    (out / "meta" / "Bad123.info.json").write_text("{bad", encoding="utf-8")
    payload, rc = mod.cmd_captions(_ns(out=str(out), media_cache=str(cache)))
    assert rc != 0
    assert payload["ok"] is False
    assert "invalid json" in payload["result"]["rows"][0]["error"]


def test_captions_cli_subcommand_emits_envelope(tmp_path):
    out, cache = _caption_batch(tmp_path)
    proc = _run(["captions", "--out", str(out), "--media-cache", str(cache)])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["result"]["count"] == 2


def test_captions_manual_original_language_outranks_auto_original(tmp_path):
    mod = _load()
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    (out / "meta").mkdir(parents=True)
    cache.mkdir()
    _write_json(out / "meta" / "Manual123.info.json", {
        "id": "Manual123", "language": "pt",
        "subtitles": {"pt": [{"ext": "vtt", "url": "https://captions.invalid/pt"}]},
        "automatic_captions": {
            "pt-orig": [{"ext": "vtt", "url": "https://captions.invalid/pt-orig"}],
        },
    })
    (cache / "Manual123.pt.vtt").write_text(VTT, encoding="utf-8")
    (cache / "Manual123.pt-orig.vtt").write_text(
        VTT.replace("Olá", "AUTO"), encoding="utf-8")
    payload, rc = mod.cmd_captions(_ns(out=str(out), media_cache=str(cache)))
    assert rc == 0
    digest = (out / "captions.md").read_text(encoding="utf-8")
    assert "track: pt | kind: manual" in digest
    assert "AUTO" not in digest


def test_captions_digest_parses_json3_payloads(tmp_path):
    mod = _load()
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    (out / "meta").mkdir(parents=True)
    cache.mkdir()
    _write_json(out / "meta" / "Json12345.info.json", {
        "id": "Json12345", "language": "en", "subtitles": {},
        "automatic_captions": {
            "en-orig": [{"ext": "json3", "url": "https://captions.invalid/json3"}],
        },
    })
    (cache / "Json12345.en-orig.json3").write_text(json.dumps({
        "events": [
            {"tStartMs": 1000, "segs": [{"utf8": "hello "}, {"utf8": "json"}]},
            {"tStartMs": 2500, "segs": [{"utf8": "second"}]},
        ]}), encoding="utf-8")
    payload, rc = mod.cmd_captions(_ns(out=str(out), media_cache=str(cache)))
    assert rc == 0
    digest = (out / "captions.md").read_text(encoding="utf-8")
    assert "- [00:00:01.000] hello json" in digest
    assert "- [00:00:02.500] second" in digest
