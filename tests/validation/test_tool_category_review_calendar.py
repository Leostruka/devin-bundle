"""ISSUE-07 review calendar and protocol contract."""
import copy
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "data" / "tool-categories.json"
CALENDAR = ROOT / "data" / "tool-category-review-calendar.json"
SCRIPT = ROOT / "scripts" / "check-tool-categories.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("check_tool_categories", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inputs():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    calendar = json.loads(CALENDAR.read_text(encoding="utf-8"))
    extensions = sorted(p.name for p in (ROOT / "extensions").iterdir() if p.is_dir())
    return registry, calendar, extensions


def test_current_review_calendar_is_valid():
    module = load_validator()
    registry, calendar, extensions = inputs()
    assert module.validate(registry, extensions, ROOT, calendar=calendar) == []


def test_validator_detects_missing_pilot_calendar_entry():
    module = load_validator()
    registry, calendar, extensions = inputs()
    calendar = copy.deepcopy(calendar)
    calendar["entries"] = []
    errors = module.validate(registry, extensions, ROOT, calendar=calendar)
    assert any("missing review calendar entry" in error for error in errors)


def test_validator_detects_review_date_mismatch():
    module = load_validator()
    registry, calendar, extensions = inputs()
    calendar = copy.deepcopy(calendar)
    calendar["entries"][0]["due_at"] = "2027-06-08"
    errors = module.validate(registry, extensions, ROOT, calendar=calendar)
    assert any("due_at must match" in error for error in errors)


def test_validator_rejects_null_review_date_without_crashing():
    module = load_validator()
    registry, calendar, extensions = inputs()
    calendar = copy.deepcopy(calendar)
    calendar["entries"][0]["due_at"] = None
    errors = module.validate(registry, extensions, ROOT, calendar=calendar)
    assert any("due_at must be an ISO date" in error for error in errors)


def test_validator_requires_human_arbitration():
    module = load_validator()
    registry, calendar, extensions = inputs()
    calendar = copy.deepcopy(calendar)
    calendar["entries"][0]["human_arbitration_required"] = False
    errors = module.validate(registry, extensions, ROOT, calendar=calendar)
    assert any("human_arbitration_required" in error for error in errors)


def test_protocol_decision_order_is_pinned():
    module = load_validator()
    registry, calendar, extensions = inputs()
    calendar = copy.deepcopy(calendar)
    calendar["protocol"]["decision_order"] = ["benchmarks"]
    errors = module.validate(registry, extensions, ROOT, calendar=calendar)
    assert any("decision_order" in error for error in errors)
