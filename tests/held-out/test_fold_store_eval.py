"""Held-out probes for selective fold retrieval."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = (Path(__file__).resolve().parents[2] / "skills" / "context-hygiene" /
          "scripts" / "fold_store.py")


@pytest.fixture
def store(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("fold_store_eval", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "STORE", str(tmp_path / "folds"))
    return mod


def test_fold_retrieval_is_line_addressable_without_full_restore(store):
    lines = [f"ordinary context line {n}" for n in range(1, 101)]
    lines[39] = "needle: exact recovery detail"
    content = "\n".join(lines) + "\n"
    store.save("long-context", "hundred-line context", content)

    hits = store.grep("needle")
    assert len(hits) == 1
    assert hits[0]["matches"] == [
        {"line": 40, "excerpt": "needle: exact recovery detail"}]

    excerpt = store.unfold("long-context", start_line=39, end_line=41)
    assert excerpt == ("ordinary context line 39\n"
                       "needle: exact recovery detail\n"
                       "ordinary context line 41\n")
    assert len(excerpt) < len(content) // 4
