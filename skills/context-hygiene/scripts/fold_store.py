"""Reversible fold store: persist folded context ranges for restore/search.

Inspired by billion-context's compress/decompress/search_context trio.
Instead of losing content to a one-way summary, the agent stores the folded
range with an id and a summary; the full text can be restored or grepped
later in the session (or a future one).

Store layout: .devin/scratch/folds/<fold_id>.json
    {id, summary, content, ts, tokens_est}

CLI:
    fold_store.py save <id> --summary "one line" --content-file f.txt | --content "..."
    fold_store.py unfold <id>            -> prints stored content
    fold_store.py grep <pattern>         -> folds matching id/summary/content
    fold_store.py list                   -> all folds (id, summary, size)
    fold_store.py delete <id>
"""

import json
import os
import sys
import time
from pathlib import Path

_BUNDLE_VERSION_CACHE = None


def _bundle_version():
    """Nearest ancestor manifest.json with a "name" marker, else ""."""
    global _BUNDLE_VERSION_CACHE
    if _BUNDLE_VERSION_CACHE is not None:
        return _BUNDLE_VERSION_CACHE
    for parent in Path(__file__).absolute().parents:
        manifest = parent / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(
                    manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION_CACHE = str(data.get("version") or "")
            else:
                _BUNDLE_VERSION_CACHE = ""
            return _BUNDLE_VERSION_CACHE
    _BUNDLE_VERSION_CACHE = ""
    return _BUNDLE_VERSION_CACHE


def _answered_by():
    return {"bundle": _bundle_version(), "wrapper": "fold_store"}


def _stamp(payload):
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault("answered_by", _answered_by())
    return payload


def _dumps(payload, **kw):
    if isinstance(payload, list):
        payload = {"ok": True, "items": payload}
    return json.dumps(_stamp(payload), **kw)


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                    "..", "..", ".."))
STORE = os.environ.get(
    "FOLD_STORE_DIR", os.path.join(ROOT, ".devin", "scratch", "folds"))


def _path(fid):
    if "/" in fid or "\\" in fid or ".." in fid:
        raise ValueError("invalid fold id")
    return os.path.join(STORE, fid + ".json")


def _read(fid):
    with open(_path(fid), encoding="utf-8") as f:
        return json.load(f)


def save(fid, summary, content):
    os.makedirs(STORE, exist_ok=True)
    rec = {"id": fid, "summary": summary, "content": content,
           "ts": time.time(), "tokens_est": len(content) // 4}
    tmp = _path(fid) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rec, f)
    os.replace(tmp, _path(fid))
    return {"id": fid, "tokens_est": rec["tokens_est"]}


def unfold(fid, start_line=None, end_line=None):
    content = _read(fid)["content"]
    if start_line is None and end_line is None:
        return content
    lines = content.splitlines(keepends=True)
    start = 1 if start_line is None else int(start_line)
    end = len(lines) if end_line is None else int(end_line)
    if start < 1 or end < 1 or end < start:
        raise ValueError("invalid line range")
    if start > len(lines):
        raise ValueError("line range starts beyond end of fold")
    return "".join(lines[start - 1:min(end, len(lines))])


def grep(pattern):
    hits = []
    if not os.path.isdir(STORE):
        return hits
    import re
    rx = re.compile(re.escape(pattern), re.IGNORECASE)
    for name in sorted(os.listdir(STORE)):
        if not name.endswith(".json"):
            continue
        try:
            rec = _read(name[:-5])
        except (OSError, json.JSONDecodeError):
            continue
        blob = rec.get("id", "") + "\n" + rec.get("summary", "") + "\n" \
            + rec.get("content", "")
        if not rx.search(blob):
            continue
        matches = []
        match_count = 0
        for line_number, line in enumerate(
                str(rec.get("content", "")).splitlines(), 1):
            if not rx.search(line):
                continue
            match_count += 1
            if len(matches) < 5:
                excerpt = line.strip()
                if len(excerpt) > 120:
                    excerpt = excerpt[:117] + "..."
                matches.append({"line": line_number, "excerpt": excerpt})
        hit = {k: rec.get(k) for k in ("id", "summary", "tokens_est")}
        hit["match_count"] = match_count
        hit["matches"] = matches
        hits.append(hit)
    return hits


def list_folds():
    if not os.path.isdir(STORE):
        return []
    out = []
    for name in sorted(os.listdir(STORE)):
        if name.endswith(".json"):
            try:
                rec = _read(name[:-5])
                out.append({k: rec.get(k)
                            for k in ("id", "summary", "tokens_est")})
            except (OSError, json.JSONDecodeError):
                continue
    return out


def delete(fid):
    os.remove(_path(fid))


def _parse_unfold_options(args):
    start_line = None
    end_line = None
    i = 2
    while i < len(args):
        flag = args[i]
        if flag not in ("--start-line", "--end-line"):
            raise ValueError("unknown unfold option: " + flag)
        if i + 1 >= len(args):
            raise ValueError("missing value for " + flag)
        try:
            value = int(args[i + 1])
        except ValueError as exc:
            raise ValueError("invalid integer for " + flag) from exc
        if flag == "--start-line":
            start_line = value
        else:
            end_line = value
        i += 2
    return start_line, end_line


def main():
    _recfg = getattr(sys.stdin, "reconfigure", None)
    if _recfg:
        try:
            _recfg(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    cmd = args[0]
    if cmd == "save" and len(args) >= 2:
        fid = args[1]
        summary, content = "", ""
        i = 2
        while i < len(args):
            if args[i] == "--summary":
                summary = args[i + 1]; i += 2
            elif args[i] == "--content-file":
                with open(args[i + 1], encoding="utf-8",
                          errors="replace") as f:
                    content = f.read()
                i += 2
            elif args[i] == "--content":
                content = args[i + 1]; i += 2
            else:
                i += 1
        if not content:
            content = sys.stdin.read()
        print(_dumps(save(fid, summary, content)))
        return 0
    if cmd == "unfold" and len(args) >= 2:
        try:
            start_line, end_line = _parse_unfold_options(args)
            print(unfold(args[1], start_line=start_line,
                         end_line=end_line), end="")
        except ValueError as exc:
            print(_dumps({"ok": False, "error": str(exc)}))
            return 2
        except (OSError, KeyError):
            print(_dumps({"ok": False, "error": f"no such fold: {args[1]}"}))
            return 1
        return 0
    if cmd == "grep" and len(args) == 2:
        print(_dumps(grep(args[1]), indent=1))
        return 0
    if cmd == "list":
        print(_dumps(list_folds(), indent=1))
        return 0
    if cmd == "delete" and len(args) == 2:
        try:
            delete(args[1])
        except OSError:
            print(_dumps({"ok": False, "error": f"no such fold: {args[1]}"}))
            return 1
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
