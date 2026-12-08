"""Tests for extensions/media-tools/media_verify.py (R6, design issue 08).

Post-render verification loop: consume a rendered artifact plus the
declared intent (scene plan), run deterministic checks, classify
failures. Oracle independence: never the generator judging itself.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "media-tools" / "media_verify.py"
FFMPEG = shutil.which("ffmpeg")

pytestmark = pytest.mark.skipif(FFMPEG is None, reason="ffmpeg not installed")


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)


def _gen(out, args):
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *args, str(out)],
        check=True, capture_output=True, timeout=60)
    return str(out)


@pytest.fixture
def good_clip(tmp_path):
    """2s color video + sine audio."""
    return _gen(tmp_path / "good.mp4", [
        "-f", "lavfi", "-i", "color=c=red:size=64x64:duration=2:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-pix_fmt", "yuv420p", "-shortest"])


@pytest.fixture
def black_clip(tmp_path):
    """2s all-black video + audio."""
    return _gen(tmp_path / "black.mp4", [
        "-f", "lavfi", "-i", "color=c=black:size=64x64:duration=2:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-pix_fmt", "yuv420p", "-shortest"])


@pytest.fixture
def silent_clip(tmp_path):
    """2s video only, no audio stream."""
    return _gen(tmp_path / "silent.mp4", [
        "-f", "lavfi", "-i", "color=c=blue:size=64x64:duration=2:rate=10",
        "-pix_fmt", "yuv420p"])


@pytest.fixture
def two_scene_clip(tmp_path):
    """color change mid-clip: red 1s then green 1s."""
    return _gen(tmp_path / "twoscene.mp4", [
        "-f", "lavfi",
        "-i", "color=c=red:size=64x64:duration=1:rate=10",
        "-f", "lavfi",
        "-i", "color=c=green:size=64x64:duration=1:rate=10",
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
        "-map", "[v]", "-pix_fmt", "yuv420p"])


def _plan(tmp_path, **kw):
    plan = {
        "schema_version": 1,
        "expected_duration_s": 2.0,
        "duration_tolerance_s": 0.6,
        "expected_scenes": 1,
        "require_audio": True,
    }
    plan.update(kw)
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(plan), encoding="utf-8")
    return str(p)


def test_envelope_shape(good_clip, tmp_path):
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "media-tools"
    assert "checks" in payload["result"]
    assert payload["result"]["verdict"] in ("pass", "fail", "needs_review")


def test_missing_file_fails(tmp_path):
    proc = _run([str(tmp_path / "nope.mp4"), "--plan",
                 _plan(tmp_path), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["result"]["verdict"] == "fail"


def test_corrupt_file_fails(tmp_path):
    bad = tmp_path / "corrupt.mp4"
    bad.write_bytes(b"not a video")
    proc = _run([str(bad), "--plan", _plan(tmp_path), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    classes = [c.get("failure_class") for c in
               payload["result"]["checks"] if c.get("status") == "fail"]
    assert "infra-failure" in classes


def test_valid_clip_passes(good_clip, tmp_path):
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["result"]["verdict"] == "pass"


def test_duration_mismatch_fails(good_clip, tmp_path):
    proc = _run([good_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=9.0), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    assert checks["duration"]["status"] == "fail"
    assert checks["duration"]["failure_class"] == "intent-failure"


def test_missing_audio_fails_when_required(silent_clip, tmp_path):
    proc = _run([silent_clip, "--plan", _plan(tmp_path), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    assert checks["audio_stream"]["status"] == "fail"


def test_black_video_flagged(black_clip, good_clip, tmp_path):
    proc = _run([black_clip, "--plan", _plan(tmp_path), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    assert checks["black_frames"]["status"] == "fail"
    assert proc.returncode != 0
    # control: the good clip must not be flagged
    proc2 = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    checks2 = {c["name"]: c for c in
               json.loads(proc2.stdout)["result"]["checks"]}
    assert checks2["black_frames"]["status"] == "pass"


def test_scene_count_mismatch(two_scene_clip, tmp_path):
    proc = _run([two_scene_clip, "--plan",
                 _plan(tmp_path, expected_scenes=1), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    # either detected as mismatch-fail or honestly uncertain - never a
    # false pass
    assert checks["scene_count"]["status"] in ("fail", "uncertain")


def test_plan_invalid_json_fails(good_clip, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope", encoding="utf-8")
    proc = _run([good_clip, "--plan", str(bad), "--json"])
    assert proc.returncode != 0
    assert json.loads(proc.stdout)["ok"] is False


def test_uncertain_forces_not_pass(good_clip, tmp_path):
    """Any uncertain check must prevent verdict pass (escalate, never
    auto-pass) - oracle discipline from design issue 08."""
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    payload = json.loads(proc.stdout)
    result = payload["result"]
    if any(c["status"] == "uncertain" for c in result["checks"]):
        assert result["verdict"] != "pass"


def test_readonly_input_unchanged(good_clip, tmp_path):
    before = Path(good_clip).read_bytes()
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    assert proc.returncode == 0
    assert Path(good_clip).read_bytes() == before


def _scene_plan(tmp_path, **kw):
    plan = {"version": 2, "audio_duration_s": 2.0, "fps": 30,
            "beats": []}
    plan.update(kw)
    p = tmp_path / "sceneplan.json"
    p.write_text(json.dumps(plan), encoding="utf-8")
    return str(p)


def test_from_scene_plan_pass(good_clip, tmp_path):
    proc = _run([good_clip, "--from-scene-plan",
                 _scene_plan(tmp_path), "--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["result"]["verdict"] == "pass"


def test_from_scene_plan_missing_audio_fails(silent_clip, tmp_path):
    proc = _run([silent_clip, "--from-scene-plan",
                 _scene_plan(tmp_path), "--json"])
    assert proc.returncode != 0
    checks = {c["name"]: c for c in
              json.loads(proc.stdout)["result"]["checks"]}
    assert checks["audio_stream"]["status"] == "fail"


def test_from_scene_plan_duration_mismatch(good_clip, tmp_path):
    proc = _run([good_clip, "--from-scene-plan",
                 _scene_plan(tmp_path, audio_duration_s=9.0), "--json"])
    assert proc.returncode != 0
    checks = {c["name"]: c for c in
              json.loads(proc.stdout)["result"]["checks"]}
    assert checks["duration"]["status"] == "fail"


def test_from_scene_plan_missing_duration_fails(good_clip, tmp_path):
    proc = _run([good_clip, "--from-scene-plan",
                 _scene_plan(tmp_path, audio_duration_s=None), "--json"])
    assert proc.returncode != 0
    assert json.loads(proc.stdout)["ok"] is False


def test_no_plan_source_fails(good_clip):
    proc = _run([good_clip, "--json"])
    assert proc.returncode != 0


def _tts_wav(out_wav, text):
    """Windows SAPI speech synthesis - offline narration fixture."""
    ps = shutil.which("powershell")
    if ps is None:
        pytest.skip("powershell unavailable")
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 0; $s.SetOutputToWaveFile('{}'); "
        "$s.Speak('{}'); $s.Dispose()".format(
            str(out_wav).replace("\\", "\\\\"), text.replace("'", "''")))
    proc = subprocess.run([ps, "-NoProfile", "-Command", script],
                          capture_output=True, timeout=60)
    if proc.returncode != 0 or not Path(out_wav).is_file():
        pytest.skip("SAPI synthesis unavailable")


@pytest.fixture
def narrated_clip(tmp_path):
    """blue video + SAPI narration of the quick-brown-fox sentence."""
    wav = tmp_path / "speech.wav"
    _tts_wav(wav, "the quick brown fox jumps over the lazy dog")
    return _gen(tmp_path / "narrated.mp4", [
        "-f", "lavfi", "-i", "color=c=blue:size=64x64:duration=4:rate=10",
        "-i", str(wav), "-pix_fmt", "yuv420p", "-shortest"])


FOX = "the quick brown fox jumps over the lazy dog"


def test_narration_match_pass(narrated_clip, tmp_path):
    proc = _run([narrated_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=3.4,
                       expected_narration=FOX), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    assert "narration_match" in checks
    assert checks["narration_match"]["status"] == "pass", \
        checks["narration_match"].get("detail")
    assert proc.returncode == 0


def test_narration_mismatch_fails(narrated_clip, tmp_path):
    proc = _run([narrated_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=3.4,
                       expected_narration="quantum entanglement "
                                          "decoherence measurement"),
                 "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    assert checks["narration_match"]["status"] == "fail"
    assert checks["narration_match"]["failure_class"] == "intent-failure"
    assert proc.returncode != 0


def test_narration_check_absent_without_key(good_clip, tmp_path):
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    names = [c["name"] for c in
             json.loads(proc.stdout)["result"]["checks"]]
    assert "narration_match" not in names


def test_narration_no_audio_uncertain(silent_clip, tmp_path):
    proc = _run([silent_clip, "--plan",
                 _plan(tmp_path, expected_narration=FOX), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    if "narration_match" in checks:
        assert checks["narration_match"]["status"] != "pass"


# --- adversarial fixtures: partial failures, not just total ones ---

@pytest.fixture
def mid_black_clip(tmp_path):
    """red 1s -> black 1s -> red 1s: partial dead render."""
    return _gen(tmp_path / "midblack.mp4", [
        "-f", "lavfi", "-i", "color=c=red:size=64x64:duration=1:rate=10",
        "-f", "lavfi", "-i", "color=c=black:size=64x64:duration=1:rate=10",
        "-f", "lavfi", "-i", "color=c=red:size=64x64:duration=1:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
        "-map", "[v]", "-map", "3:a",
        "-shortest", "-pix_fmt", "yuv420p"])


@pytest.fixture
def dropout_clip(tmp_path):
    """loud sine, silent middle 2.5s, loud again: broken narration track."""
    return _gen(tmp_path / "dropout.mp4", [
        "-f", "lavfi", "-i", "color=c=blue:size=64x64:duration=6:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-af", "volume=volume=0:enable='between(t,2,4.5)'",
        "-pix_fmt", "yuv420p", "-shortest"])


def test_mid_video_black_segment_detected(mid_black_clip, tmp_path):
    proc = _run([mid_black_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=3.0), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    assert checks["black_frames"]["status"] == "fail", \
        "partial black segment mid-render must be caught"


def test_audio_dropout_detected(dropout_clip, tmp_path):
    """a loud file with a long silent hole must not pass dead-air checks -
    max_volume alone is blind to dropouts (adversarial red-team case)."""
    proc = _run([dropout_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=6.0), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    audio_checks = {n: c for n, c in checks.items()
                    if n in ("dead_air", "audio_dropouts")}
    assert any(c["status"] == "fail" for c in audio_checks.values()), \
        {n: c.get("detail") for n, c in audio_checks.items()}


def test_continuous_audio_no_false_dropout(good_clip, tmp_path):
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    if "audio_dropouts" in checks:
        assert checks["audio_dropouts"]["status"] == "pass", \
            checks["audio_dropouts"].get("detail")


# --- evidence frames: escalation carries visual proof ---

def test_evidence_frames_on_black_failure(mid_black_clip, tmp_path):
    ev = tmp_path / "evidence"
    proc = _run([mid_black_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=3.0),
                 "--evidence-dir", str(ev), "--json"])
    payload = json.loads(proc.stdout)
    assert payload["result"]["verdict"] == "fail"
    evidence = payload["result"].get("evidence") or []
    assert evidence, "failing checks with temporal info must emit evidence"
    black_ev = [e for e in evidence if e.get("check") == "black_frames"]
    assert black_ev, evidence
    for e in black_ev:
        assert Path(e["path"]).is_file(), e
        assert e["path"].lower().endswith((".jpg", ".jpeg", ".png"))
        assert "timestamp_s" in e


def test_evidence_frames_none_on_pass(good_clip, tmp_path):
    ev = tmp_path / "evidence"
    proc = _run([good_clip, "--plan", _plan(tmp_path),
                 "--evidence-dir", str(ev), "--json"])
    payload = json.loads(proc.stdout)
    assert payload["result"]["verdict"] == "pass"
    assert not payload["result"].get("evidence")


def test_evidence_dir_not_created_without_flag(good_clip, tmp_path):
    proc = _run([good_clip, "--plan", _plan(tmp_path), "--json"])
    assert proc.returncode == 0
    stray = list(tmp_path.glob("**/evidence*"))
    assert not stray


@pytest.fixture
def edge_dropout_clip(tmp_path):
    """silent 0-4s then loud 4-6s: dropout merged into lead-in padding.
    Edge tolerance must not hide holes extending deep into the interior."""
    return _gen(tmp_path / "edgedropout.mp4", [
        "-f", "lavfi", "-i", "color=c=blue:size=64x64:duration=6:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-af", "volume=volume=0:enable='lt(t,4)'",
        "-pix_fmt", "yuv420p", "-shortest"])


def test_edge_connected_dropout_detected(edge_dropout_clip, tmp_path):
    """a silence starting inside lead-in tolerance but extending 3.5s
    into the interior must be flagged - clipping, not skipping."""
    proc = _run([edge_dropout_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=6.0), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    if "audio_dropouts" not in checks:
        pytest.skip("no audio checks emitted")
    assert checks["audio_dropouts"]["status"] == "fail",         "edge-connected interior hole must be caught: %s" %         checks["audio_dropouts"].get("detail")


@pytest.fixture
def normal_leadin_clip(tmp_path):
    """brief lead-in silence (0.3s) then continuous loud audio:
    must NOT false-positive."""
    return _gen(tmp_path / "leadin.mp4", [
        "-f", "lavfi", "-i", "color=c=blue:size=64x64:duration=6:rate=10",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-af", "volume=volume=0:enable='lt(t,0.3)'",
        "-pix_fmt", "yuv420p", "-shortest"])


def test_normal_leadin_no_false_positive(normal_leadin_clip, tmp_path):
    proc = _run([normal_leadin_clip, "--plan",
                 _plan(tmp_path, expected_duration_s=6.0), "--json"])
    payload = json.loads(proc.stdout)
    checks = {c["name"]: c for c in payload["result"]["checks"]}
    if "audio_dropouts" in checks:
        assert checks["audio_dropouts"]["status"] == "pass",             "normal lead-in padding must not fail: %s" %             checks["audio_dropouts"].get("detail")
