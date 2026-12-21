"""OCR lane for media-osint (F3): deterministic OCR over full-resolution
frame re-extractions with per-tile timestamp provenance.

Design contract (dossier 4.2 ocr-lane): numeros citados tem fonte; sem
downscale corruption. Tiles inside contact sheets are 360px downscales -
dense numbers are illegible in them by construction. The lane therefore
re-extracts each manifest timestamp at NATIVE resolution and OCRs that,
never the tile. Provenance is the manifest timestamp itself, so a cited
number traces to video time, not to a sheet cell.

Engine: Windows.Media.Ocr via winrt (same engine cu_ocr.py measured at
~8ms steady-state per image). Graceful degradation is contractual: winrt
missing, no engine languages, or non-Windows all yield state "unknown"
with a named reason - never a crash, never empty results presented as
empty video.
"""
import asyncio
import json
import shutil
import subprocess
import tempfile
from pathlib import Path


def ocr_image(png_path):
    """Windows.Media.Ocr on one image file.

    Returns [{"text", "x", "y", "width", "height"}] in image pixel space,
    or None when the engine is unavailable (distinguished from an empty
    read, which is a valid empty list).
    """
    try:
        import winrt.windows.storage.streams  # noqa: F401
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage import StorageFile, FileAccessMode
        from winrt.windows.graphics.imaging import (
            BitmapDecoder, BitmapTransform)
        import winrt.windows.foundation.collections  # noqa: F401
    except Exception:
        return None

    async def _go():
        import os
        f = await StorageFile.get_file_from_path_async(
            os.path.abspath(png_path))
        s = await f.open_async(FileAccessMode.READ)
        try:
            dec = await BitmapDecoder.create_async(s)
            eng = OcrEngine.try_create_from_user_profile_languages()
            if eng is None:
                return None
            maxd = OcrEngine.max_image_dimension
            w, h = dec.oriented_pixel_width, dec.oriented_pixel_height
            if max(w, h) > maxd:
                scale = maxd / max(w, h)
                tr = BitmapTransform()
                tr.scaled_width = int(w * scale)
                tr.scaled_height = int(h * scale)
                bmp = await dec.get_software_bitmap_async(
                    dec.bitmap_pixel_format, dec.bitmap_alpha_mode, tr,
                    0, 0)
            else:
                bmp = await dec.get_software_bitmap_async()
            res = await eng.recognize_async(bmp)
            words = []
            for line in res.lines:
                for word in line.words:
                    r = word.bounding_rect
                    words.append({
                        "text": word.text,
                        "x": round(r.x, 1), "y": round(r.y, 1),
                        "width": round(r.width, 1),
                        "height": round(r.height, 1),
                    })
            return words
        finally:
            s.close()

    try:
        return asyncio.run(_go())
    except Exception:
        return None


def _extract_fullres(ffmpeg, media, t, out_path, timeout):
    """Native-resolution frame extraction at timestamp t (no scaling -
    the whole point of the second pass)."""
    cmd = [ffmpeg, "-hide_banner", "-v", "error", "-ss", f"{t:.3f}",
           "-i", str(media), "-frames:v", "1", "-y", str(out_path)]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return (proc.returncode == 0 and out_path.exists()
            and out_path.stat().st_size > 0)


def ocr_source(media, sid, out, timeout, max_tiles=None, ffmpeg=None):
    """OCR every manifest tile of one source at native resolution.

    Reads frames/<sid>.tiles.json (the adaptive manifest); without it the
    state is "unknown" - OCR without timestamp provenance is exactly the
    downscale-corruption failure this lane exists to prevent.
    Writes frames/<sid>.ocr.json and returns the payload dict.
    """
    out = Path(out)
    frames_dir = out / "frames"
    manifest_path = frames_dir / f"{sid}.tiles.json"
    base = {
        "id": sid, "engine": "windows.media.ocr", "state": "known",
        "tiles": [], "word_count": 0,
    }
    if not manifest_path.is_file():
        return {
            "id": sid, "engine": "unavailable", "state": "unknown",
            "reason": "no tiles manifest - run adaptive frames first; "
                      "OCR without timestamp provenance is refused",
            "tiles": [], "word_count": 0,
        }
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return {
            "id": sid, "engine": "unavailable", "state": "unknown",
            "reason": f"manifest unreadable: {exc}",
            "tiles": [], "word_count": 0,
        }
    probe = ocr_image_probe = None
    ffmpeg = ffmpeg or shutil.which("ffmpeg") or "ffmpeg"
    tiles = []
    for sheet in manifest.get("sheets", []):
        for tile in sheet.get("tiles", []):
            tiles.append(tile)
    if max_tiles is not None:
        tiles = tiles[:max_tiles]
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".ocr-{sid}-", dir=frames_dir))
    engine_available = None
    try:
        for idx, tile in enumerate(tiles):
            t = float(tile["t"])
            frame_path = tmp_dir / f"f{idx:04d}.png"
            entry = {"t": t, "words": [], "word_count": 0}
            if not _extract_fullres(ffmpeg, media, t, frame_path, timeout):
                entry["error"] = "full-res extraction failed"
                base["tiles"].append(entry)
                continue
            words = ocr_image(str(frame_path))
            if words is None:
                engine_available = False
                base["engine"] = "unavailable"
                base["state"] = "unknown"
                base["reason"] = ("winrt Windows.Media.Ocr unavailable on "
                                  "this host (non-Windows or missing "
                                  "runtime/language pack)")
                base["tiles"] = []
                base["word_count"] = 0
                return base
            engine_available = True
            entry["words"] = words
            entry["word_count"] = len(words)
            base["word_count"] += len(words)
            base["tiles"].append(entry)
    finally:
        for leftover in tmp_dir.glob("*"):
            try:
                leftover.unlink()
            except OSError:
                pass
        try:
            tmp_dir.rmdir()
        except OSError:
            pass
    report_path = frames_dir / f"{sid}.ocr.json"
    report_path.write_text(json.dumps(base, ensure_ascii=False, indent=2)
                           + "\n", encoding="utf-8")
    return base
