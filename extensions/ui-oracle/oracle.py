#!/usr/bin/env python3
"""ui-oracle — agent-legible UI oracle: capture/inspect/act/assert/report.

Ticket 07 of the visual-cited refinement program (Dossier F5):
framework-independent UI verification contract, browser as the first
adapter. The oracle observes two independent channels - pixels
(screenshot) and tree (DOM) - and assertions can require agreement;
a single channel lying (rendering glitch, detached DOM node) does not
produce a confident pass.

SECURITY INVARIANT (hard, pinned by tests): this module never executes
arbitrary script in the target. Only typed CDP domains are used:
Page.navigate/captureScreenshot, DOM.getDocument/querySelector/
getOuterHTML, Input.dispatchMouseEvent/insertText. Runtime.evaluate,
Runtime.callFunctionOn, Page.addScriptToEvaluateOnNewDocument and any
other eval-shaped method are REFUSED at the transport boundary.

Artifacts (screenshots, tree snapshots) are sha256-hashed into the
report so downstream evidence chains can pin exactly what was observed.

Subcommands: navigate, capture, inspect, act, assert, report.
Exit 0 pass / 1 fail-or-infra / 2 usage.
"""

import argparse
import base64
import hashlib
import html.parser
import json
import shutil
import struct
import sys
import time
import urllib.request
import zlib
from pathlib import Path

_BUNDLE_VERSION_CACHE = None

# Eval-shaped CDP methods refused at the transport boundary. The list
# is deliberately prefix-based: anything under Runtime.* is script
# execution or object access shaped like it.
FORBIDDEN_PREFIXES = ("Runtime.",)
FORBIDDEN_METHODS = frozenset((
    "Page.addScriptToEvaluateOnNewDocument",
    "Page.compileScript", "Page.runScript",
    "DOMDebugger.setEventListenerBreakpoint",
))


def _bundle_version():
    global _BUNDLE_VERSION_CACHE
    if _BUNDLE_VERSION_CACHE is not None:
        return _BUNDLE_VERSION_CACHE
    for parent in Path(__file__).absolute().parents:
        manifest = parent / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION_CACHE = str(data.get("version") or "")
            else:
                _BUNDLE_VERSION_CACHE = ""
            return _BUNDLE_VERSION_CACHE
    _BUNDLE_VERSION_CACHE = ""
    return _BUNDLE_VERSION_CACHE


def _stamp(payload):
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault(
        "answered_by",
        {"bundle": _bundle_version(), "wrapper": "ui-oracle"})
    return payload


def _emit(payload):
    sys.stdout.buffer.write(
        (json.dumps(_stamp(payload), ensure_ascii=False) + "\n")
        .encode("utf-8"))


def _err(code, message, **extra):
    out = {"ok": False, "error": {"code": code, "message": message}}
    out.update(extra)
    return out


# ---- CDP transport (typed methods only) ----

class CDPClient:
    """Thin JSON-RPC over one websocket, eval-shaped methods refused.
    Transport mirrors cu_browser._WSClient semantics (flat-install
    carve-out: extensions ship self-contained, helpers duplicated per
    wrapper per CLI-CONTRACT.md)."""

    def __init__(self, url, timeout=10.0):
        import websocket  # websocket-client, bundle dependency
        self.ws = websocket.create_connection(
            url, timeout=timeout, suppress_origin=True)
        self._seq = 0

    def call(self, method, params=None):
        if method in FORBIDDEN_METHODS or any(
                method.startswith(p) for p in FORBIDDEN_PREFIXES):
            raise PermissionError(
                "eval-shaped CDP method refused by oracle contract: "
                + method)
        self._seq += 1
        mid = self._seq
        self.ws.send(json.dumps(
            {"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + 15
        while time.time() < deadline:
            msg = json.loads(self.ws.recv())
            if msg.get("id") != mid:
                continue  # events interleave with responses
            if "error" in msg:
                raise RuntimeError(
                    "%s: %s" % (method, msg["error"].get("message")))
            return msg.get("result", {})
        raise TimeoutError("cdp call timeout: %s" % method)

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def connect(endpoint, timeout=5.0):
    """endpoint: host:port of a chromium --remote-debugging-port.
    Returns (client, err) attached to the first page target."""
    try:
        with urllib.request.urlopen(
                "http://%s/json/list" % endpoint, timeout=timeout) as r:
            targets = json.loads(r.read())
    except Exception as exc:
        return None, _err("endpoint_unreachable",
                          "%s: %s" % (endpoint, exc))
    page = next((t for t in targets if t.get("type") == "page"), None)
    if not page:
        return None, _err("no_page_target", "no debuggable page target")
    try:
        return CDPClient(page["webSocketDebuggerUrl"]), None
    except Exception as exc:
        return None, _err("ws_connect_failed",
                          "%s (python: %s)" % (exc, sys.executable))


# ---- minimal PNG decode (stdlib) ----

def decode_png(data):
    """Decode non-interlaced 8-bit PNG (RGB/RGBA/gray) to
    (width, height, channels, rows of bytearrays). Browser screenshots
    are always in this family; anything else is a typed error."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a png")
    pos = 8
    width = height = None
    bitdepth = colortype = interlace = None
    idat = b""
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if ctype == b"IHDR":
            (width, height, bitdepth, colortype, _c, _f,
             interlace) = struct.unpack(">IIBBBBB", chunk)
        elif ctype == b"IDAT":
            idat += chunk
        elif ctype == b"IEND":
            break
        pos += 12 + length
    if bitdepth != 8 or interlace != 0:
        raise ValueError("unsupported png (bitdepth %s interlace %s)"
                         % (bitdepth, interlace))
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(colortype)
    if channels is None:
        raise ValueError("unsupported png colortype %s" % colortype)
    raw = zlib.decompress(idat)
    stride = width * channels
    rows = []
    prev = bytearray(stride)
    pos = 0
    for _y in range(height):
        ftype = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if ftype == 1:  # sub
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif ftype == 2:  # up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:  # average
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + (a + prev[i]) // 2) & 0xFF
        elif ftype == 4:  # paeth
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) \
                    else b if pb <= pc else c
                line[i] = (line[i] + pred) & 0xFF
        rows.append(line)
        prev = line
    return width, height, channels, rows


def region_luminance(rows, channels, x, y, w, h):
    """Mean ITU-R 601 luminance over a pixel region."""
    total = count = 0
    for row in rows[y:y + h]:
        for px in range(x, x + w):
            base = px * channels
            if channels >= 3:
                r, g, b = row[base], row[base + 1], row[base + 2]
                total += 0.299 * r + 0.587 * g + 0.114 * b
            else:
                total += row[base]
            count += 1
    # None, not 0.0: an empty/degenerate region carries no evidence,
    # and a confident zero would false-pass dark assertions on typos
    return total / count if count else None


# ---- tree channel ----

def compact_tree(node, depth=0, max_depth=32):
    """CDP DOM node -> compact agent-legible tree."""
    if depth > max_depth:
        return None
    ntype = node.get("nodeType")
    out = {}
    if ntype == 1:
        out["tag"] = node.get("nodeName", "").lower()
        attrs = node.get("attributes") or []
        keep = {}
        for i in range(0, len(attrs) - 1, 2):
            if attrs[i] in ("id", "class", "role", "aria-label",
                            "type", "href", "name", "value"):
                keep[attrs[i]] = attrs[i + 1][:200]
        if keep:
            out["attrs"] = keep
    elif ntype == 3:
        text = (node.get("nodeValue") or "").strip()
        if not text:
            return None
        return {"text": text[:300]}
    elif ntype not in (9, 11):
        return None
    kids = []
    for child in node.get("children") or []:
        c = compact_tree(child, depth + 1, max_depth)
        if c:
            kids.append(c)
    # document nodes nest their children directly
    if node.get("contentDocument"):
        c = compact_tree(node["contentDocument"], depth + 1, max_depth)
        if c:
            kids.append(c)
    if kids:
        out["children"] = kids
    return out or None


def tree_text(node):
    """Flatten visible text out of a compact tree."""
    parts = []
    if "text" in node:
        parts.append(node["text"])
    for child in node.get("children") or []:
        parts.append(tree_text(child))
    return " ".join(p for p in parts if p)


# ---- oracle operations ----

def op_capture(client):
    res = client.call("Page.captureScreenshot",
                      {"format": "png"})
    png = base64.b64decode(res["data"])
    return png, hashlib.sha256(png).hexdigest()


def op_inspect(client):
    res = client.call("DOM.getDocument", {"depth": -1, "pierce": True})
    tree = compact_tree(res["root"])
    blob = json.dumps(tree, sort_keys=True).encode("utf-8")
    return tree, hashlib.sha256(blob).hexdigest()


def cmd_navigate(args):
    client, err = connect(args.endpoint)
    if err:
        _emit(err)
        return 1
    try:
        res = client.call("Page.navigate", {"url": args.url})
        if args.settle > 0:
            time.sleep(args.settle)
        _emit({"ok": True, "url": args.url,
               "frameId": res.get("frameId")})
        return 0
    except (RuntimeError, PermissionError, TimeoutError) as exc:
        _emit(_err("navigate_failed", str(exc)))
        return 1
    finally:
        client.close()


def cmd_capture(args):
    client, err = connect(args.endpoint)
    if err:
        _emit(err)
        return 1
    try:
        png, digest = op_capture(client)
        out_path = Path(args.out) if args.out else None
        if out_path:
            if out_path.exists():
                _emit(_err("overwrite_refused",
                           "%s exists" % out_path))
                return 2
            out_path.write_bytes(png)
        _emit({"ok": True, "bytes": len(png), "sha256": digest,
               "path": str(out_path) if out_path else None})
        return 0
    finally:
        client.close()


def cmd_inspect(args):
    client, err = connect(args.endpoint)
    if err:
        _emit(err)
        return 1
    try:
        tree, digest = op_inspect(client)
        _emit({"ok": True, "tree": tree, "sha256": digest})
        return 0
    finally:
        client.close()


def cmd_act(args):
    client, err = connect(args.endpoint)
    if err:
        _emit(err)
        return 1
    try:
        if args.action == "click":
            for etype in ("mousePressed", "mouseReleased"):
                client.call("Input.dispatchMouseEvent", {
                    "type": etype, "x": args.x, "y": args.y,
                    "button": "left", "clickCount": 1})
        elif args.action == "type":
            client.call("Input.insertText", {"text": args.text})
        else:
            _emit(_err("unknown_action", args.action))
            return 2
        _emit({"ok": True, "action": args.action})
        return 0
    except (RuntimeError, PermissionError, TimeoutError) as exc:
        _emit(_err("act_failed", str(exc)))
        return 1
    finally:
        client.close()


def run_assertions(client, expectations):
    """Evaluate each expectation on its channel. Returns
    (results, artifacts)."""
    results = []
    artifacts = {}
    need_pixels = any(e[0].startswith("pixel") for e in expectations)
    need_tree = any(not e[0].startswith("pixel") for e in expectations)

    decoded = None
    if need_pixels:
        png, digest = op_capture(client)
        artifacts["pixels_sha256"] = digest
        artifacts["pixels_bytes"] = png
        decoded = decode_png(png)
    tree = None
    if need_tree:
        tree, digest = op_inspect(client)
        artifacts["tree_sha256"] = digest
        artifacts["tree"] = tree
        root_id = client.call(
            "DOM.getDocument", {"depth": 0})["root"]["nodeId"]
        artifacts["root_id"] = root_id

    for spec in expectations:
        kind = spec[0]
        if kind == "pixel-region-lit":
            _k, x, y, w, h, lo, hi = spec
            width, height, channels, rows = decoded
            lum = region_luminance(rows, channels, x, y, w, h)
            if lum is None:
                results.append({
                    "channel": "pixels", "kind": kind,
                    "region": [x, y, w, h], "luminance": None,
                    "expect": [lo, hi], "pass": False,
                    "inconclusive": True,
                    "detail": "region outside image or degenerate"})
                continue
            ok = lo <= lum <= hi
            results.append({
                "channel": "pixels", "kind": kind,
                "region": [x, y, w, h], "luminance": round(lum, 2),
                "expect": [lo, hi], "pass": ok})
        elif kind == "selector-exists":
            found = client.call("DOM.querySelector", {
                "nodeId": artifacts["root_id"], "selector": spec[1]})
            ok = bool(found and found.get("nodeId"))
            results.append({"channel": "tree", "kind": kind,
                            "selector": spec[1], "pass": ok})
        elif kind == "text-present":
            flat = tree_text(artifacts["tree"])
            ok = spec[1] in flat
            results.append({"channel": "tree", "kind": kind,
                            "text": spec[1], "pass": ok})
    return results, artifacts


def verdict_from(results):
    """Dual-channel verdict: PASS requires every specified channel to
    pass. Channels are independent evidence; a failure in either is a
    failure of the assertion."""
    if not results:
        return "inconclusive"
    if all(r["pass"] for r in results):
        return "pass"
    # a hard channel failure dominates; inconclusive channels without
    # any hard failure make the verdict itself inconclusive, never a
    # confident pass and never a mislabeled fail
    if any(r["pass"] is False and not r.get("inconclusive")
           for r in results):
        return "fail"
    return "inconclusive"


def parse_expectations(args):
    exps = []
    for sel in args.expect_selector or []:
        exps.append(("selector-exists", sel))
    for txt in args.expect_text or []:
        exps.append(("text-present", txt))
    for region in args.expect_region_lit or []:
        parts = [float(v) for v in region.split(",")]
        if len(parts) != 6:
            raise ValueError(
                "region-lit expects x,y,w,h,min,max")
        exps.append(("pixel-region-lit", int(parts[0]), int(parts[1]),
                     int(parts[2]), int(parts[3]), parts[4], parts[5]))
    return exps


def cmd_assert(args):
    client, err = connect(args.endpoint)
    if err:
        _emit(err)
        return 1
    try:
        exps = parse_expectations(args)
    except ValueError as exc:
        _emit(_err("bad_expectation", str(exc)))
        client.close()
        return 2
    if not exps:
        _emit(_err("bad_expectation", "no expectations given"))
        client.close()
        return 2
    try:
        results, artifacts = run_assertions(client, exps)
        verdict = verdict_from(results)
        artifacts.pop("pixels_bytes", None)
        artifacts.pop("tree", None)
        artifacts.pop("root_id", None)
        channels = sorted({r["channel"] for r in results})
        _emit({"ok": verdict == "pass", "verdict": verdict,
               "channels": channels, "results": results,
               "artifacts": artifacts})
        return 0 if verdict == "pass" else 1
    except (RuntimeError, PermissionError, TimeoutError) as exc:
        _emit(_err("assert_failed", str(exc)))
        return 1
    finally:
        client.close()


def cmd_report(args):
    """capture + inspect + assert in one pass, artifacts written
    hashed to --out-dir."""
    client, err = connect(args.endpoint)
    if err:
        _emit(err)
        return 1
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        png, png_hash = op_capture(client)
        tree, tree_hash = op_inspect(client)
        png_path = out_dir / ("capture-%s.png" % png_hash[:12])
        tree_path = out_dir / ("tree-%s.json" % tree_hash[:12])
        if not png_path.exists():
            png_path.write_bytes(png)
        if not tree_path.exists():
            tree_path.write_text(json.dumps(tree, indent=1),
                                 encoding="utf-8")
        report = {"ok": True, "artifacts": {
            "pixels": {"sha256": png_hash, "path": str(png_path)},
            "tree": {"sha256": tree_hash, "path": str(tree_path)}}}
        try:
            exps = parse_expectations(args)
        except ValueError as exc:
            _emit(_err("bad_expectation", str(exc)))
            return 2
        if exps:
            results, _a = run_assertions(client, exps)
            verdict = verdict_from(results)
            report["verdict"] = verdict
            report["results"] = results
            report["ok"] = verdict == "pass"
        _emit(report)
        return 0 if report["ok"] else 1
    except (RuntimeError, PermissionError, TimeoutError) as exc:
        _emit(_err("report_failed", str(exc)))
        return 1
    finally:
        client.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def base(name, fn):
        sp = sub.add_parser(name)
        sp.add_argument("--endpoint", default="127.0.0.1:9222")
        sp.set_defaults(fn=fn)
        return sp

    nav = base("navigate", cmd_navigate)
    nav.add_argument("url")
    nav.add_argument("--settle", type=float, default=1.0)

    cap = base("capture", cmd_capture)
    cap.add_argument("--out", default=None)

    base("inspect", cmd_inspect)

    act = base("act", cmd_act)
    act.add_argument("action", choices=["click", "type"])
    act.add_argument("--x", type=int, default=0)
    act.add_argument("--y", type=int, default=0)
    act.add_argument("--text", default="")

    def add_expectations(sp):
        sp.add_argument("--expect-selector", action="append")
        sp.add_argument("--expect-text", action="append")
        sp.add_argument("--expect-region-lit", action="append",
                        help="x,y,w,h,min,max luminance bounds")

    add_expectations(base("assert", cmd_assert))
    rep = base("report", cmd_report)
    rep.add_argument("--out-dir", default=".devin/ui-oracle")
    add_expectations(rep)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
