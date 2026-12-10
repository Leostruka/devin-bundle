import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MEDIA = ROOT / ".devin" / "research" / "media-osint-20261210"


def test_media_osint_pipeline_counts_are_complete():
    inventory = json.loads((MEDIA / "inventory.json").read_text(encoding="utf-8"))
    assert inventory["ok"] is True
    assert inventory["count"] == 32
    assert inventory["video_count"] == 32

    source_map = json.loads((MEDIA / "source_map.json").read_text(encoding="utf-8"))
    assert source_map["input_count"] == 33
    assert source_map["duplicate_input_count"] == 1
    assert source_map["download_count"] == 32
    assert source_map["ok"] is True

    frames = json.loads((MEDIA / "frames-report.json").read_text(encoding="utf-8"))
    assert frames["ok"] is True
    assert frames["count"] == 32
    assert frames["sheet_count"] == 65
    assert frames["error_count"] == 0

    asr = json.loads((MEDIA / "asr-batch-report.json").read_text(encoding="utf-8"))
    assert asr["ok"] is True
    assert asr["count"] == 32
    assert asr["ok_count"] == 32
    assert asr["timeout_count"] == 0
    pt = json.loads((MEDIA / "asr-pt-batch-report.json").read_text(encoding="utf-8"))
    assert pt["ok"] is True
    assert pt["count"] == 9

    assert len(list((MEDIA / "cards").glob("*.md"))) == 32
    assert len(list((MEDIA / "frames").glob("*.notes.md"))) == 32
    transcripts = list((MEDIA / "transcripts").glob("*.json"))
    assert len([p for p in transcripts if not p.name.endswith(".pt.json")]) == 32
    assert len(list((MEDIA / "transcripts").glob("*.pt.json"))) == 9


def test_media_osint_research_docs_carry_validation_headers():
    authored = [
        MEDIA / "bundle-implications.md",
        MEDIA / "captions.md",
        MEDIA / "external-verification.md",
        MEDIA / "pt-language-comparison.md",
        MEDIA / "run-state.md",
        MEDIA / "source-briefs.md",
        MEDIA / "verify.md",
    ]
    authored += sorted((MEDIA / "cards").glob("*.md"))
    authored += sorted((MEDIA / "frames").glob("*.notes.md"))
    assert len(authored) == 71
    for path in authored:
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith("#"), path
        assert lines[1].startswith("validated_by:"), path


def test_media_osint_synthesis_keeps_claims_conservative():
    implications = (MEDIA / "bundle-implications.md").read_text(encoding="utf-8")
    assert "untrusted inputs" in implications
    assert "Do not mark this as a tool adoption" in implications
    assert "vendor-reported" in implications
    assert "Do not claim local support" in implications
    assert "contract-plus-critic" in implications

    verify = (MEDIA / "verify.md").read_text(encoding="utf-8")
    assert "Effective sources: 32" in verify
    assert "Downloaded videos: 32/32" in verify
    assert "Contact-sheet groups: 32/32, 65 sheet files total" in verify
    assert "Cards: 32/32" in verify
    assert "not reproduced" in verify

    run_state = (MEDIA / "run-state.md").read_text(encoding="utf-8")
    assert "artifact_validation PASS" in run_state
    assert "`inventory.json`, `links.txt`, `source-briefs.md`" in run_state
