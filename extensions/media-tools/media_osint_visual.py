"""Visual sampler for media-osint (F2): scene-aware adaptive sampling,
consecutive-frame dedupe, exact-fit zero-padding sheet composition, and a
machine-readable per-tile timestamp manifest.

Dossier ADR-02 contract: scene-cut + uniform fallback + budget + timestamp
manifest. Invariants: tile count <= budget; padding never emitted (grids are
exact-fit by construction); every emitted tile carries its source timestamp.

Cost model: one scaled-down decode pass for scene detection, then one
input-seek extraction per selected timestamp. Static content collapses via
dedupe instead of filling sheets with identical tiles; active content gets
density at the cuts instead of a fixed grid.
"""
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

TILE_WIDTH = 360
SHEET_CHUNK = 16
DEDUPE_THRESHOLD = 2
MIN_GAP = 1.5
EDGE_MARGIN = 0.2


def exact_fit_grid(n):
    """(cols, rows) with cols*rows == n exactly, cols closest to 4 wide.

    Exactness is the zero-padding invariant: a sheet never carries filler
    tiles, so irregular layouts (7x1 for seven tiles) are preferred over
    padded regular ones.
    """
    if n < 1:
        raise ValueError("grid needs at least one tile")
    ranked = sorted(range(1, n + 1), key=lambda c: (abs(c - 4), -c))
    for cols in ranked:
        if n % cols == 0:
            return cols, n // cols
    raise AssertionError("unreachable: n always divisible by itself")


def select_timestamps(cuts, duration, budget, min_gap=MIN_GAP):
    """Scene-prioritized adaptive timestamp selection, pure function.

    Scene cuts are picked strongest-first subject to min_gap, then the
    remaining budget is filled by recursive largest-gap bisection (uniform
    fallback). Output is sorted, strictly inside (0, duration), and at most
    budget entries.
    """
    if budget <= 0 or duration <= 0:
        return []
    lo = min(EDGE_MARGIN, duration / 4.0)
    hi = duration - lo
    if hi <= lo:
        return [duration / 2.0][:1] if budget else []
    valid = []
    seen = set()
    for cut in sorted(cuts, key=lambda c: -float(c.get("score", 0.5))):
        t = max(lo, min(hi, float(cut.get("t", 0.0))))
        key = round(t, 3)
        if key in seen:
            continue
        seen.add(key)
        valid.append(t)
    picked = []
    for t in valid:
        if len(picked) >= budget:
            break
        if all(abs(t - p) >= min_gap for p in picked):
            picked.append(t)
    remaining = budget - len(picked)
    if remaining > 0:
        span = hi - lo
        for i in range(1, remaining + 1):
            pos = lo + span * i / (remaining + 1)
            if all(abs(pos - p) >= min_gap for p in picked):
                picked.append(pos)
    guard = 0
    while len(picked) < budget and guard < budget * 4 + 8:
        guard += 1
        ordered = sorted(picked)
        gaps = []
        left = lo
        for p in ordered:
            gaps.append((p - left, (left + p) / 2.0, left, p))
            left = p
        gaps.append((hi - left, (left + hi) / 2.0, left, hi))
        gaps.sort(key=lambda g: -g[0])
        placed = False
        for width, mid, g_lo, g_hi in gaps:
            if width < min_gap * 2 and ordered:
                continue
            if all(abs(mid - p) >= min_gap for p in picked):
                picked.append(mid)
                placed = True
                break
        if not placed:
            break
    return sorted(picked)


def hamming(a, b):
    return (a ^ b).bit_count()


def ahash_image(img):
    """8x8 average hash, same method as the redundancy measurement tooling."""
    small = img.convert("L").resize((8, 8))
    vals = list(small.getdata())
    avg = sum(vals) / len(vals)
    bits = 0
    for value in vals:
        bits = (bits << 1) | int(value >= avg)
    return bits


def _color_close(a, b, tolerance):
    return all(abs(x - y) <= tolerance for x, y in zip(a, b))


def dedupe_tiles(tiles, threshold=DEDUPE_THRESHOLD, color_tolerance=12):
    """Drop near-duplicates against every previously kept tile in the source.

    Global-per-source, not just consecutive: a pixel-identical frame recurring
    after other content adds no visual evidence (measured 2026-12-21 on the
    worst real batch offender: consecutive-only dedupe left a 6.58% residual
    within-sheet duplicate ratio, all of it non-consecutive exact repeats).
    Genuinely distinct content always survives regardless of position.

    A tile is a duplicate only when its ahash is within threshold of a kept
    tile AND (when both carry a mean-RGB "color" tuple) the colors are within
    tolerance. The color guard matters because ahash is degenerate on
    low-texture frames: solid red and solid blue both hash to (near) uniform
    bit patterns, so hash-only dedupe would collapse genuinely distinct
    content - exactly the blind spot found in ffmpeg scene scoring.
    """
    kept = []
    dropped = 0
    for tile in tiles:
        duplicate = False
        for prev in kept:
            if hamming(tile["ahash"], prev["ahash"]) <= threshold:
                duplicate = True
                ca, cb = tile.get("color"), prev.get("color")
                if ca is not None and cb is not None:
                    duplicate = _color_close(ca, cb, color_tolerance)
                if duplicate:
                    break
        if duplicate:
            dropped += 1
        else:
            kept.append(tile)
    return kept, dropped


def detect_scene_cuts(media, duration, timeout, ffmpeg=None, threshold=0.2,
                      probe_fps=5, probe_width=64):
    """Probe-pass scene detection sensitive to chroma-only transitions.

    Empirical ground truth (2026-12-21, .devin/scratch/f2debug): ffmpeg's
    select=gt(scene,X) scores are luma-driven - a hard red->green cut scores
    below 0.05 and is invisible at any usable threshold, while blue->yellow
    scores 1.0. The dossier kill criterion (<=10% loss of visually evident
    transitions) cannot be met with luma-only scoring, so detection here is
    mean-RGB euclidean distance between consecutive small probe frames,
    decoded in one scaled pass at probe_fps. A hard cut in solid color
    content scores >= 0.6 in this metric; static content scores ~0.

    Returns [{"t": seconds, "score": distance}] sorted by time.
    """
    ffmpeg = ffmpeg or shutil.which("ffmpeg") or "ffmpeg"
    probe_dir = Path(tempfile.mkdtemp(prefix=".probe-"))
    try:
        pattern = str(probe_dir / "p%05d.jpg")
        cmd = [ffmpeg, "-hide_banner", "-v", "error", "-i", str(media),
               "-vf", f"fps={probe_fps},scale={probe_width}:-2",
               "-q:v", "6", "-y", pattern]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=timeout)
        except (subprocess.TimeoutExpired, OSError):
            return []
        if proc.returncode != 0:
            return []
        frames = sorted(probe_dir.glob("p*.jpg"))
        if len(frames) < 2:
            return []
        from PIL import Image, ImageStat
        means = []
        for frame in frames:
            with Image.open(frame) as img:
                stat = ImageStat.Stat(img.convert("RGB").resize((1, 1)))
                means.append(stat.mean)
        cuts = []
        norm = math.sqrt(3.0)
        for i in range(1, len(means)):
            dist = math.sqrt(sum(
                ((means[i][c] - means[i - 1][c]) / 255.0) ** 2
                for c in range(3))) / norm
            if dist >= threshold:
                t = i / float(probe_fps)
                if 0.0 < t < duration:
                    cuts.append({"t": round(t, 3), "score": round(dist, 4)})
        return cuts
    finally:
        for leftover in probe_dir.glob("*"):
            try:
                leftover.unlink()
            except OSError:
                pass
        try:
            probe_dir.rmdir()
        except OSError:
            pass


def _extract_frame(ffmpeg, media, t, out_path, timeout):
    cmd = [ffmpeg, "-hide_banner", "-v", "error", "-ss", f"{t:.3f}",
           "-i", str(media), "-frames:v", "1", "-vf", f"scale={TILE_WIDTH}:-2",
           "-y", str(out_path)]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return (proc.returncode == 0 and out_path.exists()
            and out_path.stat().st_size > 0)


def _compose_sheet(tile_paths, out_path, cols, rows):
    from PIL import Image
    images = [Image.open(p) for p in tile_paths]
    w = TILE_WIDTH
    h = images[0].height
    sheet = Image.new("RGB", (cols * w, rows * h))
    for idx, img in enumerate(images):
        if img.width != w or img.height != h:
            img = img.resize((w, h))
        r, c = divmod(idx, cols)
        sheet.paste(img, (c * w, r * h))
    sheet.save(out_path, "JPEG", quality=85)
    for img in images:
        img.close()


def sample_video(media, sid, out, duration, timeout, budget=None,
                 max_pages=40, threshold=0.3, ffmpeg=None):
    """Adaptive sampling pipeline for one video source.

    Returns a result dict with tiles/padding/dedupe accounting and writes:
    - sheets as frames/<sid>_NN.jpg (legacy naming, exact-fit grids)
    - manifest frames/<sid>.tiles.json with per-tile timestamps
    """
    out = Path(out)
    frames_dir = out / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg or shutil.which("ffmpeg") or "ffmpeg"
    result = {
        "id": sid, "adaptive": True, "scene_cuts": 0, "tiles_selected": 0,
        "tiles_emitted": 0, "tiles_deduped": 0, "padding_tiles": 0,
        "sheets": [], "errors": [],
    }
    if budget is None:
        full_pages = int(duration // 48.0)
        remainder = duration - full_pages * 48.0
        pages = max(1, full_pages + (1 if remainder >= 3.0 else 0))
        budget = min(pages, max_pages) * SHEET_CHUNK
    result["budget"] = budget
    cuts = detect_scene_cuts(media, duration, timeout, ffmpeg=ffmpeg,
                             threshold=threshold)
    result["scene_cuts"] = len(cuts)
    targets = select_timestamps(cuts, duration, budget)
    result["tiles_selected"] = len(targets)
    if not targets:
        result["errors"].append({"error": "no timestamps selected"})
        return result
    tiles_dir = Path(tempfile.mkdtemp(prefix=f".tiles-{sid}-", dir=frames_dir))
    tiles = []
    try:
        for idx, t in enumerate(targets):
            tile_path = tiles_dir / f"t{idx:04d}.jpg"
            if _extract_frame(ffmpeg, media, t, tile_path, timeout):
                tiles.append({"t": t, "path": tile_path})
            else:
                result["errors"].append({"t": t, "error": "extract failed"})
        from PIL import Image
        from PIL import ImageStat
        hashed = []
        for tile in tiles:
            try:
                with Image.open(tile["path"]) as img:
                    tile["ahash"] = ahash_image(img)
                    rgb = ImageStat.Stat(img.convert("RGB").resize((1, 1)))
                    tile["color"] = tuple(round(v) for v in rgb.mean)
                hashed.append(tile)
            except Exception as exc:  # PIL decode errors on partial extracts
                result["errors"].append(
                    {"t": tile["t"], "error": f"undecodable tile: {exc}"[:200]})
        tiles = hashed
        kept, dropped = dedupe_tiles(tiles)
        result["tiles_deduped"] = dropped
        sheets_meta = []
        sheet_files = []
        for page, start in enumerate(range(0, len(kept), SHEET_CHUNK), 1):
            chunk = kept[start:start + SHEET_CHUNK]
            cols, rows = exact_fit_grid(len(chunk))
            target = frames_dir / f"{sid}_{page:02d}.jpg"
            _compose_sheet([t["path"] for t in chunk], target, cols, rows)
            rel = f"frames/{target.name}"
            sheet_files.append(rel)
            tiles_meta = []
            for idx, tile in enumerate(chunk):
                r, c = divmod(idx, cols)
                tiles_meta.append({
                    "row": r, "col": c, "t": round(tile["t"], 3),
                    "ahash": f"{tile['ahash']:016x}",
                })
            sheets_meta.append({
                "file": rel, "cols": cols, "rows": rows, "tiles": tiles_meta,
            })
        result["sheets"] = sheet_files
        result["tiles_emitted"] = len(kept)
        manifest = {
            "id": sid, "duration": duration, "budget": budget,
            "scene_threshold": threshold, "scene_cuts": len(cuts),
            "dedupe": {"threshold": DEDUPE_THRESHOLD, "dropped": dropped},
            "padding_tiles": 0, "sheets": sheets_meta,
        }
        man_path = frames_dir / f"{sid}.tiles.json"
        man_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)
                            + "\n", encoding="utf-8")
        result["manifest"] = f"frames/{man_path.name}"
    finally:
        for leftover in tiles_dir.glob("*"):
            try:
                leftover.unlink()
            except OSError:
                pass
        try:
            tiles_dir.rmdir()
        except OSError:
            pass
    return result
