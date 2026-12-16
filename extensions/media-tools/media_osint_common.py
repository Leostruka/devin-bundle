"""Shared helpers for the deterministic media-OSINT pipeline."""

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

MEDIA_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}

PT_MARKERS = {
    "que", "para", "você", "uma", "não", "mais", "isso", "esse",
    "essa", "como", "seu", "sua", "está", "são", "das", "dos",
    "nas", "nos", "pelo", "pela", "então", "aqui", "agora", "depois",
    "porque", "quando", "muito", "ainda", "código", "vídeo",
}
EN_MARKERS = {
    "the", "and", "you", "your", "with", "this", "that", "for", "are",
    "not", "what", "how", "when", "free", "video", "code", "models",
    "into", "while", "from", "have", "has", "can", "will",
}
PT_ACCENTS = set("áàâãéêíóôõúüç")


def envelope(result, ok=True, status=None, error=None):
    payload = {
        "ok": bool(ok),
        "status": status or ("ok" if ok else "error"),
        "result": result,
    }
    if error:
        payload["error"] = error
    return payload


def failure(error, result=None, status="error"):
    return envelope(result or {}, ok=False, status=status, error=error), 1


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, f"missing file: {path}"
    except (OSError, ValueError) as exc:
        return None, f"invalid json in {path}: {exc}"


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    try:
        temp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temp.replace(path)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def posix_rel(path, root):
    path = Path(path)
    root = Path(root)
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def source_id(url):
    try:
        parsed = urlparse(url)
    except ValueError:
        return None, None
    if parsed.scheme != "https":
        return None, None
    host = parsed.netloc.lower().split(":", 1)[0]
    path = parsed.path or ""
    if host == "instagram.com" or host.endswith(".instagram.com"):
        match = re.fullmatch(r"/(?:[^/]+/)?(?:reel|p)/([A-Za-z0-9_-]+)/?", path)
        if match:
            return "instagram", match.group(1)
    if host == "youtu.be":
        sid = path.strip("/")
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", sid):
            return "youtube", sid
    if host == "youtube.com" or host.endswith(".youtube.com"):
        vid = parse_qs(parsed.query).get("v", [None])[0]
        if vid and re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            return "youtube", vid
    return None, None


def find_media(cache, sid):
    cache = Path(cache)
    for path in sorted(cache.glob(f"{sid}.*")):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if (path.suffix.lower() in MEDIA_SUFFIXES and size > 0
                and not path.name.endswith(".part")):
            return path
    return None


def media_kind_for_path(path):
    if path is None:
        return None
    suffix = Path(path).suffix.lower()
    if suffix in MEDIA_SUFFIXES:
        return "video"
    if suffix in IMAGE_SUFFIXES:
        return "image"
    return None


def find_visual_media(cache, sid):
    """Find video first, then a still image for image-only posts."""
    for suffixes in (MEDIA_SUFFIXES, IMAGE_SUFFIXES):
        for path in sorted(Path(cache).glob(f"{sid}.*")):
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if (path.suffix.lower() in suffixes and size > 0
                    and not path.name.endswith(".part")):
                return path
    return None


def sheet_name(sid, page):
    return f"{sid}_{page:02d}.jpg"


def valid_transcript(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size <= 2:
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("ok") is True


def metadata_language(text):
    tokens = re.findall(r"[a-zà-ÿ]+", (text or "").lower())
    pt = sum(1 for token in tokens if token in PT_MARKERS)
    en = sum(1 for token in tokens if token in EN_MARKERS)
    accents = sum(1 for char in (text or "").lower() if char in PT_ACCENTS)
    if pt >= 2 or (pt >= 1 and en == 0) or (accents >= 2 and en == 0):
        lang = "pt"
    elif en >= 2 and pt == 0:
        lang = "en"
    else:
        lang = "unknown"
    return lang, {"pt": pt, "en": en, "accents": accents}


def is_low_signal(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return len(words) < 3


def valid_language_code(value):
    return bool(re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})?", value or ""))


def valid_media_id(value):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+", value or ""))


def default_transcriber():
    return Path(__file__).resolve().parents[1] / "asr" / "transcribe.py"
