"""frame_one adaptive-sampling wiring tests (F2 integration)."""
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions" / "media-tools"))

from media_osint_helpers import _inventory_batch, _json, _load, _ns  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
need_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not on PATH")


def _make_video(path, seconds=9):
    import subprocess
    inputs = []
    colors = ["red", "green", "blue"]
    for color in colors:
        inputs += ["-f", "lavfi", "-i", f"color=c={color}:s=320x240:d=3:r=10"]
    subprocess.run([
        FFMPEG, "-hide_banner", "-v", "error", "-y", *inputs,
        "-filter_complex", "[0][1][2]concat=n=3:v=1[v]",
        "-map", "[v]", "-pix_fmt", "yuv420p", str(path),
    ], check=True, capture_output=True)


@need_ffmpeg
def test_cmd_frames_video_routes_to_adaptive(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path, duration=9)
    video = cache / "Abc123.mp4"
    _make_video(video)
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc == 0, payload
    payload, rc = mod.cmd_frames(_ns(
        out=str(out), media_cache=str(cache), timeout=60, max_pages=40,
        fixed_rate=False))
    assert rc == 0, payload
    row = payload["result"]["results"][0]
    assert row.get("adaptive") is True
    assert row["padding_tiles"] == 0
    assert row["tiles_emitted"] >= 3  # three distinct color segments survive
    assert row["sheets"], row
    manifest = Path(out) / "frames" / "Abc123.tiles.json"
    assert manifest.is_file()


@need_ffmpeg
def test_cmd_frames_fixed_rate_opt_out(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path, duration=9)
    video = cache / "Abc123.mp4"
    _make_video(video)
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc == 0, payload
    payload, rc = mod.cmd_frames(_ns(
        out=str(out), media_cache=str(cache), timeout=60, max_pages=40,
        fixed_rate=True))
    assert rc == 0, payload
    row = payload["result"]["results"][0]
    assert not row.get("adaptive"), "fixed-rate must keep legacy path"
    assert row["sheets"]


@need_ffmpeg
def test_cmd_frames_adaptive_idempotent_skip(tmp_path):
    mod = _load()
    out, cache = _inventory_batch(tmp_path, duration=9)
    video = cache / "Abc123.mp4"
    _make_video(video)
    payload, rc = mod.cmd_inventory(_ns(
        out=str(out), media_cache=str(cache), expect_count=None))
    assert rc == 0, payload
    args = _ns(out=str(out), media_cache=str(cache), timeout=60, max_pages=40,
               fixed_rate=False)
    payload, rc = mod.cmd_frames(args)
    assert rc == 0, payload
    first = json.loads((out / "frames" / "Abc123.tiles.json")
                       .read_text(encoding="utf-8"))
    payload2, rc2 = mod.cmd_frames(args)
    assert rc2 == 0, payload2
    row = payload2["result"]["results"][0]
    assert row.get("skipped_existing") is True, row
    second = json.loads((out / "frames" / "Abc123.tiles.json")
                        .read_text(encoding="utf-8"))
    assert first == second
