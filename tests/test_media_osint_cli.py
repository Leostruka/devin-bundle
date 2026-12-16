"""Prepare, URL parsing, and download contract tests for media-osint."""
import json
import shutil
import subprocess
import types
from pathlib import Path

from media_osint_helpers import (
    _json, _links, _load, _ns, _prepare_batch, _run, _write_json,
)


def test_prepare_envelope_missing_file():
    proc = _run(["prepare", "--links", "nonexistent-media-links.txt",
                 "--out", "nonexistent-media-out"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "media-tools"


def test_prepare_parses_dedupes_and_platforms(tmp_path):
    mod, payload, rc, out = _prepare_batch(tmp_path)
    assert rc == 0
    assert payload["result"]["input_count"] == 3
    assert payload["result"]["unique_count"] == 2
    assert payload["result"]["duplicate_input_count"] == 1
    rows = payload["result"]["rows"]
    assert rows[0]["prior_cards"] == []
    assert rows[1]["duplicate_input"] is True
    assert rows[2]["platform"] == "youtube"
    source_map = _json(out / "source_map.json")
    assert source_map["input_count"] == 3
    assert (out / "download-links.txt").read_text(
        encoding="utf-8").count("http") == 2


def test_prepare_prior_card_excludes_download(tmp_path):
    research = tmp_path / "research"
    prior = research / "media-osint-old" / "cards"
    prior.mkdir(parents=True)
    (prior / "Abc123.md").write_text("# prior\n", encoding="utf-8")
    urls = ["https://www.instagram.com/alice/reel/Abc123/"]
    mod, payload, rc, out = _prepare_batch(tmp_path, urls)
    # recreate research root discovery: the helper passes tmp/research
    assert rc == 0
    row = payload["result"]["rows"][0]
    assert row["prior_cards"]
    assert row["download"] is False
    assert not (out / "download-links.txt").read_text(encoding="utf-8").strip()


def test_prepare_empty_prior_card_does_not_suppress_download(tmp_path):
    research = tmp_path / "research"
    prior = research / "media-osint-old" / "cards"
    prior.mkdir(parents=True)
    (prior / "Abc123.md").write_bytes(b"")
    mod, payload, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    assert rc == 0
    row = payload["result"]["rows"][0]
    assert row["prior_cards"] == []
    assert row["download"] is True


def test_prepare_prior_scan_failure_is_fail_open_with_warning(tmp_path, monkeypatch):
    original_glob = Path.glob

    def bad_glob(self, pattern):
        if self == tmp_path / "research":
            raise OSError("scan denied")
        return original_glob(self, pattern)

    (tmp_path / "research").mkdir()
    monkeypatch.setattr(Path, "glob", bad_glob)
    mod, payload, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    assert rc == 0
    assert payload["result"]["prior_scan_warning"] == "scan denied"
    assert payload["result"]["rows"][0]["download"] is True


def test_prepare_rejects_unrecognized_source(tmp_path):
    _, payload, rc, out = _prepare_batch(
        tmp_path, ["https://example.com/not-a-media-url"])
    assert rc != 0
    assert payload["ok"] is False
    assert payload["result"]["errors"]


def test_prepare_rejects_empty_input(tmp_path):
    _, payload, rc, out = _prepare_batch(tmp_path, [])
    assert rc != 0
    assert payload["ok"] is False
    assert payload["status"] == "rejected"
    assert payload["result"]["input_count"] == 0


def test_prepare_rejects_output_path_that_is_a_file(tmp_path):
    links = _links(tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    out = tmp_path / "occupied-file"
    out.write_text("keep\n", encoding="utf-8")
    proc = _run(["prepare", "--links", str(links), "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["status"] == "rejected"
    assert "internal error" not in payload.get("error", "")
    assert out.read_text(encoding="utf-8") == "keep\n"


def test_prepare_refuses_nonempty_output_without_force(tmp_path):
    links = _links(tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    out = tmp_path / "occupied"
    out.mkdir()
    (out / "keep.txt").write_text("keep\n", encoding="utf-8")
    proc = _run(["prepare", "--links", str(links), "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert (out / "keep.txt").read_text(encoding="utf-8") == "keep\n"


def test_prepare_force_allows_reprepare(tmp_path):
    links = _links(tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    out = tmp_path / "occupied"
    out.mkdir()
    (out / "stale.txt").write_text("stale\n", encoding="utf-8")
    proc = _run(["prepare", "--links", str(links), "--out", str(out),
                 "--force"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (out / "source_map.json").exists()


def test_source_id_parser_strictness():
    mod = _load()
    assert mod.source_id("https://www.instagram.com/x/reel/Ab_C-12/") == (
        "instagram", "Ab_C-12")
    assert mod.source_id("https://youtu.be/abcdefghijk") == (
        "youtube", "abcdefghijk")
    assert mod.source_id("https://evil.example/reel/../../x") == (None, None)


def test_source_id_rejects_lookalike_hosts():
    mod = _load()
    assert mod.source_id("https://notinstagram.com/reel/Ab_C-12/") == (None, None)
    assert mod.source_id("https://evil.example/x/instagram.com/reel/Ab_C-12") == (None, None)
    assert mod.source_id("https://youtube.com.evil.example/watch?v=abcdefghijk") == (None, None)


def test_source_id_rejects_plaintext_http_media_urls():
    mod = _load()
    assert mod.source_id("http://www.instagram.com/reel/Ab_C-12/") == (None, None)
    assert mod.source_id("http://youtu.be/abcdefghijk") == (None, None)


def test_download_empty_plan_is_explicit_noop_for_reuse_batch(tmp_path):
    research = tmp_path / "research"
    prior = research / "media-osint-old" / "cards"
    prior.mkdir(parents=True)
    (prior / "Abc123.md").write_text("# prior\n", encoding="utf-8")
    mod, payload, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    assert rc == 0
    assert not (out / "download-links.txt").read_text(encoding="utf-8").strip()
    args = _ns(out=str(out), media_cache=str(tmp_path / "cache"), timeout=1,
               socket_timeout=1, format="best", dry_run=False)
    payload, rc = mod.cmd_download(args)
    assert rc == 0
    assert payload["ok"] is True
    assert payload["result"]["count"] == 0
    assert payload["result"]["noop_reason"] == "no-download-needed"


def test_download_dry_run_plans_without_network(tmp_path):
    mod, payload, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"
    args = _ns(out=str(out), media_cache=str(cache), timeout=1,
               socket_timeout=1, format="worst", dry_run=True)
    payload, rc = mod.cmd_download(args)
    assert rc == 0
    assert payload["result"]["dry_run"] is True
    assert payload["result"]["records"][0]["status"] == "would-download"
    assert not list(cache.glob("*.mp4"))


def test_download_success_copies_metadata_and_reports(tmp_path, monkeypatch):
    mod, _, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"

    commands = []

    def fake_run(cmd, **kw):
        commands.append(cmd)
        sid = cmd[1].rstrip('/').split('/')[-1]
        (cache / f"{sid}.info.json").write_text(
            json.dumps({"id": sid, "title": "t", "duration": 2}),
            encoding="utf-8")
        (cache / f"{sid}.mp4").write_bytes(b"video")
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5,
               socket_timeout=1, format="worst", dry_run=False)
    payload, rc = mod.cmd_download(args)
    assert rc == 0
    assert payload["result"]["downloaded_count"] == 1
    assert "--ignore-config" in commands[0]
    assert "--write-subs" not in commands[0]
    assert "--write-auto-subs" not in commands[0]
    assert "--sub-langs" not in commands[0]
    assert len(commands) == 1  # no advertised caption track, no caption fetch
    assert (out / "meta" / "Abc123.info.json").exists()
    report = _json(out / "acquisition-report.json")
    assert report["records"][0]["status"] == "downloaded"


def test_download_fetches_media_before_targeted_caption_track(tmp_path, monkeypatch):
    mod, _, rc, out = _prepare_batch(
        tmp_path, ["https://www.youtube.com/watch?v=abcdefghijk"])
    cache = tmp_path / "cache"
    commands = []
    info = {
        "id": "abcdefghijk", "extractor_key": "youtube",
        "webpage_url": "https://www.youtube.com/watch?v=abcdefghijk",
        "subtitles": {},
        "automatic_captions": {
            "en-orig": [{"ext": "vtt", "url": "https://captions.invalid/en"}],
            "en": [{"ext": "vtt", "url": "https://captions.invalid/en-auto"}],
        },
    }

    def fake_run(cmd, **kw):
        commands.append(list(cmd))
        if "--skip-download" not in cmd:
            (cache / "abcdefghijk.info.json").write_text(
                json.dumps(info), encoding="utf-8")
            (cache / "abcdefghijk.mp4").write_bytes(b"video")
        else:
            (cache / "abcdefghijk.en-orig.vtt").write_text(
                "WEBVTT" + chr(10) + chr(10) + "hello" + chr(10),
                encoding="utf-8")
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc == 0
    media_cmd, caption_cmd = commands
    assert "--write-subs" not in media_cmd
    assert "--write-auto-subs" not in media_cmd
    assert "--sub-langs" not in media_cmd
    assert "--skip-download" in caption_cmd
    assert "--write-auto-subs" in caption_cmd
    assert "--write-subs" not in caption_cmd
    lang_at = caption_cmd.index("--sub-langs") + 1
    assert caption_cmd[lang_at] == "en-orig"
    assert "all" not in caption_cmd[lang_at]
    row = payload["result"]["records"][0]
    assert row["status"] == "downloaded"
    assert row["caption_status"] == "downloaded"


def test_caption_rate_limit_degrades_but_preserves_downloaded_media(tmp_path, monkeypatch):
    mod, _, _, out = _prepare_batch(
        tmp_path, ["https://www.youtube.com/watch?v=abcdefghijk"])
    cache = tmp_path / "cache"
    info = {
        "id": "abcdefghijk", "extractor_key": "youtube",
        "webpage_url": "https://www.youtube.com/watch?v=abcdefghijk",
        "subtitles": {},
        "automatic_captions": {
            "en-orig": [{"ext": "vtt", "url": "https://captions.invalid/en"}],
        },
    }

    def fake_run(cmd, **kw):
        if "--skip-download" not in cmd:
            (cache / "abcdefghijk.info.json").write_text(
                json.dumps(info), encoding="utf-8")
            (cache / "abcdefghijk.mp4").write_bytes(b"video")
            return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")
        return types.SimpleNamespace(
            returncode=1, stdout="",
            stderr="ERROR: Unable to download video subtitles for 'en-orig': HTTP Error 429: Too Many Requests")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc == 0
    assert payload["ok"] is True
    assert payload["status"] == "degraded"
    row = payload["result"]["records"][0]
    assert row["status"] == "downloaded"
    assert row["caption_status"] == "failed"
    assert "429" in row["caption_error"]
    errors = (out / "dl_errors.log").read_text(encoding="utf-8")
    assert "abcdefghijk | captions |" in errors


def test_download_image_only_post_uses_thumbnail_visual_evidence(tmp_path, monkeypatch):
    mod, _, _, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/deemostech/p/Abc123/"])
    cache = tmp_path / "cache"
    commands = []

    def fake_run(cmd, **kw):
        commands.append(list(cmd))
        if "--write-thumbnail" in cmd:
            info = {
                "id": "Abc123", "extractor_key": "Instagram",
                "webpage_url": "https://www.instagram.com/deemostech/p/Abc123/",
                "formats": [], "thumbnail": "https://cdn.invalid/image.jpg",
            }
            (cache / "Abc123.info.json").write_text(
                json.dumps(info), encoding="utf-8")
            (cache / "Abc123.jpg").write_bytes(b"jpeg")
            return types.SimpleNamespace(returncode=0, stdout="image", stderr="")
        return types.SimpleNamespace(
            returncode=1, stdout="",
            stderr="ERROR: [Instagram] Abc123: There is no video in this post")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc == 0, payload
    assert len(commands) == 2
    media_cmd, image_cmd = commands
    assert "--write-thumbnail" not in media_cmd
    assert "--skip-download" in image_cmd
    assert "--write-info-json" in image_cmd
    assert "--ignore-no-formats-error" in image_cmd
    row = payload["result"]["records"][0]
    assert row["status"] == "downloaded"
    assert row["returncode"] == 0
    assert row["video_returncode"] == 1
    assert row["media_kind"] == "image"
    assert row["image_fallback_status"] == "downloaded"
    assert row["caption_status"] == "none"
    assert row["media_path"].endswith("Abc123.jpg")
    assert row["image_log_path"]
    assert (out / "dl_errors.log").read_text(encoding="utf-8") == ""


def test_download_generic_format_failure_does_not_fallback_to_thumbnail(
        tmp_path, monkeypatch):
    mod, _, _, out = _prepare_batch(
        tmp_path, ["https://www.youtube.com/watch?v=abcdefghijk"])
    cache = tmp_path / "cache"
    commands = []

    def fake_run(cmd, **kw):
        commands.append(list(cmd))
        return types.SimpleNamespace(
            returncode=1, stdout="",
            stderr="ERROR: [youtube] abcdefghijk: No video formats found")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc != 0
    assert len(commands) == 1
    row = payload["result"]["records"][0]
    assert row["status"] == "failed"
    assert row["media_kind"] is None
    assert row["image_fallback_status"] == "not-run"
    assert "No video formats found" in row["error"]


def test_download_existing_image_backfills_missing_metadata(tmp_path, monkeypatch):
    mod, _, _, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/deemostech/p/Abc123/"])
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "Abc123.jpg").write_bytes(b"jpeg")
    commands = []

    def fake_run(cmd, **kw):
        commands.append(list(cmd))
        if "--write-thumbnail" in cmd:
            info = {
                "id": "Abc123", "extractor_key": "Instagram",
                "webpage_url": "https://www.instagram.com/deemostech/p/Abc123/",
                "formats": [], "thumbnail": "https://cdn.invalid/image.jpg",
            }
            (cache / "Abc123.info.json").write_text(
                json.dumps(info), encoding="utf-8")
            return types.SimpleNamespace(returncode=0, stdout="metadata", stderr="")
        return types.SimpleNamespace(
            returncode=1, stdout="",
            stderr="ERROR: [Instagram] Abc123: There is no video in this post")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc == 0, payload
    assert len(commands) == 2
    row = payload["result"]["records"][0]
    assert row["status"] == "downloaded"
    assert row["media_kind"] == "image"
    assert row["image_fallback_status"] == "downloaded"
    assert row["meta_path"]


def test_download_metadata_copy_failure_is_explicit_row_failure(tmp_path, monkeypatch):
    mod, _, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"

    def fake_run(cmd, **kw):
        sid = cmd[1].rstrip('/').split('/')[-1]
        (cache / f"{sid}.info.json").write_text(
            json.dumps({"id": sid, "title": "t", "duration": 2}),
            encoding="utf-8")
        (cache / f"{sid}.mp4").write_bytes(b"video")
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    def deny_copy(src, dst):
        raise OSError("copy denied")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(shutil, "copy2", deny_copy)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5,
               socket_timeout=1, format="worst", dry_run=False)
    payload, rc = mod.cmd_download(args)
    assert rc != 0
    row = payload["result"]["records"][0]
    assert row["status"] == "failed"
    assert row["metadata_copy_error"] == "copy denied"


def test_download_resume_backfills_missing_selected_caption_payload(tmp_path, monkeypatch):
    mod, _, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"
    cache.mkdir()
    info = {
        "id": "Abc123", "extractor_key": "Instagram", "language": "pt",
        "webpage_url": "https://www.instagram.com/reel/Abc123/",
        "subtitles": {"pt": [{"ext": "vtt", "url": "https://captions.invalid/pt"}]},
        "automatic_captions": {},
    }
    _write_json(out / "meta" / "Abc123.info.json", info)
    _write_json(cache / "Abc123.info.json", info)
    (cache / "Abc123.mp4").write_bytes(b"video")
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        (cache / "Abc123.pt.vtt").write_text(
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nolá\n",
            encoding="utf-8")
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc == 0
    assert len(calls) == 1
    assert "--skip-download" in calls[0]
    assert "--write-subs" in calls[0]
    assert "--write-auto-subs" not in calls[0]
    lang_at = calls[0].index("--sub-langs") + 1
    assert calls[0][lang_at] == "pt"
    row = payload["result"]["records"][0]
    assert row["status"] == "downloaded"
    assert row["caption_backfill"] is True
    assert row["caption_status"] == "downloaded"


def test_download_failure_is_explicit_and_nonzero(tmp_path, monkeypatch):
    mod, _, _, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"

    def fake_run(cmd, **kw):
        return types.SimpleNamespace(returncode=1, stdout="", stderr="login required")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5,
               socket_timeout=1, format="worst", dry_run=False)
    payload, rc = mod.cmd_download(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "login required" in (out / "logs" / "Abc123.ytdlp.log").read_text(
        encoding="utf-8")
    assert "Abc123" in (out / "dl_errors.log").read_text(encoding="utf-8")
