#!/usr/bin/env python3
"""media_verify — post-render verification harness (design issue 08, R6).

Consumes a rendered artifact plus the declared intent (scene plan JSON)
and runs deterministic checks. Oracle independence: reads only the
artifact and the plan, never generator internals. Failure taxonomy:
intent-failure (artifact diverges from plan), infra-failure (probe or
decode broken), perception-uncertainty (check could not decide — never
auto-passed, escalates via needs_review).

Plan schema v1:
  expected_duration_s  float   nominal duration
  duration_tolerance_s float   allowed absolute deviation (default 0.5)
  expected_scenes      int     scene count incl. first scene (optional)
  require_audio        bool    audio stream must exist (default false)

Exit 0 only when every check passes (gate semantics).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from media_envelope import _dumps, _stamp

BLACK_MIN_SEGMENT_S = 0.5
SCENE_THRESHOLD = 0.3
DEAD_AIR_MAX_DB = -45.0
DROPOUT_MIN_S = 2.0
DROPOUT_EDGE_S = 0.5


def find_tool(name):
    return shutil.which(name)


def _ffprobe_json(exe, video):
    out = subprocess.run(
        [exe, "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", video],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60)
    if out.returncode != 0:
        return None
    try:
        return json.loads(out.stdout)
    except ValueError:
        return None


def _ffmpeg_filter(exe, video, vf=None, af=None):
    argv = [exe, "-hide_banner", "-i", video]
    if vf:
        argv += ["-vf", vf]
    if af:
        argv += ["-af", af]
    argv += ["-f", "null", "-"]
    try:
        out = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120)
    except subprocess.TimeoutExpired:
        return None
    return out.stderr


_SCENE_W = 64
_SCENE_H = 64


def _count_scene_cuts(ffmpeg, video):
    """Version-independent scene-cut counting: decode downscaled frames
    to rawvideo and count consecutive-frame mean absolute differences
    above threshold. ffmpeg scene metadata keys vary across builds, so
    the detector computes its own signal. Returns None on failure."""
    frame_bytes = _SCENE_W * _SCENE_H * 3
    try:
        proc = subprocess.Popen(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video,
             "-vf", "scale=%d:%d" % (_SCENE_W, _SCENE_H),
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    cuts = 0
    prev = None
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            if prev is not None:
                diff = 0
                for i in range(0, frame_bytes, 16):
                    diff += abs(buf[i] - prev[i])
                mean_diff = diff / (frame_bytes / 16) / 255.0
                if mean_diff > SCENE_THRESHOLD:
                    cuts += 1
            prev = buf
    except (OSError, ValueError):
        proc.kill()
        return None
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
        return None
    if proc.returncode != 0 and prev is None:
        return None
    if prev is None:
        return None
    return cuts


ASR_TIMEOUT_S = 300
NARRATION_OVERLAP_MIN = 0.7


def _tokens(text):
    return [t for t in re.sub(r"[^a-z0-9 ]+", " ", str(text).lower())
            .split() if t]


def _narration_check(video, expected):
    """Independent oracle: transcribe the artifact's audio with the local
    whisper.cpp pipeline (extensions/asr) and compare against the
    expected narration tokens. Never trusts the renderer's claims."""
    asr_cli = Path(__file__).resolve().parents[1] / "asr" / "transcribe.py"
    if not asr_cli.is_file():
        return _check("narration_match", "uncertain",
                      "asr extension missing",
                      "perception-uncertainty")
    try:
        proc = subprocess.run(
            [sys.executable, str(asr_cli), video, "--model", "base"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=ASR_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return _check("narration_match", "uncertain",
                      "asr transcription timed out",
                      "perception-uncertainty")
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        return _check("narration_match", "uncertain",
                      "asr output unparsed (rc %d)" % proc.returncode,
                      "perception-uncertainty")
    result = payload.get("result") or {}
    transcript = result.get("text") or payload.get("text") or ""
    if not payload.get("ok") or not transcript.strip():
        return _check("narration_match", "uncertain",
                      "no transcript produced",
                      "perception-uncertainty")
    expected_tokens = set(_tokens(expected))
    if not expected_tokens:
        return _check("narration_match", "uncertain",
                      "expected narration has no content tokens",
                      "perception-uncertainty")
    heard = set(_tokens(transcript))
    overlap = len(expected_tokens & heard) / len(expected_tokens)
    detail = ("token overlap %.2f (need %.2f); heard: %.80s"
              % (overlap, NARRATION_OVERLAP_MIN, transcript))
    if overlap >= NARRATION_OVERLAP_MIN:
        return _check("narration_match", "pass", detail)
    return _check("narration_match", "fail", detail, "intent-failure")


def _check(name, status, detail, failure_class=None):
    row = {"name": name, "status": status, "detail": detail}
    if failure_class:
        row["failure_class"] = failure_class
    return row


def verify(video, plan, ffmpeg=None, ffprobe=None, evidence_dir=None):
    ffmpeg = ffmpeg or find_tool("ffmpeg")
    ffprobe = ffprobe or find_tool("ffprobe")
    checks = []
    evidence_requests = []

    path = Path(video)
    if not path.is_file():
        checks.append(_check("artifact_exists", "fail",
                             "file not found: " + str(video),
                             "infra-failure"))
        return checks, {}, []
    checks.append(_check("artifact_exists", "pass", str(video)))

    if not ffmpeg or not ffprobe:
        checks.append(_check("toolchain", "uncertain",
                             "ffmpeg/ffprobe not on PATH",
                             "perception-uncertainty"))
        return checks, {}, []

    probe = _ffprobe_json(ffprobe, video)
    if probe is None:
        checks.append(_check("probe", "fail",
                             "ffprobe could not parse artifact",
                             "infra-failure"))
        return checks, {}, []
    checks.append(_check("probe", "pass", "ffprobe ok"))

    meta = {"streams": probe.get("streams") or []}
    fmt = probe.get("format") or {}
    try:
        duration = float(fmt.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    meta["duration_s"] = duration

    expected = plan.get("expected_duration_s")
    if isinstance(expected, (int, float)):
        tol = float(plan.get("duration_tolerance_s") or 0.5)
        delta = abs(duration - float(expected))
        if delta <= tol:
            checks.append(_check(
                "duration", "pass",
                "%.2fs within %.2fs of %.2fs" % (duration, tol, expected)))
        else:
            checks.append(_check(
                "duration", "fail",
                "%.2fs deviates %.2fs from expected %.2fs"
                % (duration, delta, expected),
                "intent-failure"))

    streams = meta["streams"]
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    meta["has_audio"] = has_audio
    if plan.get("require_audio"):
        if has_audio:
            checks.append(_check("audio_stream", "pass", "audio present"))
        else:
            checks.append(_check("audio_stream", "fail",
                                 "plan requires audio, none present",
                                 "intent-failure"))
    elif has_audio:
        checks.append(_check("audio_stream", "pass",
                             "audio present (not required)"))

    if has_audio:
        stderr = _ffmpeg_filter(ffmpeg, video, af="volumedetect")
        if stderr is None:
            checks.append(_check("dead_air", "uncertain",
                                 "volumedetect timed out",
                                 "perception-uncertainty"))
        else:
            m = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", stderr)
            if not m:
                checks.append(_check("dead_air", "uncertain",
                                     "volumedetect output unparsed",
                                     "perception-uncertainty"))
            else:
                peak = float(m.group(1))
                meta["max_volume_db"] = peak
                if peak < DEAD_AIR_MAX_DB:
                    checks.append(_check(
                        "dead_air", "fail",
                        "max volume %.1f dB below %.1f dB floor"
                        % (peak, DEAD_AIR_MAX_DB),
                        "intent-failure"))
                else:
                    checks.append(_check(
                        "dead_air", "pass", "max volume %.1f dB" % peak))

    if has_audio and duration > 0:
        stderr = _ffmpeg_filter(
            ffmpeg, video,
            af="silencedetect=noise=-45dB:d=%.1f" % DROPOUT_MIN_S)
        if stderr is None:
            checks.append(_check("audio_dropouts", "uncertain",
                                 "silencedetect timed out",
                                 "perception-uncertainty"))
        else:
            starts = [float(x) for x in
                      re.findall(r"silence_start:\s*([\d.]+)", stderr)]
            ends = re.findall(
                r"silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*"
                r"([\d.]+)", stderr)
            interior = []
            for idx, (end_s, dur_s) in enumerate(ends):
                start_s = starts[idx] if idx < len(starts) else 0.0
                end_v = float(end_s)
                # edge silence (lead-in/out padding) is normal in
                # narration; only interior holes indicate a broken track.
                # Edge-connected silences are CLIPPED, not skipped: a
                # hole touching the edge but extending deep into the
                # interior is still a broken track (probe catch: silence
                # 0.3-4s in a 6s clip escaped detection entirely).
                clip_start = max(start_s, DROPOUT_EDGE_S)
                clip_end = min(end_v, duration - DROPOUT_EDGE_S)
                interior_len = clip_end - clip_start
                if interior_len >= DROPOUT_MIN_S:
                    interior.append((clip_start, clip_end, interior_len))
            meta["dropout_segments"] = len(interior)
            if interior:
                worst = max(interior, key=lambda s: s[2])
                checks.append(_check(
                    "audio_dropouts", "fail",
                    "%d interior silent hole(s), worst %.2fs at %.2fs"
                    % (len(interior), worst[2], worst[0]),
                    "intent-failure"))
                for start_v, end_v, _d in interior[:3]:
                    evidence_requests.append(
                        ("audio_dropouts", (start_v + end_v) / 2.0))
            else:
                checks.append(_check("audio_dropouts", "pass",
                                     "no interior silent holes >= %.1fs"
                                     % DROPOUT_MIN_S))

    narration = plan.get("expected_narration")
    if isinstance(narration, str) and narration.strip() and has_audio:
        checks.append(_narration_check(video, narration))

    stderr = _ffmpeg_filter(
        ffmpeg, video, vf="blackdetect=d=%.2f:pix_th=0.10"
        % BLACK_MIN_SEGMENT_S)
    if stderr is None:
        checks.append(_check("black_frames", "uncertain",
                             "blackdetect timed out",
                             "perception-uncertainty"))
    else:
        segments = re.findall(
            r"black_start:([\d.]+)\s+black_end:([\d.]+)", stderr)
        total_black = sum(float(e) - float(s) for s, e in segments)
        meta["black_segments"] = len(segments)
        meta["black_total_s"] = round(total_black, 3)
        if segments:
            checks.append(_check(
                "black_frames", "fail",
                "%d black segment(s), %.2fs total"
                % (len(segments), total_black),
                "intent-failure"))
            for s, e in segments[:3]:
                evidence_requests.append(
                    ("black_frames", (float(s) + float(e)) / 2.0))
        else:
            checks.append(_check("black_frames", "pass",
                                 "no black segments"))

    expected_scenes = plan.get("expected_scenes")
    if isinstance(expected_scenes, int) and expected_scenes > 0:
        cuts = _count_scene_cuts(ffmpeg, video)
        if cuts is None:
            checks.append(_check("scene_count", "uncertain",
                                 "frame decode failed or timed out",
                                 "perception-uncertainty"))
        else:
            scenes = cuts + 1
            meta["scene_cuts"] = cuts
            if scenes == expected_scenes:
                checks.append(_check(
                    "scene_count", "pass",
                    "%d scene(s) as planned" % scenes))
            else:
                checks.append(_check(
                    "scene_count", "fail",
                    "%d scene(s) detected, plan expects %d"
                    % (scenes, expected_scenes),
                    "intent-failure"))

    evidence = []
    if evidence_dir and evidence_requests:
        ev_dir = Path(evidence_dir)
        try:
            ev_dir.mkdir(parents=True, exist_ok=True)
            for check_name, ts in evidence_requests:
                out = ev_dir / ("%s_%.2fs.jpg" % (check_name, ts))
                cap = subprocess.run(
                    [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                     "-ss", "%.2f" % ts, "-i", video,
                     "-frames:v", "1", "-q:v", "3", str(out)],
                    capture_output=True, timeout=30)
                if cap.returncode == 0 and out.is_file():
                    evidence.append({"check": check_name,
                                     "timestamp_s": round(ts, 2),
                                     "path": str(out)})
        except OSError:
            pass

    return checks, meta, evidence


def verdict_of(checks):
    statuses = {c["status"] for c in checks}
    if "fail" in statuses:
        return "fail"
    if "uncertain" in statuses:
        return "needs_review"
    return "pass"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Post-render verification harness (R6)")
    parser.add_argument("video", help="rendered artifact path")
    parser.add_argument("--plan",
                        help="verify plan JSON (declared intent)")
    parser.add_argument("--from-scene-plan",
                        help="scene-plan v2 (motion): derive duration and "
                             "audio expectations from audio_duration_s")
    parser.add_argument("--json", action="store_true",
                        help="print envelope JSON (default true)")
    parser.add_argument("--evidence-dir",
                        help="capture frames at failure timestamps into "
                             "this directory (escalation evidence)")
    args = parser.parse_args(argv)

    def _fail_plan(exc):
        payload = {"ok": False,
                   "error": {"code": "E_PLAN", "message": str(exc)},
                   "result": {"verdict": "fail",
                              "checks": [_check(
                                  "plan", "fail", str(exc),
                                  "infra-failure")]}}
        print(_dumps(_stamp(payload)))
        return 2

    if bool(args.plan) == bool(args.from_scene_plan):
        return _fail_plan(
            "exactly one of --plan or --from-scene-plan is required")

    try:
        if args.from_scene_plan:
            scene = json.loads(
                Path(args.from_scene_plan).read_text(encoding="utf-8"))
            if not isinstance(scene, dict):
                raise ValueError("scene plan must be a JSON object")
            dur = scene.get("audio_duration_s")
            if (not isinstance(dur, (int, float))
                    or isinstance(dur, bool) or dur <= 0):
                raise ValueError(
                    "scene plan audio_duration_s missing or non-positive")
            plan = {"schema_version": 1,
                    "expected_duration_s": float(dur),
                    "duration_tolerance_s": 0.75,
                    "require_audio": True,
                    "derived_from": "scene-plan-v2"}
        else:
            plan = json.loads(
                Path(args.plan).read_text(encoding="utf-8"))
            if not isinstance(plan, dict):
                raise ValueError("plan must be a JSON object")
    except (OSError, ValueError) as exc:
        return _fail_plan(exc)

    checks, meta, evidence = verify(args.video, plan,
                                    evidence_dir=args.evidence_dir)
    verdict = verdict_of(checks)
    result = {"verdict": verdict, "checks": checks,
              "artifact": str(args.video), **meta}
    if evidence:
        result["evidence"] = evidence
    payload = {"ok": verdict == "pass", "result": result}
    payload = _stamp(payload)
    print(_dumps(payload))
    return 0 if verdict == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
