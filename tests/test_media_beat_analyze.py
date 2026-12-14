"""Tests for extensions/media-tools/beat_analyze.py (ticket 08).

Gate of record: `python -m pytest tests/test_media_beat_analyze.py -q`.
Contract pins: silence/clipping/multitempo fixtures classified
correctly, licensing provenance mandatory, timeouts bounded,
media_verify oracle untouched (this module never imports it).
"""

import json
import math
import random
import struct
import subprocess
import sys
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "extensions" / "media-tools" / "beat_analyze.py"
RATE = 22050

sys.path.insert(0, str(REPO / "extensions" / "media-tools"))
import beat_analyze  # noqa: E402


def write_wav(path, samples):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        ints = [max(-32767, min(32767, int(s * 32767))) for s in samples]
        wf.writeframes(struct.pack("<%dh" % len(ints), *ints))


def click_track(bpm, seconds=10.0, amplitude=0.7, click_ms=30):
    n = int(RATE * seconds)
    out = [0.0] * n
    interval = 60.0 / bpm
    rng = random.Random(42)
    t = 0.0
    while t < seconds - 0.1:
        start = int(t * RATE)
        length = int(click_ms / 1000 * RATE)
        for i in range(length):
            if start + i < n:
                env = 1.0 - i / length
                out[start + i] += amplitude * env * (rng.random() * 2 - 1)
        t += interval
    return out


def make_fixtures(tmp_path):
    fx = {}
    fx["silence"] = tmp_path / "silence.wav"
    write_wav(fx["silence"], [0.0] * int(RATE * 2))

    fx["clipping"] = tmp_path / "clipping.wav"
    n = int(RATE * 2)
    write_wav(fx["clipping"],
              [0.995 if (i // 100) % 2 == 0 else -0.995
               for i in range(n)])

    fx["tempo120"] = tmp_path / "tempo120.wav"
    write_wav(fx["tempo120"], click_track(120))

    fx["tempo90"] = tmp_path / "tempo90.wav"
    write_wav(fx["tempo90"], click_track(90))

    a = click_track(120, amplitude=0.6)
    b = click_track(90, amplitude=0.55)
    fx["multitempo"] = tmp_path / "multitempo.wav"
    write_wav(fx["multitempo"],
              [max(-1.0, min(1.0, x + y)) for x, y in zip(a, b)])

    fx["tone"] = tmp_path / "tone.wav"
    m = int(RATE * 4)
    write_wav(fx["tone"],
              [0.4 * math.sin(2 * math.pi * 440 * i / RATE)
               for i in range(m)])
    return fx


def run_cli(*argv):
    proc = subprocess.run(
        [sys.executable, str(CLI)] + [str(a) for a in argv],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=str(REPO), timeout=60)
    out = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc.returncode, out


# ---- classification contract (the ticket's pinned fixtures) ----

def test_silence_classified(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["silence"], "--license", "CC0",
                      "--origin", "synthetic-test")
    assert rc == 0
    assert out["verdict"] == "silence"


def test_clipping_classified(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["clipping"], "--license", "CC0",
                      "--origin", "synthetic-test")
    assert rc == 0
    assert out["verdict"] == "clipping"
    assert out["clipped_fraction"] > 0.5


def test_single_tempo_120(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["tempo120"], "--license", "CC0",
                      "--origin", "synthetic-test")
    assert rc == 0
    assert out["verdict"] == "single-tempo"
    # frame-grid precision boundary: +-1.5 bpm at hop 512/22050;
    # exact event sync uses onset_times, documented in README
    assert abs(out["bpm"] - 120) < 1.5
    assert out["onsets"] >= 15


def test_single_tempo_90(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["tempo90"], "--license", "CC0",
                      "--origin", "synthetic-test")
    assert out["verdict"] == "single-tempo"
    assert abs(out["bpm"] - 90) < 1.5


def test_multitempo_classified(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["multitempo"], "--license", "CC0",
                      "--origin", "synthetic-test")
    assert rc == 0
    assert out["verdict"] == "multitempo"
    bpms = sorted(c["bpm"] for c in out["tempo_candidates"])
    assert any(abs(b - 120) < 1.5 for b in bpms), bpms
    assert any(abs(b - 90) < 1.5 for b in bpms), bpms


def test_continuous_tone_is_no_pulse_not_multitempo(tmp_path):
    """Regression pin: linear energy flux normalized phase fluctuation
    into fake onsets and misclassified a sustained tone as multitempo.
    Log-energy flux must keep steady material near zero."""
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["tone"], "--license", "CC0",
                      "--origin", "synthetic-test")
    assert out["verdict"] == "no-pulse"
    assert out["verdict"] != "multitempo"


# ---- provenance mandatory ----

def test_license_required(tmp_path):
    fx = make_fixtures(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(CLI), str(fx["tempo120"]),
         "--origin", "x"],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace")
    assert proc.returncode == 2


def test_origin_required(tmp_path):
    fx = make_fixtures(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(CLI), str(fx["tempo120"]),
         "--license", "CC0"],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace")
    assert proc.returncode == 2


def test_provenance_echoed(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["tempo120"], "--license", "CC-BY-4.0",
                      "--origin", "https://example.test/audio")
    assert out["provenance"] == {"license": "CC-BY-4.0",
                                 "origin": "https://example.test/audio"}


def test_envelope_stamped(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["tempo120"], "--license", "CC0",
                      "--origin", "x")
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "media-tools"


# ---- failure boundaries ----

def test_missing_input_exit_2(tmp_path):
    rc, out = run_cli(tmp_path / "nope.wav", "--license", "CC0",
                      "--origin", "x")
    assert rc == 2
    assert out["error"]["code"] == "input_missing"


def test_corrupt_input_infra_failure_not_behavioral(tmp_path):
    bad = tmp_path / "corrupt.wav"
    bad.write_bytes(b"\x00" * 4096)
    rc, out = run_cli(bad, "--license", "CC0", "--origin", "x")
    assert rc == 1
    assert out.get("verdict") == "infra_failure" \
        or out["error"]["code"].startswith("decode")


def test_analysis_method_documented(tmp_path):
    fx = make_fixtures(tmp_path)
    rc, out = run_cli(fx["tempo120"], "--license", "CC0",
                      "--origin", "x")
    assert "energy-flux" in out["analysis"]["method"]
    assert out["analysis"]["bpm_window"] == [60.0, 200.0]


# ---- unit-level pins ----

def test_log_flux_steady_vs_click():
    steady = [0.3 + 0.01 * math.sin(i) for i in range(200)]
    flux = beat_analyze.onset_flux(steady)
    assert max(flux) < 0.2  # log units: small ripple stays small
    clicky = [0.001] * 50 + [0.5] + [0.001] * 149
    flux2 = beat_analyze.onset_flux(clicky)
    assert max(flux2) > 3.0  # orders-of-magnitude jump


def test_parabolic_interpolation_refinement():
    # synthetic autocorr peak centered between integer lags
    signal = [0.0] * 400
    period = 21.5  # non-integer period in frames
    for k in range(15):
        idx = int(round(k * period))
        if idx < len(signal):
            signal[idx] = 1.0
    peaks = beat_analyze.autocorr_peaks(signal, 15, 40)
    assert peaks, "expected periodicity detected"
    lag, _ = peaks[0]
    assert abs(lag - 21.5) < 0.6  # fractional refinement working


def test_media_verify_independence():
    """Oracle independence: beat_analyze must not import or shell out
    to media_verify - the post-render oracle stays independent.
    Docstring mentions are fine; coupling is what is pinned."""
    src = CLI.read_text(encoding="utf-8")
    assert "import media_verify" not in src
    assert "media_verify.py" not in src
    assert "media-verify" not in src
