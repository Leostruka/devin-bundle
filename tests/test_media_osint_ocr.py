"""OCR lane (F3) tests: deterministic OCR with full-res timestamp provenance.

Dossier contract: numeros citados tem fonte OCR; sem downscale corruption.
The lane re-extracts frames at native resolution using the adaptive
manifest timestamps, so dense text is never read from a 360px tile.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions" / "media-tools"))

import media_osint_ocr as mo  # noqa: E402
from media_osint_visual import sample_video  # noqa: E402


def _winrt_available():
    try:
        from winrt.windows.media.ocr import OcrEngine  # noqa: F401
        return True
    except Exception:
        return False


need_winrt = pytest.mark.skipif(not _winrt_available(), reason="winrt OCR unavailable")
import shutil
need_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not on PATH")


def _render_text_image(path, lines, size=(640, 360)):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(img)
    y = 20
    for line in lines:
        draw.text((20, y), line, fill=(0, 0, 0))
        y += 40
    img.save(path)


# ---------- engine wrapper ----------

@need_winrt
def test_ocr_image_reads_rendered_digits(tmp_path):
    png = tmp_path / "text.png"
    _render_text_image(png, ["Price 12345 credits", "version 3.7 released"])
    words = mo.ocr_image(str(png))
    assert words is not None, "engine unavailable but winrt importable"
    text = " ".join(w["text"] for w in words)
    assert "12345" in text, text
    assert any(w["text"] == "12345" for w in words)


@need_winrt
def test_ocr_words_carry_bounding_boxes(tmp_path):
    png = tmp_path / "text.png"
    _render_text_image(png, ["alpha beta gamma"])
    words = mo.ocr_image(str(png))
    assert words
    for word in words:
        assert word["width"] > 0 and word["height"] > 0
        assert word["x"] >= 0 and word["y"] >= 0


def test_ocr_image_graceful_when_engine_missing(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "winrt", None)
    monkeypatch.setitem(sys.modules, "winrt.windows", None)
    monkeypatch.setitem(sys.modules, "winrt.windows.media", None)
    monkeypatch.setitem(sys.modules, "winrt.windows.media.ocr", None)
    png = tmp_path / "text.png"
    _render_text_image(png, ["anything"])
    # with winrt blocked the lane must return None, never crash
    import importlib
    importlib.reload(mo)
    try:
        result = mo.ocr_image(str(png))
    finally:
        importlib.reload(mo)
    assert result is None


# ---------- full-res second pass integration ----------

def _make_text_video(path):
    """Video whose frames carry large rendered digits: solid background
    with a big number drawn per segment."""
    from PIL import Image, ImageDraw
    import subprocess
    ffmpeg = shutil.which("ffmpeg")
    segs = []
    for idx, color in enumerate(("red", "green", "blue")):
        frame = path.parent / f"seg{idx}.png"
        img = Image.new("RGB", (640, 360), {"red": (200, 30, 30),
                                            "green": (30, 140, 30),
                                            "blue": (30, 30, 200)}[color])
        draw = ImageDraw.Draw(img)
        draw.rectangle([40, 40, 600, 320], fill=(255, 255, 255))
        draw.text((60, 60), f"SEGMENT {idx} VALUE {1000 + idx}", fill=(0, 0, 0))
        draw.text((60, 120), f"total {2000 + idx} units", fill=(0, 0, 0))
        img.save(frame)
        segs.append(frame)
    inputs = []
    for seg in segs:
        inputs += ["-loop", "1", "-t", "3", "-i", str(seg)]
    subprocess.run([
        ffmpeg, "-hide_banner", "-v", "error", "-y", *inputs,
        "-filter_complex", "[0][1][2]concat=n=3:v=1[v]",
        "-map", "[v]", "-pix_fmt", "yuv420p", str(path),
    ], check=True, capture_output=True)


@need_winrt
@need_ffmpeg
def test_ocr_stage_full_res_not_tile_downscale(tmp_path):
    video = tmp_path / "textvid.mp4"
    _make_text_video(video)
    out = tmp_path / "out"
    result = sample_video(str(video), "OcrT1", out, duration=9.0, timeout=60)
    assert result["tiles_emitted"] >= 1
    payload = mo.ocr_source(str(video), "OcrT1", out, timeout=60)
    assert payload["state"] == "known", payload
    text = json.dumps(payload)
    # digits must be legible: full-res extraction, not the 360px tile
    assert "1000" in text or "1001" in text or "1002" in text, text[:300]
    # provenance: every OCR result carries its manifest timestamp
    for entry in payload["tiles"]:
        assert 0.0 < entry["t"] < 9.0


@need_winrt
@need_ffmpeg
def test_ocr_stage_writes_machine_readable_report(tmp_path):
    video = tmp_path / "textvid.mp4"
    _make_text_video(video)
    out = tmp_path / "out"
    sample_video(str(video), "OcrR1", out, duration=9.0, timeout=60)
    payload = mo.ocr_source(str(video), "OcrR1", out, timeout=60)
    report = out / "frames" / "OcrR1.ocr.json"
    assert report.is_file(), "ocr report not written"
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["id"] == "OcrR1"
    assert data["engine"] in ("windows.media.ocr", "unavailable")


def test_ocr_state_unknown_without_manifest(tmp_path):
    out = tmp_path / "out"
    (out / "frames").mkdir(parents=True)
    payload = mo.ocr_source("nonexistent.mp4", "NoMan1", out, timeout=10)
    assert payload["state"] == "unknown"
    assert payload.get("reason")
