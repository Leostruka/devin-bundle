"""Visual sampler (F2) tests: scene-aware adaptive sampling, dedupe,
exact-fit zero-padding sheets, machine-readable timestamp manifest.

Dossier ADR-02 contract: scene-cut + uniform fallback + budget + manifest.
Invariants: tile count <= budget; padding never emitted; timestamps
machine-readable per tile.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions" / "media-tools"))

import media_osint_visual as mv  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
need_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not on PATH")


# ---------- pure function: exact_fit_grid ----------

def test_exact_fit_grid_never_pads():
    for n in range(1, 65):
        cols, rows = mv.exact_fit_grid(n)
        assert cols * rows == n, f"n={n}: {cols}x{rows} pads"
        assert cols >= 1 and rows >= 1


def test_exact_fit_grid_prefers_four_wide():
    assert mv.exact_fit_grid(16) == (4, 4)
    assert mv.exact_fit_grid(12) == (4, 3)
    assert mv.exact_fit_grid(8) == (4, 2)
    assert mv.exact_fit_grid(4) == (4, 1)


def test_exact_fit_grid_prime_exactness():
    cols, rows = mv.exact_fit_grid(7)
    assert cols * rows == 7
    cols, rows = mv.exact_fit_grid(13)
    assert cols * rows == 13


# ---------- pure function: select_timestamps ----------

def test_select_prioritizes_scene_cuts_over_uniform():
    cuts = [{"t": 3.0, "score": 0.9}, {"t": 6.0, "score": 0.8}]
    out = mv.select_timestamps(cuts, duration=12.0, budget=4, min_gap=1.0)
    assert 3.0 in out and 6.0 in out
    assert len(out) == 4  # budget filled with uniform fallback


def test_select_respects_budget_with_many_cuts():
    cuts = [{"t": float(i), "score": 0.5 + (i % 3) * 0.1} for i in range(1, 40)]
    out = mv.select_timestamps(cuts, duration=40.0, budget=10, min_gap=1.0)
    assert len(out) <= 10
    assert out == sorted(out)


def test_select_prefers_stronger_cuts_when_over_budget():
    cuts = ([{"t": 2.0, "score": 0.95}] +
            [{"t": 5.0 + i * 0.4, "score": 0.31} for i in range(20)])
    out = mv.select_timestamps(cuts, duration=20.0, budget=3, min_gap=1.0)
    assert 2.0 in out  # strongest cut survives even though crowded region exists


def test_select_enforces_min_gap():
    cuts = [{"t": 5.0, "score": 0.9}, {"t": 5.5, "score": 0.85},
            {"t": 5.9, "score": 0.8}]
    out = mv.select_timestamps(cuts, duration=20.0, budget=10, min_gap=1.0)
    picked = [t for t in out if t in (5.0, 5.5, 5.9)]
    assert len(picked) <= 2  # cluster collapses to spaced picks


def test_select_uniform_when_no_cuts():
    out = mv.select_timestamps([], duration=48.0, budget=16, min_gap=1.0)
    assert len(out) == 16
    gaps = [b - a for a, b in zip(out, out[1:])]
    assert max(gaps) - min(gaps) < 0.6  # roughly even spread
    assert all(0.0 < t < 48.0 for t in out)


def test_select_clamps_inside_duration():
    cuts = [{"t": 0.0, "score": 0.9}, {"t": 10.0, "score": 0.9}]
    out = mv.select_timestamps(cuts, duration=10.0, budget=4, min_gap=1.0)
    assert all(0.0 < t < 10.0 for t in out)


# ---------- pure function: dedupe ----------

def _tile(hashbits):
    return {"ahash": hashbits}


def test_dedupe_collapses_consecutive_identical():
    tiles = [_tile(0b1111)] * 10
    kept, dropped = mv.dedupe_tiles(tiles, threshold=2)
    assert len(kept) == 1 and dropped == 9


def test_dedupe_drops_nonconsecutive_exact_repeats():
    # pixel-identical recurrence adds no visual evidence regardless of
    # position; only the first occurrence is kept (measured: residual
    # within-sheet dup pairs were non-consecutive exact repeats)
    a, b = _tile(0), _tile(0xFFFF)  # maximally different
    tiles = [a, b, a, b]
    kept, dropped = mv.dedupe_tiles(tiles, threshold=2)
    assert len(kept) == 2 and dropped == 2


def test_dedupe_keeps_nonconsecutive_distinct_content():
    a = _tile(0)
    b = _tile(0xFFFF)
    c = _tile(0x0F0F)  # different from both beyond any threshold<=2
    tiles = [a, b, c]
    kept, dropped = mv.dedupe_tiles(tiles, threshold=2)
    assert len(kept) == 3 and dropped == 0


def test_dedupe_threshold_hamming():
    base = 0b10101010
    near = base ^ 0b11  # hamming 2 -> duplicate at threshold 2
    far = base ^ 0b111  # hamming 3 -> distinct
    kept, dropped = mv.dedupe_tiles([_tile(base), _tile(near)], threshold=2)
    assert len(kept) == 1
    kept, dropped = mv.dedupe_tiles([_tile(base), _tile(far)], threshold=2)
    assert len(kept) == 2


# ---------- real-video integration ----------

def _make_static_video(path, seconds=12):
    subprocess.run([
        FFMPEG, "-hide_banner", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=c=red:s=320x240:d={seconds}:r=10",
        "-pix_fmt", "yuv420p", str(path),
    ], check=True, capture_output=True)


def _make_cut_video(path):
    """Four solid-color 3s segments: hard cuts at t=3, 6, 9."""
    inputs = []
    for color in ("red", "green", "blue", "yellow"):
        inputs += ["-f", "lavfi", "-i", f"color=c={color}:s=320x240:d=3:r=10"]
    subprocess.run([
        FFMPEG, "-hide_banner", "-v", "error", "-y", *inputs,
        "-filter_complex", "[0][1][2][3]concat=n=4:v=1[v]",
        "-map", "[v]", "-pix_fmt", "yuv420p", str(path),
    ], check=True, capture_output=True)


@need_ffmpeg
def test_scene_detection_finds_hard_cuts(tmp_path):
    video = tmp_path / "cuts.mp4"
    _make_cut_video(video)
    cuts = mv.detect_scene_cuts(str(video), duration=12.0, timeout=60)
    times = [c["t"] for c in cuts]
    assert len(times) >= 3, f"expected >=3 cuts, got {times}"
    for expected in (3.0, 6.0, 9.0):
        assert any(abs(t - expected) < 0.8 for t in times), \
            f"cut near {expected}s missing from {times}"


@need_ffmpeg
def test_static_video_collapses_to_minimal_tiles(tmp_path):
    video = tmp_path / "static.mp4"
    _make_static_video(video)
    result = mv.sample_video(str(video), "Static1", tmp_path / "out",
                             duration=12.0, timeout=60)
    assert result["tiles_emitted"] <= 3, result
    assert result["tiles_deduped"] > 0
    assert result["padding_tiles"] == 0
    manifest = json.loads((tmp_path / "out" / "frames" / "Static1.tiles.json")
                          .read_text(encoding="utf-8"))
    assert manifest["sheets"], "manifest must name sheets"
    for sheet in manifest["sheets"]:
        assert sheet["cols"] * sheet["rows"] == len(sheet["tiles"])
        for tile in sheet["tiles"]:
            assert 0.0 < tile["t"] < 12.0


@need_ffmpeg
def test_cut_video_samples_near_cuts_with_zero_padding(tmp_path):
    video = tmp_path / "cuts.mp4"
    _make_cut_video(video)
    result = mv.sample_video(str(video), "Cuts1", tmp_path / "out",
                             duration=12.0, timeout=60)
    assert result["padding_tiles"] == 0
    manifest = json.loads((tmp_path / "out" / "frames" / "Cuts1.tiles.json")
                          .read_text(encoding="utf-8"))
    times = sorted(t["t"] for s in manifest["sheets"] for t in s["tiles"])
    # distinct content per segment survives dedupe: at least 4 distinct tiles
    assert result["tiles_emitted"] >= 4, result
    # some tile lands near each hard cut
    for expected in (3.0, 6.0, 9.0):
        assert any(abs(t - expected) < 1.2 for t in times), \
            f"no tile near cut {expected}s in {times}"


@need_ffmpeg
def test_budget_caps_tiles(tmp_path):
    video = tmp_path / "static.mp4"
    _make_static_video(video, seconds=12)
    result = mv.sample_video(str(video), "Cap1", tmp_path / "out",
                             duration=12.0, timeout=60, budget=5)
    assert result["tiles_emitted"] <= 5


@need_ffmpeg
def test_sheet_files_exist_and_are_valid_images(tmp_path):
    video = tmp_path / "cuts.mp4"
    _make_cut_video(video)
    mv.sample_video(str(video), "Files1", tmp_path / "out",
                    duration=12.0, timeout=60)
    sheets = sorted((tmp_path / "out" / "frames").glob("Files1_*.jpg"))
    assert sheets, "no sheets emitted"
    from PIL import Image
    for sheet in sheets:
        with Image.open(sheet) as img:
            img.verify()
