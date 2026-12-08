"""Tests for extensions/media-tools/ansi_wallpaper.py (issue 01, R10).

Terminal-native ANSI/ASCII wallpaper rendering: image -> colored terminal
text. Main-lane tests per tests/test_media_intent.py precedent.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "media-tools" / "ansi_wallpaper.py"

sys.path.insert(0, str(ROOT / "extensions" / "media-tools"))


def _gradient(path, w=64, h=48):
    y, x = np.mgrid[0:h, 0:w]
    r = (x / max(1, w - 1) * 255).astype(np.uint8)
    g = (y / max(1, h - 1) * 255).astype(np.uint8)
    b = np.full_like(r, 128)
    arr = np.stack([r, g, b], axis=-1)
    Image.fromarray(arr).save(path)
    return path


def _run(argv, cwd=None):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=cwd)


def test_module_importable():
    import ansi_wallpaper  # noqa: F401


def test_halfblock_dims_and_escapes(tmp_path):
    import ansi_wallpaper as aw
    src = _gradient(tmp_path / "src.png", 64, 48)
    with Image.open(src) as img:
        art = aw.render_ansi(img, width=32, mode="halfblock",
                             color="truecolor")
    lines = art.splitlines()
    assert len(lines) >= 6
    assert "\x1b[" in art
    assert "▀" in art
    # width respected in visible characters (rough check: count block glyphs)
    first = lines[0]
    assert first.count("▀") <= 32


def test_charset_mode_plain_text_no_escapes(tmp_path):
    import ansi_wallpaper as aw
    src = _gradient(tmp_path / "src.png")
    with Image.open(src) as img:
        art = aw.render_ansi(img, width=40, mode="charset", color="none")
    assert "\x1b[" not in art
    lines = art.splitlines()
    assert lines and all(len(line) <= 40 for line in lines)
    charset_chars = set(" .:-=+*#%@")
    used = set(art) - set("\n")
    assert used <= charset_chars


def test_charset_truecolor_has_escapes(tmp_path):
    import ansi_wallpaper as aw
    src = _gradient(tmp_path / "src.png")
    with Image.open(src) as img:
        art = aw.render_ansi(img, width=20, mode="charset",
                             color="truecolor")
    assert "\x1b[38;2;" in art


def test_color256_uses_5bit_palette(tmp_path):
    import ansi_wallpaper as aw
    src = _gradient(tmp_path / "src.png")
    with Image.open(src) as img:
        art = aw.render_ansi(img, width=16, mode="halfblock", color="256")
    assert "\x1b[38;5;" in art
    assert "38;2;" not in art


def test_render_deterministic(tmp_path):
    import ansi_wallpaper as aw
    src = _gradient(tmp_path / "src.png")
    with Image.open(src) as img:
        a = aw.render_ansi(img, width=24, mode="halfblock", color="truecolor")
    with Image.open(src) as img:
        b = aw.render_ansi(img, width=24, mode="halfblock", color="truecolor")
    assert a == b


def test_cli_self_test_envelope(tmp_path):
    proc = _run(["--self-test", "--out", str(tmp_path / "selftest.ansi")])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "media-tools"
    assert (tmp_path / "selftest.ansi").is_file()


def test_cli_refuses_overwrite(tmp_path):
    src = _gradient(tmp_path / "src.png")
    out = tmp_path / "art.ansi"
    out.write_text("existing", encoding="utf-8")
    proc = _run(["--input", str(src), "--out", str(out)])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "exist" in payload["error"].lower()
    assert out.read_text(encoding="utf-8") == "existing"


def test_cli_writes_file(tmp_path):
    src = _gradient(tmp_path / "src.png")
    out = tmp_path / "art.ansi"
    proc = _run(["--input", str(src), "--out", str(out), "--width", "24"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    text = out.read_text(encoding="utf-8")
    assert "▀" in text or "\x1b[" in text


def test_cli_missing_input_errors(tmp_path):
    proc = _run(["--input", str(tmp_path / "nope.png"),
                 "--out", str(tmp_path / "art.ansi")])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_cli_requires_input_and_out():
    proc = _run([])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
