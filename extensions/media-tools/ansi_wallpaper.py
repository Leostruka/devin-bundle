#!/usr/bin/env python3
"""ansi_wallpaper — terminal-native ANSI/ASCII wallpaper renderer.

Objective `terminal-wallpaper-ansi-image` (media-driven-improvements
issue 01, synthesis R10): convert an image into colored terminal text.

Modes:
- halfblock: `▀` upper-half glyph, foreground = top pixel, background =
  bottom pixel. Two image rows per terminal row, square-ish pixels.
- charset: luminance-mapped character ramp, optional per-cell color.

Color modes: truecolor (38;2/48;2), 256 (xterm cube, 38;5/48;5), none
(plain text, no escape codes).

CLI prints the media-tools envelope v2 JSON to stdout.
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

from media_envelope import _dumps

CHARSETS = {
    "standard": " .:-=+*#%@",
    "blocks": " ░▒▓█",
    "minimal": " .:#",
    "detailed": " .'`^\",:;Il!i><~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
}
RESET = "\x1b[0m"


def _resize(img, w, h):
    return np.asarray(
        img.convert("RGB").resize((w, h), Image.BILINEAR),
        dtype=np.uint8)


def _fg(rgb, color):
    r, g, b = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
    if color == "truecolor":
        return f"\x1b[38;2;{r};{g};{b}m"
    return f"\x1b[38;5;{_cube256(r, g, b)}m"


def _bg(rgb, color):
    r, g, b = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
    if color == "truecolor":
        return f"\x1b[48;2;{r};{g};{b}m"
    return f"\x1b[48;5;{_cube256(r, g, b)}m"


def _cube256(r, g, b):
    """xterm-256 color cube index (16-231), cheap uniform quantization."""
    def q(v):
        return min(5, int(v) * 6 // 256)
    return 16 + 36 * q(r) + 6 * q(g) + q(b)


def _target_rows(cols, img_w, img_h, mode):
    ratio = img_h / max(1, img_w)
    if mode == "halfblock":
        rows = max(2, int(round(cols * ratio)))
        return rows + (rows % 2)
    return max(1, int(round(cols * ratio * 0.5)))


def render_ansi(img, width=80, mode="halfblock", color="truecolor",
                charset="standard"):
    """Render a PIL image to terminal text. Pure function, deterministic."""
    if mode not in ("halfblock", "charset"):
        raise ValueError(f"unknown mode: {mode}")
    if color not in ("truecolor", "256", "none"):
        raise ValueError(f"unknown color mode: {color}")
    if color == "none" or mode == "charset":
        return _render_charset(img, width, color, charset)
    return _render_halfblock(img, width, color)


def _render_halfblock(img, width, color):
    cols = max(1, int(width))
    px_rows = _target_rows(cols, img.width, img.height, "halfblock")
    arr = _resize(img, cols, px_rows)
    lines = []
    for r in range(0, px_rows, 2):
        parts = []
        last_key = None
        buf = []
        for c in range(cols):
            top = arr[r, c]
            bot = arr[r + 1, c] if r + 1 < px_rows else np.zeros(3, np.uint8)
            key = (int(top[0]), int(top[1]), int(top[2]),
                   int(bot[0]), int(bot[1]), int(bot[2]))
            if key != last_key:
                if buf:
                    parts.append("".join(buf))
                    buf = []
                parts.append(_fg(top, color) + _bg(bot, color))
                last_key = key
            buf.append("▀")
        if buf:
            parts.append("".join(buf))
        parts.append(RESET)
        lines.append("".join(parts))
    return "\n".join(lines) + "\n"


def _render_charset(img, width, color, charset):
    ramp = CHARSETS.get(charset, charset)
    if not ramp:
        raise ValueError("empty charset ramp")
    cols = max(1, int(width))
    rows = _target_rows(cols, img.width, img.height, "charset")
    arr = _resize(img, cols, rows)
    lum = arr.astype(np.float32).mean(axis=2) / 255.0
    idx = (lum * (len(ramp) - 1)).astype(np.int32)
    lines = []
    for r in range(rows):
        if color == "none":
            lines.append("".join(ramp[idx[r, c]] for c in range(cols)))
            continue
        parts = []
        last_key = None
        buf = []
        for c in range(cols):
            rgb = arr[r, c]
            key = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
            if key != last_key:
                if buf:
                    parts.append("".join(buf))
                    buf = []
                parts.append(_fg(rgb, color))
                last_key = key
            buf.append(ramp[idx[r, c]])
        if buf:
            parts.append("".join(buf))
        parts.append(RESET)
        lines.append("".join(parts))
    return "\n".join(lines) + "\n"


def self_test(out_path):
    y, x = np.mgrid[0:96, 0:128]
    r = (x / 127 * 255).astype(np.uint8)
    g = (y / 95 * 255).astype(np.uint8)
    b = np.full_like(r, 160)
    arr = np.stack([r, g, b], axis=-1)
    img = Image.fromarray(arr)
    art = render_ansi(img, width=48, mode="halfblock", color="truecolor")
    if "▀" not in art or "\x1b[" not in art:
        raise RuntimeError("self-test render missing block glyphs/escapes")
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        fh.write(art)
    return out_path


def main():
    p = argparse.ArgumentParser(
        description="Terminal ANSI/ASCII wallpaper renderer.")
    p.add_argument("--input", help="Input image path")
    p.add_argument("--out", help="Output .ansi/.txt path")
    p.add_argument("--width", type=int, default=80,
                   help="Terminal columns (default 80)")
    p.add_argument("--mode", choices=["halfblock", "charset"],
                   default="halfblock")
    p.add_argument("--color", choices=["truecolor", "256", "none"],
                   default="truecolor")
    p.add_argument("--charset", default="standard",
                   help="Ramp preset name or custom ramp string")
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    try:
        if args.self_test:
            out = args.out or "ansi_wallpaper_selftest.ansi"
            if os.path.exists(out):
                print(_dumps({"ok": False,
                              "error": f"out exists: {out} (refusing to overwrite)"}))
                return 2
            self_test(out)
            print(_dumps({"ok": True, "path": out}))
            return 0
        if not args.input or not args.out:
            print(_dumps({"ok": False,
                          "error": "missing --input/--out (or --self-test)"}))
            return 2
        if os.path.exists(args.out):
            print(_dumps({"ok": False,
                          "error": f"out exists: {args.out} (refusing to overwrite; pick another --out or delete it first)"}))
            return 2
        if not os.path.isfile(args.input):
            print(_dumps({"ok": False,
                          "error": f"input not found: {args.input}"}))
            return 2
        with Image.open(args.input) as src:
            art = render_ansi(src, width=args.width, mode=args.mode,
                              color=args.color, charset=args.charset)
        with open(args.out, "w", encoding="utf-8", newline="") as fh:
            fh.write(art)
        print(_dumps({"ok": True, "path": args.out,
                      "width": args.width, "mode": args.mode,
                      "color": args.color}))
        return 0
    except Exception as e:
        print(_dumps({"ok": False, "error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
