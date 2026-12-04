"""Held-out skill-selection precision/recall fixture.

The fixture labels were user-approved before implementation. This test is a
contract against overfitting claims: discovery improvements must increase
expected-skill recall without filling the scarce hint budget with forbidden
or unapproved noise.
"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "skill-selection-eval.json"
PICKER = ROOT / "scripts" / "skill-picker.py"


def _load_picker():
    spec = importlib.util.spec_from_file_location("skill_picker_heldout", PICKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rows():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8-sig"))
    picker = _load_picker()
    rows = []
    for case in fixture["cases"]:
        hits = picker.pick_skill_details(case["prompt"], manifest["skills"])
        names = [hit["name"] for hit in hits]
        expected = set(case.get("expected_top3", []))
        acceptable = set(case.get("acceptable_top3", []))
        rows.append((case, names, expected, acceptable))
    return fixture, manifest, rows


def test_skill_selection_expected_names_exist():
    fixture, manifest, _rows_unused = _rows()
    names = {skill["name"] for skill in manifest["skills"]}
    missing = {}
    for case in fixture["cases"]:
        wanted = set(case.get("expected_top1", [])) | set(case.get("expected_top3", []))
        absent = sorted(wanted - names)
        if absent:
            missing[case["id"]] = absent
    assert missing == {}


def test_skill_selection_recall_precision_and_forbidden_hits():
    _fixture, _manifest, rows = _rows()
    failures = []
    for case, names, expected, acceptable in rows:
        expected_top1 = set(case.get("expected_top1", []))
        forbidden = set(case.get("forbidden_top3", []))
        allowed = expected | acceptable
        if expected_top1 and (not names or names[0] not in expected_top1):
            failures.append(f"{case['id']}: top1 {names[:1]} not in {sorted(expected_top1)}")
        if not any(name in expected for name in names[:3]):
            failures.append(f"{case['id']}: no expected top3 hit in {names}")
        forbidden_hits = [name for name in names[:3] if name in forbidden]
        if forbidden_hits:
            failures.append(f"{case['id']}: forbidden hits {forbidden_hits}")
        noise = [name for name in names[:3] if name not in allowed]
        if noise:
            failures.append(f"{case['id']}: noise hits {noise}")
    assert failures == []
