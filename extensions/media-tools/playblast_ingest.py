"""playblast_ingest — validate a Blender playblast (MP4 + camera.json) and
emit a local handoff job descriptor for camera-preserving repaint
pipelines (Seedance/Katana-class). Stdlib only; no external calls.

Usage:
    playblast_ingest.py <playblast.mp4> [--camera camera.json]
                        [--out handoff.json] [--beats-per-second 1]
    playblast_ingest.py --verify-lock handoff.json
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from fractions import Fraction

from media_envelope import _stamp, _dumps


DESC_VERSION = 1
FPS_TOL = 0.5
FRAME_TOL = 2
RES_TOL = 4
MAX_META_BYTES = 64 * 1024 * 1024
MAX_FRAMES = 200000
BPS_RANGE = (0.05, 60.0)


def file_sha256(path):
    """Streaming SHA256 for artifact integrity locks."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _lock_entry(path):
    return {"sha256": file_sha256(path), "bytes": os.path.getsize(path)}


def find_ffprobe():
    exe = os.environ.get("FFPROBE_EXE")
    if exe and os.path.isfile(exe):
        return exe
    return shutil.which("ffprobe")


def find_ffmpeg():
    exe = os.environ.get("FFMPEG_EXE")
    if exe and os.path.isfile(exe):
        return exe
    return shutil.which("ffmpeg")


def _luma_frame_stats(buf):
    """Mean/variance plus extreme ratios for one 64x64 RGB24 frame."""
    total = 0
    total_sq = 0
    black = 0
    white = 0
    count = 0
    for i in range(0, len(buf) - 2, 3):
        lum = (299 * buf[i] + 587 * buf[i + 1] + 114 * buf[i + 2]) // 1000
        total += lum
        total_sq += lum * lum
        black += lum < 5
        white += lum > 250
        count += 1
    if not count:
        return {"mean": 0.0, "variance": 0.0, "black_ratio": 1.0,
                "white_ratio": 0.0}
    mean = total / count
    variance = max(0.0, total_sq / count - mean * mean)
    return {"mean": mean, "variance": variance,
            "black_ratio": black / count, "white_ratio": white / count}


def sample_exposure(mp4, duration, samples=5, ffmpeg=None):
    """Decode downscaled frames and classify blank/exposure failure modes.

    ffmpeg is optional for callers of the validator: absence is reported as
    unavailable rather than making ingest fail. A present ffmpeg that cannot
    decode the video is an error because the playblast cannot be inspected.
    """
    if not os.path.isfile(mp4):
        return {"status": "unavailable", "reason": "mp4 missing"}
    exe = ffmpeg or find_ffmpeg()
    if not exe:
        return {"status": "unavailable", "reason": "ffmpeg missing"}
    if (not _finite(duration) or duration <= 0
            or not isinstance(samples, int) or isinstance(samples, bool)
            or samples < 1 or samples > 32):
        return {"status": "error", "reason": "invalid duration or sample count"}
    sample_fps = max(0.1, min(30.0, samples / duration))
    vf = "fps=%.6g,scale=64:64" % sample_fps
    argv = [exe, "-v", "error", "-i", mp4, "-map", "0:v:0",
            "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "reason": str(exc)}
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()[:240]
        return {"status": "error", "reason": detail or "ffmpeg decode failed"}
    frame_size = 64 * 64 * 3
    count = len(proc.stdout) // frame_size
    if count < 1:
        return {"status": "error", "reason": "ffmpeg decoded no frames"}
    frames = []
    for index in range(count):
        start = index * frame_size
        frames.append(_luma_frame_stats(
            proc.stdout[start:start + frame_size]))
    mean_luma = sum(f["mean"] for f in frames) / len(frames)
    max_variance = max(f["variance"] for f in frames)
    all_black = all(f["mean"] <= 5 and f["variance"] <= 4 for f in frames)
    all_white = all(f["mean"] >= 250 and f["variance"] <= 4 for f in frames)
    status = "ok"
    blank_kind = None
    if all_black:
        status, blank_kind = "blank", "black"
    elif all_white:
        status, blank_kind = "blank", "white"
    report = {"status": status,
              "sample_count": len(frames),
              "mean_luma": round(mean_luma, 3),
              "max_frame_variance": round(max_variance, 3),
              "max_black_ratio": round(max(f["black_ratio"] for f in frames), 4),
              "max_white_ratio": round(max(f["white_ratio"] for f in frames), 4)}
    if blank_kind:
        report["blank_kind"] = blank_kind
    return report


def write_contact_sheet(mp4, out, duration, samples=5, ffmpeg=None):
    """Write a small PNG contact sheet without overwriting existing output.

    ffmpeg absence is non-fatal for callers and reported as unavailable. If
    ffmpeg exists but cannot produce a non-empty PNG, the report is an error.
    """
    if os.path.exists(out):
        return {"status": "error",
                "reason": f"refusing to overwrite {out}"}
    if not os.path.isfile(mp4):
        return {"status": "unavailable", "reason": "mp4 missing"}
    exe = ffmpeg or find_ffmpeg()
    if not exe:
        return {"status": "unavailable", "reason": "ffmpeg missing"}
    if (not _finite(duration) or duration <= 0
            or not isinstance(samples, int) or isinstance(samples, bool)
            or samples < 1 or samples > 32):
        return {"status": "error", "reason": "invalid duration or sample count"}
    if not isinstance(out, str) or not out.lower().endswith(".png"):
        return {"status": "error", "reason": "contact sheet output must be .png"}
    parent = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(parent):
        return {"status": "error", "reason": "contact sheet directory missing"}
    sample_fps = max(0.1, min(30.0, samples / duration))
    cols = 1 if samples == 1 else (2 if samples <= 4 else 3)
    rows = max(1, math.ceil(samples / cols))
    tile = f"{cols}x{rows}"
    vf = ("fps=%.6g,scale=160:90:force_original_aspect_ratio=decrease,"
          "pad=160:90:(ow-iw)/2:(oh-ih)/2,tile=" + tile) % sample_fps
    argv = [exe, "-nostdin", "-v", "error", "-i", mp4, "-map", "0:v:0",
            "-vf", vf, "-frames:v", "1", out]
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "reason": str(exc)}
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()[:240]
        return {"status": "error", "reason": detail or "ffmpeg contact sheet failed"}
    try:
        size = os.path.getsize(out)
    except OSError:
        size = 0
    if size < 1:
        return {"status": "error", "reason": "ffmpeg wrote no contact sheet"}
    return {"status": "ok", "path": os.path.abspath(out),
            "samples": samples, "sample_fps": round(sample_fps, 6),
            "tile": tile, "size_bytes": size}


def probe(mp4, ffprobe=None):
    """Return ffprobe JSON dict for mp4, or raise ValueError."""
    exe = ffprobe or find_ffprobe()
    if not exe:
        raise FileNotFoundError("ffprobe not found (install ffmpeg)")
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", mp4],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=60)
    except subprocess.TimeoutExpired:
        raise ValueError("ffprobe timed out after 60s")
    if out.returncode != 0:
        raise ValueError(f"ffprobe failed: {out.stderr.strip()[:300]}")
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError as e:
        raise ValueError(f"ffprobe bad output: {e}")


def _video_stream(info):
    for s in info.get("streams", []):
        if s.get("codec_type") == "video":
            return s
    return None


def _rate(stream):
    for key in ("avg_frame_rate", "r_frame_rate"):
        r = stream.get(key)
        if r and r != "0/0":
            try:
                return float(Fraction(r))
            except (ValueError, ZeroDivisionError):
                continue
    return None


def _finite(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def load_camera(path):
    try:
        size = os.path.getsize(path)
    except OSError as e:
        raise FileNotFoundError(f"cannot read camera.json: {e}")
    if size > MAX_META_BYTES:
        raise ValueError(f"camera.json too large: {size} bytes")
    try:
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except OSError as e:
        raise FileNotFoundError(f"cannot read camera.json: {e}")
    except json.JSONDecodeError as e:
        raise ValueError(f"camera.json invalid JSON: {e}")
    for key in ("fps", "frame_start", "frame_end", "frames"):
        if key not in meta:
            raise ValueError(f"camera.json missing '{key}'")
    if not _finite(meta["fps"]) or meta["fps"] <= 0:
        raise ValueError("camera.json 'fps' must be finite > 0")
    for key in ("frame_start", "frame_end"):
        if (not isinstance(meta[key], int)
                or isinstance(meta[key], bool)):
            raise ValueError(f"camera.json '{key}' must be an int")
    if meta["frame_end"] < meta["frame_start"]:
        raise ValueError("camera.json frame_end < frame_start")
    span = meta["frame_end"] - meta["frame_start"] + 1
    if span > MAX_FRAMES:
        raise ValueError(f"camera.json span {span} exceeds {MAX_FRAMES}")
    if not isinstance(meta["frames"], list) or not meta["frames"]:
        raise ValueError("camera.json 'frames' must be a non-empty list")
    expected = meta["frame_start"]
    for fr in meta["frames"]:
        fid = fr.get("frame") if isinstance(fr, dict) else None
        if not isinstance(fid, int) or isinstance(fid, bool):
            raise ValueError("camera.json frame id must be an int")
        if fid != expected:
            raise ValueError(f"camera.json frames must cover "
                             f"frame_start..frame_end once each, in order: "
                             f"expected {expected}, got {fid}")
        expected += 1
    if expected - 1 != meta["frame_end"]:
        raise ValueError("camera.json frames do not cover "
                         "frame_start..frame_end")
    for fr in meta["frames"]:
        for key in ("frame", "matrix_world", "location",
                    "rotation_euler", "lens"):
            if key not in fr:
                raise ValueError(f"camera.json frame missing '{key}'")
        if (not isinstance(fr["location"], list)
                or not isinstance(fr["rotation_euler"], list)
                or len(fr["location"]) != 3
                or len(fr["rotation_euler"]) != 3):
            raise ValueError("camera.json location/rotation must be 3-vec")
        if (not isinstance(fr["matrix_world"], list)
                or len(fr["matrix_world"]) != 4
                or any(not isinstance(r, list) or len(r) != 4
                       for r in fr["matrix_world"])):
            raise ValueError("camera.json matrix_world must be 4x4")
        vec = (list(fr["location"]) + list(fr["rotation_euler"])
               + [fr["lens"]] + [x for r in fr["matrix_world"] for x in r])
        if not all(_finite(v) for v in vec):
            raise ValueError("camera.json frame has non-finite values")
    return meta


def validate_agreement(meta, stream):
    """Check camera.json metadata agrees with the probed MP4. Returns
    list of mismatch strings (empty = agree)."""
    bad = []
    fps_meta = float(meta["fps"])
    fps_vid = _rate(stream)
    if fps_vid is None or abs(fps_vid - fps_meta) > FPS_TOL:
        bad.append(f"fps: meta={fps_meta} probe={fps_vid}")
    n_meta = int(meta["frame_end"]) - int(meta["frame_start"]) + 1
    n_vid = stream.get("nb_frames")
    if n_vid and n_vid.isdigit():
        if abs(int(n_vid) - n_meta) > FRAME_TOL:
            bad.append(f"frame count: meta={n_meta} probe={n_vid}")
    elif stream.get("duration") and fps_vid:
        if abs(float(stream["duration"]) * fps_vid - n_meta) > FRAME_TOL + 1:
            bad.append(f"duration*fps vs meta frames: "
                       f"{float(stream['duration']) * fps_vid:.1f} vs {n_meta}")
    w_meta, h_meta = meta.get("width"), meta.get("height")
    if w_meta and abs(int(stream.get("width", 0)) - int(w_meta)) > RES_TOL:
        bad.append(f"width: meta={w_meta} probe={stream.get('width')}")
    if h_meta and abs(int(stream.get("height", 0)) - int(h_meta)) > RES_TOL:
        bad.append(f"height: meta={h_meta} probe={stream.get('height')}")
    return bad


def _beats(meta, per_second):
    fps = float(meta["fps"])
    interval = 1.0 / float(per_second)
    beats = []
    next_t = 0.0

    def _entry(fr):
        return {"t": round((fr["frame"] - meta["frame_start"]) / fps, 3),
                "frame": fr["frame"], "location": fr["location"],
                "rotation_euler": fr["rotation_euler"], "lens": fr["lens"]}

    for fr in meta["frames"]:
        t = (fr["frame"] - meta["frame_start"]) / fps
        if t + 1e-9 >= next_t:
            beats.append(_entry(fr))
            next_t += interval
    if beats[-1]["frame"] != meta["frames"][-1]["frame"]:
        beats.append(_entry(meta["frames"][-1]))
    return beats


def build_descriptor(mp4, meta, stream, info, preview=None,
                     beats_per_second=1):
    fps = float(meta["fps"])
    n_frames = int(meta["frame_end"]) - int(meta["frame_start"]) + 1
    dur = float(info.get("format", {}).get("duration") or 0.0)
    return {
        "version": DESC_VERSION,
        "kind": "camera-blocking-handoff",
        "source": {
            "mp4": os.path.abspath(mp4),
            "camera_json": None,
            "preview_png": os.path.abspath(preview) if preview else None,
        },
        "video": {
            "codec": stream.get("codec_name"),
            "width": stream.get("width"),
            "height": stream.get("height"),
            "fps": fps,
            "frames": n_frames,
            "duration_s": round(dur or n_frames / fps, 3),
        },
        "camera": {
            "name": meta.get("camera"),
            "frame_start": meta["frame_start"],
            "frame_end": meta["frame_end"],
            "lens": meta["frames"][0]["lens"],
        },
        "prompt_template": {
            "references": [],
            "hard_location_map": True,
            "instruction": ("Repaint preserving camera path and framing; "
                            "beats give per-timestamp camera pose."),
            "beats": _beats(meta, beats_per_second),
        },
        "target": {"engine": "seedance-class", "external_call": False},
    }


def ingest_playblast(mp4, camera_json=None, out=None, preview=None,
                     beats_per_second=1, ffprobe=None, exposure=None,
                     contact_sheet=None):
    """Validate mp4 + camera.json, write handoff descriptor, return it."""
    if not os.path.isfile(mp4):
        raise FileNotFoundError(f"mp4 not found: {mp4}")
    if not mp4.lower().endswith(".mp4"):
        raise ValueError("playblast must be .mp4")
    if (not _finite(beats_per_second)
            or not BPS_RANGE[0] <= beats_per_second <= BPS_RANGE[1]):
        raise ValueError(f"beats_per_second must be finite in "
                         f"{BPS_RANGE}, got {beats_per_second!r}")
    camera_json = camera_json or mp4[:-4] + ".camera.json"
    if preview is not None and not os.path.isfile(preview):
        raise ValueError(f"preview file missing: {preview}")
    meta = load_camera(camera_json)
    info = probe(mp4, ffprobe=ffprobe)
    stream = _video_stream(info)
    if stream is None:
        raise ValueError("no video stream in mp4")
    bad = validate_agreement(meta, stream)
    if bad:
        raise ValueError("metadata/probe mismatch: " + "; ".join(bad))
    desc = build_descriptor(mp4, meta, stream, info, preview=preview,
                            beats_per_second=beats_per_second)
    if exposure is not None:
        desc["exposure"] = exposure
    if contact_sheet is not None:
        if (not isinstance(contact_sheet, dict)
                or contact_sheet.get("status") != "ok"):
            raise ValueError("contact sheet report must have status ok")
        sheet_path = contact_sheet.get("path")
        if (not isinstance(sheet_path, str)
                or not os.path.isfile(sheet_path)):
            raise ValueError("contact sheet file missing")
        desc["contact_sheet"] = contact_sheet
    artifacts = {
        "mp4": _lock_entry(mp4),
        "camera_json": _lock_entry(camera_json),
    }
    if preview is not None:
        artifacts["preview_png"] = _lock_entry(preview)
    if contact_sheet is not None:
        artifacts["contact_png"] = _lock_entry(sheet_path)
    desc["render_lock"] = {"algorithm": "sha256", "artifacts": artifacts}
    desc["source"]["camera_json"] = os.path.abspath(camera_json)
    out = out or mp4[:-4] + ".handoff.json"
    if os.path.exists(out):
        raise FileExistsError(f"refusing to overwrite {out}")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(desc, fh, indent=1)
    return desc


def verify_render_lock(handoff):
    """Verify a handoff render lock against current artifact bytes."""
    try:
        with open(handoff, encoding="utf-8") as fh:
            desc = json.load(fh)
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid handoff JSON: {e}") from e
    if not isinstance(desc, dict):
        raise ValueError("handoff must be a JSON object")
    lock = desc.get("render_lock")
    if not isinstance(lock, dict):
        raise ValueError("handoff missing render_lock")
    if lock.get("algorithm") != "sha256":
        raise ValueError("render_lock algorithm must be sha256")
    artifacts = lock.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise ValueError("render_lock artifacts must be a non-empty object")
    for required in ("mp4", "camera_json"):
        if required not in artifacts:
            raise ValueError(f"render_lock missing {required}")
    source = desc.get("source")
    source = source if isinstance(source, dict) else {}
    contact = desc.get("contact_sheet")
    contact = contact if isinstance(contact, dict) else {}
    paths = {
        "mp4": source.get("mp4"),
        "camera_json": source.get("camera_json"),
        "preview_png": source.get("preview_png"),
        "contact_png": contact.get("path"),
    }
    rows = []
    for key, entry in artifacts.items():
        if key not in paths:
            raise ValueError(f"unsupported render_lock artifact: {key}")
        if not isinstance(entry, dict):
            raise ValueError(f"render_lock artifact {key} must be an object")
        expected_hash = entry.get("sha256")
        expected_bytes = entry.get("bytes")
        if (not isinstance(expected_hash, str)
                or not isinstance(expected_bytes, int)):
            raise ValueError(f"render_lock artifact {key} is malformed")
        path = paths.get(key)
        if not isinstance(path, str) or not path:
            raise ValueError(f"render_lock artifact {key} has no source path")
        row = {
            "artifact": key,
            "path": path,
            "expected_sha256": expected_hash,
            "expected_bytes": expected_bytes,
            "status": "ok",
        }
        if not os.path.isfile(path):
            row["status"] = "missing"
        else:
            actual_hash = file_sha256(path)
            actual_bytes = os.path.getsize(path)
            row["actual_sha256"] = actual_hash
            row["actual_bytes"] = actual_bytes
            if (actual_hash, actual_bytes) != (expected_hash, expected_bytes):
                row["status"] = "mismatch"
        rows.append(row)
    return {
        "ok": all(row["status"] == "ok" for row in rows),
        "kind": "render-lock-verification",
        "handoff": os.path.abspath(handoff),
        "artifacts": rows,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Playblast ingest/validation")
    ap.add_argument("mp4", nargs="?")
    ap.add_argument("--camera", default=None)
    ap.add_argument("--preview", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--beats-per-second", type=float, default=1)
    ap.add_argument("--verify-lock", default=None, metavar="HANDOFF_JSON")
    args = ap.parse_args(argv)
    if args.verify_lock:
        if args.mp4:
            ap.error("--verify-lock cannot be combined with mp4")
        try:
            report = verify_render_lock(args.verify_lock)
        except (OSError, ValueError) as e:
            print(_dumps({"ok": False, "error": str(e)}))
            return 1
        print(_dumps({"ok": report["ok"], "verification": report}, indent=1))
        return 0 if report["ok"] else 1
    if not args.mp4:
        ap.error("the following arguments are required: mp4")
    try:
        desc = ingest_playblast(args.mp4, camera_json=args.camera,
                                out=args.out, preview=args.preview,
                                beats_per_second=args.beats_per_second)
    except (OSError, ValueError) as e:
        print(_dumps({"ok": False, "error": str(e)}))
        return 1
    print(_dumps({"ok": True, "descriptor": desc}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
