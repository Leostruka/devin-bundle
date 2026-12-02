"""Pin: tests must not depend on gitignored runtime paths in the real tree.

Reproduced failure 2026-12-02: test_seed_proposal_is_machine_readable read
.devin/scratch/skill-maturity-seed.json - green locally (file exists on the
author machine), red on every CI platform because .devin/scratch is
gitignored and absent from the checkout. Local-green/CI-red is the worst
test class: it false-confirms at exactly the moment of push.

Rule: os.path.join(ROOT, ...) / Path references in test files must not
resolve into gitignored runtime locations (.devin/scratch, .devin/state,
.devin/ledgers, .devin/research). Fixtures belong in tmp_path or in
tracked data/ or tests/fixtures/.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# gitignored runtime locations that CI checkouts never have
RUNTIME_SEGMENTS = (
    os.sep.join((".devin", "scratch")),
    os.sep.join((".devin", "state")),
    os.sep.join((".devin", "ledgers")),
    os.sep.join((".devin", "research")),
)
# posix-style variants for string literals in source
RUNTIME_LITERALS = (
    '.devin/scratch', '.devin/state', '.devin/ledgers', '.devin/research',
    '".devin", "scratch"', '".devin", "state"', '".devin", "ledgers"',
    '".devin", "research"',
)


def _test_files():
    for base in ("tests",):
        for path in sorted((ROOT / base).rglob("test_*.py")):
            yield path


def test_no_runtime_path_literals_in_tests():
    offenders = []
    for path in _test_files():
        if path.name == "test_no_gitignored_runtime_deps.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            # tmp_path fixture construction is the correct pattern - lines
            # joining under tmp_path are fine even when they mention the
            # segments, because the fixture tree is built by the test.
            if "tmp_path" in line:
                continue
            for lit in RUNTIME_LITERALS:
                # The failure class is opening real-tree files: require the
                # ROOT anchor in the same statement. Bare path strings passed
                # as input data to functions under test (gate probes, path
                # classifiers) are not file access and do not match.
                if lit in line and "ROOT" in line:
                    offenders.append(
                        "{}:{}: {}".format(path.name, lineno, stripped[:80]))
    assert not offenders, (
        "tests referencing gitignored runtime paths (CI-red class):\n"
        + "\n".join(offenders))


def test_seed_artifact_is_tracked():
    """The governance seed must live in tracked data/ (regression pin for
    the 2026-12-02 incident)."""
    assert (ROOT / "data" / "skill-maturity-seed.json").is_file()
