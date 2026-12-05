"""Held-out probes for rendered heading-rhythm thresholds."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_rendered_heading_rhythm import simple_fixture, check


def test_crowded_threshold_requires_three_quarters_and_twelve_px_deficit():
    assert len(check(simple_fixture(count=2, above=28, below=40))) == 2
    assert check(simple_fixture(count=2, above=30, below=40, prose=False)) == []
    assert check(simple_fixture(count=2, above=29, below=40, prose=False)) == []
    assert check(simple_fixture(count=2, above=28, below=39, prose=False)) == []


def test_below_bounds_are_exclusive_in_practice():
    assert len(check(simple_fixture(count=2, above=6, below=6, prose=True))) == 2
    assert check(simple_fixture(count=2, above=5, below=5, prose=True)) == []
    assert len(check(simple_fixture(count=2, above=8, below=160))) == 2
    assert check(simple_fixture(count=2, above=8, below=161)) == []
