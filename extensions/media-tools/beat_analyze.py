#!/usr/bin/env python3
"""beat_analyze — onset/tempo extraction with provenance metadata.

Ticket 08 of the visual-cited refinement program (Dossier F9):
incremental motion enrichment. Optional input stage for the
animation-direction pipeline; never a render oracle (media_verify
stays the independent post-render oracle, untouched).

Architecture: ffmpeg decodes any audio/video input to mono 16-bit PCM
with a hard timeout; analysis itself is stdlib-only (no numpy, no
librosa) so the module degrades to a WAV-only stdlib fallback when
ffmpeg is absent. Time-domain energy-flux onset detection plus
autocorrelation tempo estimation. Honest boundary: this is a spike
analyzer tuned for pulse-bearing material (click tracks, drums); it
does not attempt the spectral-flux/harmonic sophistication of librosa.

Classification verdicts: silence | clipping | single-tempo |
multitempo | no-pulse | infra_failure. Silence and clipping are
input-quality verdicts, not tempo failures.

Licensing provenance is MANDATORY: --license and --origin are required
arguments, echoed into the output provenance block so downstream
renders keep the chain intact.

Exit 0 on any successful analysis (verdict may still report silence or
clipping); exit 1 on infra failure; exit 2 on usage/validation errors.
"""

import argparse
import array
import json
import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

from media_envelope import _stamp

RATE = 22050
FRAME = 1024
HOP = 512
MAX_SECONDS = 600
FFMPEG_TIMEOUT = 60

MIN_BPM = 60.0
MAX_BPM = 200.0
# second periodicity at or above this fraction of the first means the
# material honestly carries two pulses - label multitempo instead of
# confidently picking one
MULTITEMPO_RATIO = 0.55
SILENCE_PEAK = 0.001
CLIP_FRACTION = 0.01
CLIP_LEVEL = 0.98


def _emit(payload):
    sys.stdout.buffer.write(
        (json.dumps(_stamp(payload), ensure_ascii=False) + "\n")
        .encode("utf-8"))


def _err(code, message, **extra):
    out = {"ok": False, "error": {"code": code, "message": message}}
    out.update(extra)
    return out


def decode_audio(path, timeout=FFMPEG_TIMEOUT, max_seconds=MAX_SECONDS):
    """Return (samples list normalized -1..1, rate, err). ffmpeg first,
    stdlib wave fallback for .wav when ffmpeg is absent."""
    path = Path(path)
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        try:
            proc = subprocess.run(
                [ffmpeg, "-v", "error", "-i", str(path),
                 "-t", str(max_seconds),
                 "-ac", "1", "-ar", str(RATE),
                 "-f", "s16le", "-"],
                capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, RATE, _err(
                "decode_timeout",
                "ffmpeg decode exceeded %ds" % timeout)
        if proc.returncode != 0 or not proc.stdout:
            detail = proc.stderr.decode("utf-8", "replace")[:200]
            return None, RATE, _err(
                "decode_failed", "ffmpeg: %s" % detail)
        raw = proc.stdout
        count = len(raw) // 2
        samples = array.array("h")
        samples.frombytes(raw[:count * 2])
        return samples, RATE, None
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path), "rb") as wf:
                rate = wf.getframerate()
                frames = wf.readframes(
                    min(wf.getnframes(), rate * max_seconds))
                width = wf.getsampwidth()
        except (wave.Error, OSError) as exc:
            return None, RATE, _err(
                "decode_failed", "wave: %s" % exc)
        if width != 2:
            return None, RATE, _err(
                "decode_failed",
                "stdlib fallback supports 16-bit PCM wav only")
        count = len(frames) // 2
        samples = array.array("h")
        samples.frombytes(frames[:count * 2])
        return samples, rate, None
    return None, RATE, _err(
        "decode_unavailable",
        "ffmpeg not found and input is not a .wav file")


def frame_energies(samples, frame=FRAME, hop=HOP):
    energies = []
    pos = 0
    scale = 32768.0
    while pos + frame <= len(samples):
        seg = samples[pos:pos + frame]
        acc = 0.0
        for s in seg:
            v = s / scale
            acc += v * v
        energies.append(math.sqrt(acc / frame))
        pos += hop
    return energies


def onset_flux(energies):
    """Half-wave rectified LOG-energy differences. Scale-invariant:
    a steady tone fluctuating a few percent stays near zero, while a
    click rising out of silence jumps orders of magnitude. Absolute
    log units, no normalization - thresholding stays meaningful
    across inputs."""
    peak = max(energies) if energies else 0.0
    floor = max(peak * 1e-4, 1e-12)
    logs = [math.log(max(e, floor)) for e in energies]
    flux = [0.0]
    for i in range(1, len(logs)):
        diff = logs[i] - logs[i - 1]
        flux.append(diff if diff > 0 else 0.0)
    return flux


def autocorr_peaks(signal, min_lag, max_lag):
    """Normalized autocorrelation; return top peaks as (lag, strength)
    sorted by strength, peaks separated by at least 3 lags."""
    n = len(signal)
    mean = sum(signal) / n if n else 0.0
    centered = [x - mean for x in signal]
    var = sum(x * x for x in centered) / n if n else 0.0
    if var <= 0 or n < max_lag + 1:
        return []
    scores = []
    for lag in range(min_lag, max_lag + 1):
        acc = 0.0
        for i in range(n - lag):
            acc += centered[i] * centered[i + lag]
        scores.append((lag, acc / ((n - lag) * var)))
    # local maxima only, refined by parabolic interpolation so the
    # integer-lag grid does not quantize tempo (117.45 vs 120 bpm)
    peaks = []
    for i in range(1, len(scores) - 1):
        lag, val = scores[i]
        if val >= scores[i - 1][1] and val >= scores[i + 1][1] \
                and val > 0.15:
            y0, y1, y2 = scores[i - 1][1], val, scores[i + 1][1]
            denom = y0 - 2 * y1 + y2
            frac = 0.5 * (y0 - y2) / denom if denom else 0.0
            if abs(frac) <= 1.0:
                peaks.append((lag + frac, val))
    peaks.sort(key=lambda p: -p[1])
    # enforce separation: drop peaks within 3 lags of a stronger peak
    chosen = []
    for lag, val in peaks:
        if all(abs(lag - c[0]) > 3 for c in chosen):
            chosen.append((lag, val))
        if len(chosen) >= 3:
            break
    return chosen


def detect_onsets(flux, fps, threshold=0.9, min_gap_s=0.1):
    times = []
    last = -1.0
    for i, f in enumerate(flux):
        if f >= threshold:
            t = i / fps
            if t - last >= min_gap_s:
                times.append(round(t, 4))
                last = t
    return times


def analyze(samples, rate):
    """Core analysis. Returns dict with verdict and measurements."""
    if not samples:
        return {"verdict": "infra_failure",
                "detail": "empty sample stream"}
    # int16 array in, normalized lazily: materializing python floats
    # for a 600s cap costs ~420MB where the array costs 28MB
    peak = max(abs(s) for s in samples) / 32768.0
    if peak < SILENCE_PEAK:
        return {"verdict": "silence", "peak_amplitude": round(peak, 6)}
    clip_int = CLIP_LEVEL * 32768.0
    clipped = sum(1 for s in samples if abs(s) >= clip_int) \
        / len(samples)
    if clipped >= CLIP_FRACTION:
        return {"verdict": "clipping",
                "clipped_fraction": round(clipped, 4),
                "peak_amplitude": round(peak, 4)}

    energies = frame_energies(samples)
    fps = rate / HOP
    if len(energies) < 32:
        return {"verdict": "infra_failure",
                "detail": "input too short for analysis"}
    flux = onset_flux(energies)
    onsets = detect_onsets(flux, fps)
    if len(onsets) < 4:
        return {"verdict": "no-pulse", "onsets": len(onsets),
                "peak_amplitude": round(peak, 4)}

    min_lag = max(1, int(fps * 60.0 / MAX_BPM))
    max_lag = int(fps * 60.0 / MIN_BPM)
    peaks = autocorr_peaks(flux, min_lag, max_lag)
    if not peaks:
        return {"verdict": "no-pulse", "onsets": len(onsets),
                "detail": "no periodicity in %d-%d bpm window"
                          % (MIN_BPM, MAX_BPM)}

    cands = []
    for lag, strength in peaks:
        bpm = 60.0 * fps / lag
        # fold octaves into the display window
        while bpm < MIN_BPM:
            bpm *= 2
        while bpm > MAX_BPM:
            bpm /= 2
        cands.append({"bpm": round(bpm, 2),
                      "strength": round(strength, 4),
                      "lag_frames": round(lag, 2)})

    verdict = "single-tempo"
    if len(cands) >= 2 \
            and cands[1]["strength"] >= cands[0]["strength"] \
            * MULTITEMPO_RATIO \
            and abs(cands[1]["bpm"] - cands[0]["bpm"]) > 5:
        verdict = "multitempo"

    return {
        "verdict": verdict,
        "tempo_candidates": cands,
        "bpm": cands[0]["bpm"],
        "tempo_strength": cands[0]["strength"],
        "onsets": len(onsets),
        "onset_times": onsets[:64],
        "duration_s": round(len(samples) / rate, 3),
        "peak_amplitude": round(peak, 4),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="beat/onset/tempo extraction with provenance")
    ap.add_argument("input")
    ap.add_argument("--license", required=True,
                    dest="license",
                    help="input audio license identifier (mandatory)")
    ap.add_argument("--origin", required=True,
                    help="input audio origin/source URI (mandatory)")
    ap.add_argument("--timeout", type=int, default=FFMPEG_TIMEOUT)
    ap.add_argument("--max-seconds", type=int, default=MAX_SECONDS)
    args = ap.parse_args(argv)

    if not Path(args.input).is_file():
        _emit(_err("input_missing", "no such file: %s" % args.input))
        return 2

    samples, rate, err = decode_audio(
        args.input, timeout=args.timeout, max_seconds=args.max_seconds)
    if err:
        err["verdict"] = "infra_failure"
        _emit(err)
        return 1

    result = analyze(samples, rate)
    result["ok"] = result.get("verdict") != "infra_failure"
    result["input"] = str(args.input)
    result["provenance"] = {"license": args.license,
                            "origin": args.origin}
    result["analysis"] = {
        "method": "energy-flux onset + autocorrelation tempo",
        "rate": rate, "frame": FRAME, "hop": HOP,
        "bpm_window": [MIN_BPM, MAX_BPM]}
    _emit(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
