"""Mutation testing operators for agent hooks/scripts.

Injects controlled bugs into source files and verifies that the test suite
detects them. A test that passes both with and without the bug is "weak"
(mutation score below threshold).

Source: CodeAssay (arXiv:2608.03535v1, 2026)
  - Mutation-based test-suite validation
  - Hidden tests + mutation testing increased model spread from 11.9pp to 23.7pp
  - Mutation score target: >=80% (CodeAssay achieved 82.6%)

Usage:
    from _helpers.mutation import MutationContext, assert_killed
    with MutationContext("scripts/behavioral-nudge.py", remove_print) as m:
        # test runs against the mutated file
        assert_killed(m, test_fn)
"""
from __future__ import annotations
import os
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, List, Optional


@dataclass
class MutationResult:
    name: str
    file: str
    killed: bool = False
    error: Optional[str] = None


@dataclass
class MutationRegistry:
    results: List[MutationResult] = field(default_factory=list)

    def add(self, result: MutationResult) -> None:
        self.results.append(result)

    def mutation_score(self) -> float:
        if not self.results:
            return 0.0
        killed = sum(1 for r in self.results if r.killed)
        return killed / len(self.results)


@contextmanager
def mutation(file_path: str, mutator: Callable[[str], str],
             name: str = ""):
    """Copy the target into a tempdir, mutate the COPY, yield the result.

    Never writes to the real file: xdist workers mutating the same script
    concurrently collided on the shared .mutation-backup path - the second
    finisher found the backup already removed and the real file stayed
    mutated (behavioral-nudge.py reduced to a stub in the working tree,
    2026-12-01). Crash mid-mutation corrupted the tree the same way.
    `.file` on the yielded result is the mutant copy path; test_fn must
    exercise THAT path.
    """
    abs_path = os.path.abspath(file_path)
    label = name or mutator.__name__
    with tempfile.TemporaryDirectory() as td:
        copy_path = os.path.join(td, os.path.basename(abs_path))
        shutil.copy2(abs_path, copy_path)
        # Mutated scripts run from the tempdir. Copy sibling modules so
        # `sys.path.insert(0, dirname(__file__))` imports (e.g. `_hookrun`)
        # resolve exactly as they do for the real script.
        source_dir = os.path.dirname(abs_path)
        for sibling in os.listdir(source_dir):
            sibling_path = os.path.join(source_dir, sibling)
            if sibling.endswith(".py") and os.path.isfile(sibling_path):
                sibling_copy = os.path.join(td, sibling)
                if os.path.abspath(sibling_path) != abs_path:
                    shutil.copy2(sibling_path, sibling_copy)
        with open(copy_path, "r", encoding="utf-8") as f:
            original = f.read()
        mutated = mutator(original)
        with open(copy_path, "w", encoding="utf-8") as f:
            f.write(mutated)
        yield MutationResult(name=label, file=copy_path)


# --- Common mutators ---

def mut_remove_print(content: str) -> str:
    """Remove all print() calls — simulates a hook that silently does nothing.

    Handles both single-line and multi-line print statements.
    """
    import re
    # Match print( ... ) including multi-line calls
    return re.sub(r"print\s*\(", "# MUTED: print(", content)


def mut_remove_exit_code(content: str) -> str:
    """Replace sys.exit(2) with sys.exit(0) — simulates a gate that never blocks."""
    return content.replace("sys.exit(2)", "sys.exit(0)")


def mut_remove_json_output(content: str) -> str:
    """Remove json.dumps output — simulates a hook that doesn't emit its payload."""
    import re
    return re.sub(r"print\s*\(\s*json\.dumps\s*\(", "# MUTED: print(json.dumps(", content)


def mut_invert_condition(content: str) -> str:
    """Invert the first if-condition — simulates wrong logic."""
    import re
    return re.sub(r"if\s+\(", "if not (", content, count=1)


def mut_empty_function(content: str) -> str:
    """Replace function body with `pass` — simulates a no-op hook."""
    import re
    # Replace the body of `def main():` with just `pass`
    pattern = r"(def\s+main\s*\([^)]*\)\s*:)(.*?)(?=\ndef\s|\Z)"
    return re.sub(pattern, r"\1\n    pass\n", content, flags=re.DOTALL)


MUTATORS = [
    mut_remove_print,
    mut_remove_exit_code,
    mut_remove_json_output,
    mut_invert_condition,
    mut_empty_function,
]


def run_mutation_suite(file_path: str, test_fn: Callable[[], bool],
                       mutators: Optional[List[Callable]] = None) -> MutationRegistry:
    """Run all mutators against a file and record which are killed by test_fn.

    `test_fn(mutant_path)` should return True if the mutation is detected
    (killed). It MUST exercise the mutant copy at the given path, never the
    real file. Returns a registry with mutation score.
    """
    registry = MutationRegistry()
    for mutator in (mutators or MUTATORS):
        try:
            with mutation(file_path, mutator) as result:
                result.killed = bool(test_fn(result.file))
                registry.add(result)
        except Exception as e:
            registry.add(MutationResult(
                name=mutator.__name__, file=file_path, killed=False, error=str(e)
            ))
    return registry


def assert_mutation_score(file_path: str, test_fn: Callable[[], bool],
                          threshold: float = 0.8,
                          mutators: Optional[List[Callable]] = None) -> None:
    """pytest helper: assert mutation score >= threshold."""
    registry = run_mutation_suite(file_path, test_fn, mutators)
    score = registry.mutation_score()
    failed = [r.name for r in registry.results if not r.killed]
    assert score >= threshold, (
        f"Mutation score {score:.0%} < {threshold:.0%} threshold. "
        f"Surviving mutants: {failed}"
    )
