import datetime
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).parents[2]


def load_context_pressure():
    spec = importlib.util.spec_from_file_location(
        "context_pressure", ROOT / "scripts" / "context-pressure.py")
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    return cp


def load_registry():
    return json.loads((ROOT / "data" / "bundle-models.json").read_text(encoding="utf-8-sig"))


def test_account_context_records_verified_pro_plan():
    registry = load_registry()
    account = registry.get("account_context", {})
    assert account.get("tier") == "pro"
    assert account.get("plan") == "Pro"
    assert account.get("verified_at") == "2026-12-09T09:27:14Z"
    assert account.get("verification_command") == "devin auth status"


def test_swe_2_1_entries_keep_promo_facts_and_declare_plan_inclusion():
    registry = load_registry()
    models = {m["id"]: m for m in registry["models"]}
    for mid in ("swe-2-1-low", "swe-2-1-medium", "swe-2-1",
                "swe-2-1-high", "swe-2-1-xhigh", "swe-2-1-max"):
        entry = models[mid]
        assert entry["free_until"] == "2026-12-08", mid
        assert entry["free_tier_permanent"] is False, mid
        assert {"pro", "max", "teams"}.issubset(set(entry.get("free_on_plans", []))), mid


def test_account_aware_free_resolution_preserves_legacy_default():
    cp = load_context_pressure()
    first_post_promo = datetime.datetime(2026, 12, 9, 0, 0, tzinfo=datetime.timezone.utc)
    assert cp.is_currently_free("swe-2-1-max", first_post_promo) is False
    assert cp.is_currently_free("swe-2-1-max", first_post_promo, account_tier="pro") is True
    assert cp.is_currently_free("swe-2-1-max", first_post_promo, account_tier="Devin Pro") is True
    assert cp.is_currently_free("swe-2-1-max", first_post_promo, account_tier="trial") is False
