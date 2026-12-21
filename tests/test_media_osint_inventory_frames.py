"""Inventory and contact-sheet regression tests for media-osint."""
import importlib
import json
import shutil
import subprocess
import types
from pathlib import Path

import pytest

from media_osint_helpers import (
    _inventory_batch, _json, _load, _ns, _prepare_batch, _write_json,
)


def test_inventory_scans_media_and_writes_utf8(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc == 0
    inv = _json(out / "inventory.json")
    assert inv["count"] == 1
    assert inv["rows"][0]["video_exists"] is True
    assert inv["rows"][0]["size_bytes"] == 5


def test_inventory_classifies_image_only_media_as_visual_evidence(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(
        tmp_path, media_suffix=".jpg", media_bytes=b"jpeg", duration=None)
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc == 0, payload
    inv = _json(out / "inventory.json")
    row = inv["rows"][0]
    assert row["video_exists"] is False
    assert row["media_exists"] is True
    assert row["media_kind"] == "image"
    assert row["size_bytes"] == 4
    assert row["media_path"].endswith("Abc123.jpg")
    assert inv["video_count"] == 0
    assert inv["image_count"] == 1
    assert inv["media_count"] == 1


def test_frames_image_media_uses_single_still_sheet(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(
        tmp_path, media_suffix=".jpg", media_bytes=b"jpeg", duration=None)
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc == 0, payload
    commands = []

    def fake_run(cmd, **kw):
        commands.append(list(cmd))
        Path(cmd[-1]).write_bytes(b"sheet")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_frames(_ns(
        out=str(out), media_cache=str(cache), timeout=5, max_pages=40))
    assert rc == 0, payload
    row = payload["result"]["results"][0]
    assert row["media_kind"] == "image"
    assert row["duration_not_applicable"] is True
    assert row["duration_unknown"] is False
    assert row["visual_empty"] is False
    assert row["pages"] == 1
    assert row["sheets"] == ["frames/Abc123_01.jpg"]
    assert len(commands) == 1
    command = commands[0]
    assert "-ss" not in command
    assert "fps=1/3,scale=360:-1,tile=4x4" not in command
    assert "scale=360:-1" in command


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg unavailable")
def test_frames_image_media_integration_writes_nonempty_sheet(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(
        tmp_path, media_suffix=".jpg", media_bytes=b"placeholder",
        duration=None)
    image = cache / "Abc123.jpg"
    proc = subprocess.run([
        shutil.which("ffmpeg"), "-hide_banner", "-v", "error",
        "-f", "lavfi", "-i", "color=c=red:s=32x32",
        "-frames:v", "1", "-update", "1", "-y", str(image),
    ], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, proc.stderr
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc == 0, payload
    payload, rc = mod.cmd_frames(_ns(
        out=str(out), media_cache=str(cache), timeout=5, max_pages=40))
    assert rc == 0, payload
    row = payload["result"]["results"][0]
    assert row["sheets"] == ["frames/Abc123_01.jpg"]
    assert row["errors"] == []
    sheet = out / "frames" / "Abc123_01.jpg"
    assert sheet.is_file() and sheet.stat().st_size > 0


def test_inventory_prefers_video_when_image_thumbnail_also_exists(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (cache / "Abc123.jpg").write_bytes(b"thumbnail")
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc == 0, payload
    row = payload["result"]["rows"][0]
    assert row["media_kind"] == "video"
    assert row["media_path"].endswith("Abc123.mp4")


def test_inventory_missing_media_fails_loud(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (cache / "Abc123.mp4").unlink()
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False


def test_inventory_zero_byte_media_is_not_acquired(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (cache / "Abc123.mp4").write_bytes(b"")
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    row = payload["result"]["rows"][0]
    assert row["video_exists"] is False
    assert row["size_bytes"] == 0


def test_inventory_scopes_shared_cache_to_source_map_download_ids(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    _write_json(cache / "Other999.info.json", {
        "id": "Other999", "title": "other", "duration": 10})
    (cache / "Other999.mp4").write_bytes(b"other")
    _write_json(out / "source_map.json", {
        "ok": True,
        "rows": [{"id": "Abc123", "download": True}],
        "errors": []})
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc == 0
    assert payload["result"]["count"] == 1
    assert [row["id"] for row in payload["result"]["rows"]] == ["Abc123"]


def test_reuse_only_batch_mechanical_stages_are_explicit_noops(tmp_path):
    mod = _load()
    out = tmp_path / "out"
    cache = tmp_path / "cache"
    out.mkdir()
    _write_json(out / "source_map.json", {
        "ok": True,
        "rows": [{"id": "Prior123", "download": False,
                  "duplicate_input": False, "prior_cards": ["old/cards/Prior123.md"]}],
        "errors": []})
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(invargs)
    assert rc == 0
    assert payload["result"]["count"] == 0
    assert payload["result"]["noop_reason"] == "no-download-needed"
    frame_args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(frame_args)
    assert rc == 0
    assert payload["result"]["noop_reason"] == "no-download-needed"
    asr_args = _ns(out=str(out), media_cache=str(cache), model="small",
                   workers=1, timeout=5, transcriber=None)
    payload, rc = mod.cmd_asr(asr_args)
    assert rc == 0
    assert payload["result"]["noop_reason"] == "no-download-needed"


def test_inventory_malformed_info_json_is_explicit_failure(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (cache / "Abc123.info.json").write_text("{bad", encoding="utf-8")
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False
    assert payload["result"]["metadata_error_count"] == 1
    assert "invalid json" in payload["result"]["rows"][0]["metadata_error"]


def test_inventory_refreshes_stale_copied_metadata(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    stale = out / "meta" / "Abc123.info.json"
    stale.write_text(json.dumps({"id": "Abc123", "title": "stale"}), encoding="utf-8")
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc == 0
    copied = _json(stale)
    assert copied["title"] == "t"
    assert copied["description"] == "English video about the harness"


def test_inventory_metadata_copy_failure_is_explicit(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)

    def deny_copy(src, dst):
        raise OSError("copy denied")

    monkeypatch.setattr(shutil, "copy2", deny_copy)
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    row = payload["result"]["rows"][0]
    assert row["metadata_copy_error"] == "copy denied"
    assert payload["result"]["metadata_copy_error_count"] == 1


def test_sheet_name_trailing_underscore_is_exact():
    mod = _load()
    assert mod.sheet_name("DgweM0sib8_", 1) == "DgweM0sib8__01.jpg"
    assert mod.sheet_name("normal", 12) == "normal_12.jpg"


def test_write_json_crash_preserves_previous_valid_artifact(tmp_path, monkeypatch):
    _load()
    common = importlib.import_module("media_osint_common")
    target = tmp_path / "artifact.json"
    original_text = json.dumps({"ok": True, "version": 1})
    target.write_text(original_text, encoding="utf-8")
    original_write_text = Path.write_text

    def crashing_write_text(self, data, *args, **kwargs):
        if self == target or self.name.endswith(".tmp"):
            original_write_text(self, '{"ok":', encoding="utf-8")
            raise OSError("simulated write crash")
        return original_write_text(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", crashing_write_text)
    with pytest.raises(OSError, match="simulated write crash"):
        common.write_json(target, {"ok": True, "version": 2})
    monkeypatch.undo()
    assert target.read_text(encoding="utf-8") == original_text


def test_frames_writes_report_and_validates_postcondition(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path, sid="DgweM0sib8_")
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        target = Path(cmd[-1])
        target.write_bytes(b"jpg")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5, fixed_rate=True)
    payload, rc = mod.cmd_frames(args)
    assert rc == 0
    report = _json(out / "frames-report.json")
    assert report["results"][0]["sheets"] == ["frames/DgweM0sib8__01.jpg"]
    assert (out / "frames" / "DgweM0sib8__01.jpg").stat().st_size > 0


def test_frames_directory_error_is_row_failure(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    frames_dir = out / "frames"
    original_mkdir = Path.mkdir

    def deny_mkdir(self, *args, **kwargs):
        if self == frames_dir:
            raise OSError("mkdir denied")
        return original_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", deny_mkdir)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(args)
    assert rc != 0
    row = payload["result"]["results"][0]
    assert row["errors"][0]["error"] == "mkdir denied"


def test_frames_zero_byte_output_is_error_and_removed(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        Path(cmd[-1]).write_bytes(b"")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(args)
    assert rc != 0
    assert not (out / "frames" / "Abc123_01.jpg").exists()
    assert payload["ok"] is False


def test_frames_failed_ffmpeg_removes_partial_output(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)

    def fake_run(cmd, **kw):
        Path(cmd[-1]).write_bytes(b"partial")
        return types.SimpleNamespace(returncode=1, stdout="", stderr="encode failed")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5, fixed_rate=True)
    payload, rc = mod.cmd_frames(args)
    assert rc != 0
    assert not (out / "frames" / "Abc123_01.jpg").exists()
    assert payload["result"]["results"][0]["errors"][0]["rc"] == 1


def test_frames_zero_duration_is_explicit_visual_empty(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = 0
    _write_json(cache / "Abc123.info.json", info)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(args)
    assert rc == 0
    assert called == []
    row = payload["result"]["results"][0]
    assert row["visual_empty"] is True
    assert row["pages"] == 0
    assert payload["result"]["sheet_count"] == 0


def test_frames_negative_duration_is_explicit_invalid_media(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = -1
    _write_json(cache / "Abc123.info.json", info)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(args)
    assert rc != 0
    assert called == []
    row = payload["result"]["results"][0]
    assert row["invalid_duration"] is True
    assert row["pages"] == 0


def test_nonpositive_timeouts_are_rejected(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    args = _ns(out=str(out), media_cache=str(cache), model="small",
               workers=1, timeout=0, transcriber=None)
    payload, rc = mod.cmd_asr(args)
    assert rc != 0
    assert payload["status"] == "rejected"
    assert "timeout" in payload["error"]
    frame_args = _ns(out=str(out), media_cache=str(cache), timeout=-1)
    payload, rc = mod.cmd_frames(frame_args)
    assert rc != 0
    assert payload["status"] == "rejected"


def test_frames_nan_duration_is_explicit_invalid_media(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = float("nan")
    _write_json(cache / "Abc123.info.json", info)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(args)
    assert rc != 0
    assert called == []
    row = payload["result"]["results"][0]
    assert row["invalid_duration"] is True


def test_frames_infinite_duration_is_explicit_invalid_media(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = float("inf")
    _write_json(cache / "Abc123.info.json", info)
    invargs = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    mod.cmd_inventory(invargs)
    called = []

    def fake_run(cmd, **kw):
        called.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    args = _ns(out=str(out), media_cache=str(cache), timeout=5)
    payload, rc = mod.cmd_frames(args)
    assert rc != 0
    assert called == []
    row = payload["result"]["results"][0]
    assert row["invalid_duration"] is True


def test_inventory_missing_source_map_fails_closed_instead_of_scanning_cache(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (out / "source_map.json").unlink()
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False
    assert payload["status"] == "missing"
    assert not (out / "inventory.json").exists()


def test_inventory_malformed_source_map_fails_closed_instead_of_scanning_cache(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (out / "source_map.json").write_text("{bad", encoding="utf-8")
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "invalid json" in payload["error"]
    assert not (out / "inventory.json").exists()


def test_inventory_wrong_shape_source_map_fails_closed(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    (out / "source_map.json").write_text("[]", encoding="utf-8")
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "rows array" in payload["error"]
    assert not (out / "inventory.json").exists()


def test_inventory_invalid_source_map_row_id_fails_closed(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    source_map = _json(out / "source_map.json")
    source_map["rows"][0]["id"] = "../evil"
    _write_json(out / "source_map.json", source_map)
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "invalid media id" in payload["error"]
    assert not (out / "inventory.json").exists()


def test_inventory_empty_source_map_rows_fail_closed(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    source_map = _json(out / "source_map.json")
    source_map["rows"] = []
    _write_json(out / "source_map.json", source_map)
    args = _ns(out=str(out), media_cache=str(cache), expect_count=None)
    payload, rc = mod.cmd_inventory(args)
    assert rc != 0
    assert payload["ok"] is False
    assert "empty" in payload["error"]
    assert not (out / "inventory.json").exists()


def test_frames_caps_huge_finite_duration_at_documented_default(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = 1_000_000
    _write_json(cache / "Abc123.info.json", info)
    mod.cmd_inventory(_ns(out=str(out), media_cache=str(cache), expect_count=None))
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"jpg")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_frames(_ns(out=str(out), media_cache=str(cache), timeout=5, fixed_rate=True))
    assert rc == 0
    assert len(calls) == 40
    row = payload["result"]["results"][0]
    assert row["pages"] == 40
    assert row["pages_uncapped"] > 40
    assert row["pages_capped"] is True
    assert row["max_pages"] == 40


def test_frames_max_pages_cli_override_controls_fanout(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = 1_000_000
    _write_json(cache / "Abc123.info.json", info)
    mod.cmd_inventory(_ns(out=str(out), media_cache=str(cache), expect_count=None))
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"jpg")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_frames(_ns(
        out=str(out), media_cache=str(cache), timeout=5, max_pages=2, fixed_rate=True))
    assert rc == 0
    assert len(calls) == 2
    assert payload["result"]["results"][0]["max_pages"] == 2


def test_frames_fractional_terminal_page_does_not_probe_past_last_full_sheet(tmp_path, monkeypatch):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    info = _json(cache / "Abc123.info.json")
    info["duration"] = 480.862
    _write_json(cache / "Abc123.info.json", info)
    mod.cmd_inventory(_ns(out=str(out), media_cache=str(cache), expect_count=None))
    offsets = []

    def fake_run(cmd, **kw):
        offsets.append(float(cmd[cmd.index("-ss") + 1]))
        Path(cmd[-1]).write_bytes(b"jpg")
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    payload, rc = mod.cmd_frames(_ns(out=str(out), media_cache=str(cache), timeout=5, fixed_rate=True))
    assert rc == 0
    row = payload["result"]["results"][0]
    assert row["pages"] == 10
    assert row["pages_uncapped"] == 10
    assert max(offsets) == 432.0


def test_frames_rejects_nonpositive_max_pages(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    mod.cmd_inventory(_ns(out=str(out), media_cache=str(cache), expect_count=None))
    payload, rc = mod.cmd_frames(_ns(
        out=str(out), media_cache=str(cache), timeout=5, max_pages=0))
    assert rc != 0
    assert payload["status"] == "rejected"
    assert "max-pages" in payload["error"]


def test_prepare_rejects_cross_platform_raw_id_collision(tmp_path):
    urls = [
        "https://youtu.be/abcdefghijk",
        "https://www.instagram.com/reel/abcdefghijk/",
    ]
    _, payload, rc, _ = _prepare_batch(tmp_path, urls)
    assert rc != 0
    assert payload["status"] == "rejected"
    assert any("cross-platform id collision" in row["reason"]
               for row in payload["result"]["errors"])
    assert payload["result"]["download_count"] == 0


def test_prior_card_reuse_requires_matching_platform_evidence(tmp_path):
    research = tmp_path / "research"
    prior = research / "media-osint-old" / "cards"
    prior.mkdir(parents=True)
    (prior / "abcdefghijk.md").write_text(
        "# prior\nURL: https://youtu.be/abcdefghijk\n", encoding="utf-8")
    mod, payload, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/abcdefghijk/"])
    assert rc == 0
    row = payload["result"]["rows"][0]
    assert row["prior_cards"] == []
    assert row["download"] is True


def test_download_refuses_existing_metadata_from_other_platform(tmp_path, monkeypatch):
    mod, _, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"
    cache.mkdir()
    (out / "meta").mkdir()
    _write_json(out / "meta" / "Abc123.info.json", {
        "id": "Abc123", "extractor_key": "Youtube",
        "webpage_url": "https://youtu.be/Abc123"})
    (cache / "Abc123.mp4").write_bytes(b"video")
    called = []

    def forbidden_run(cmd, **kw):
        called.append(cmd)
        raise AssertionError("must not download over a cross-platform cache collision")

    monkeypatch.setattr(subprocess, "run", forbidden_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc != 0
    assert called == []
    row = payload["result"]["records"][0]
    assert row["status"] == "failed"
    assert "platform mismatch" in row["error"]


def test_download_refuses_cache_only_other_platform_collision(tmp_path, monkeypatch):
    mod, _, rc, out = _prepare_batch(
        tmp_path, ["https://www.instagram.com/reel/Abc123/"])
    cache = tmp_path / "cache"
    cache.mkdir()
    _write_json(cache / "Abc123.info.json", {
        "id": "Abc123", "extractor_key": "Youtube",
        "webpage_url": "https://youtu.be/Abc123"})
    (cache / "Abc123.mp4").write_bytes(b"video")
    called = []

    def forbidden_run(cmd, **kw):
        called.append(cmd)
        raise AssertionError("must not overwrite a cache-only platform collision")

    monkeypatch.setattr(subprocess, "run", forbidden_run)
    payload, rc = mod.cmd_download(_ns(
        out=str(out), media_cache=str(cache), timeout=5, socket_timeout=1,
        format="worst", dry_run=False))
    assert rc != 0
    assert called == []
    assert "platform mismatch" in payload["result"]["records"][0]["error"]


def test_inventory_platform_mismatch_is_explicit_failure(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path)
    _write_json(out / "source_map.json", {
        "ok": True,
        "rows": [{"id": "Abc123", "platform": "instagram", "download": True}],
        "errors": []})
    info = _json(cache / "Abc123.info.json")
    info["extractor_key"] = "Youtube"
    _write_json(cache / "Abc123.info.json", info)
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc != 0
    row = payload["result"]["rows"][0]
    assert row["platform_mismatch"] is True
    assert payload["result"]["platform_mismatch_count"] == 1
