"""ci.yml contract — path filter exists and classifies correctly (#487).

Text/regex checks only: the runner image has no PyYAML, and the
contract under test is structural (job blocks + needs/if lines)."""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..")
WF = os.path.join(ROOT, ".github", "workflows", "ci.yml")

DOC_RE = re.compile(
    r"^docs/|^\.devin/(docs|issues|scratch|research|ledgers|plans|evals"
    r"|goals|metrics|approvals)/|\.md$|^manifest\.json$")

def _job_block(text, name):
    m = re.search(
        r"^  %s:\n(?:    .*\n|      .*\n|        .*\n|          .*\n)+"
        % re.escape(name), text, re.M)
    return m.group(0) if m else ""


def _doc_only(paths):
    return all(DOC_RE.search(p) for p in paths)


def test_workflow_has_changes_job_and_gates():
    text = open(WF, encoding="utf-8").read()
    assert re.search(r"^  changes:\n", text, re.M)
    assert "changes.outputs.code" in text
    for job in ("test", "rust", "install"):
        block = _job_block(text, job)
        assert "needs: changes" in block, job
        assert re.search(r"if:.*changes\.outputs\.code", block), job


def test_doc_filter_classification():
    assert _doc_only(["docs/a.md", "CHANGELOG.md", "manifest.json",
                      ".devin/scratch/x/t.json"])
    assert _doc_only([".devin/issues/12.md"])
    assert not _doc_only(["scripts/x.py"])
    assert not _doc_only(["docs/a.md", "tests/test_x.py"])
    # the classic trap: leading dot must not be stripped
    assert _doc_only([".devin/docs/STATE.md"])
    assert not _doc_only([".github/workflows/ci.yml"])


def test_ci_aggregator_accepts_skipped():
    s = open(WF, encoding="utf-8").read()
    assert "'skipped'" in s  # docs-only PRs leave needs skipped, not failed


def test_merge_group_trigger_present():
    """Merge queue (#502) runs the required `ci` check on merge_group
    events — without this trigger queued merges stall forever."""
    s = open(WF, encoding="utf-8").read()
    assert re.search(r"^  merge_group:\s*$", s, re.M)


def test_held_out_suite_runs_as_separate_ci_gate():
    """pytest.ini intentionally excludes held-out from recursive `tests`
    collection; CI must therefore run that anti-overfitting suite explicitly."""
    s = open(WF, encoding="utf-8").read()
    validation = "python -m pytest tests -q -n auto --dist loadfile"
    held_out = "python -m pytest tests/held-out -q -n auto --dist loadfile"
    assert validation in s
    assert held_out in s
    assert s.index(validation) < s.index(held_out)
