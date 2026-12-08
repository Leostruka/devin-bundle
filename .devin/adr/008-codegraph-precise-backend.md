# ADR 008: tree-sitter precise backend for code-graph, opt-in adoption
validated_by: tests/test_codegraph_precise.py, tests/test_codegraph_bench.py

## Status

Accepted (2026-12-08) - adoption as default deferred to user decision

## Context

`extensions/code-graph` regex/FTS baseline answers structural queries
(symbols/refs/files/outline) but has two structural blindnesses,
verified empirically:

1. refs is module-level only: import edges store module names, so
   symbol-level queries (`refs bind`, `refs iter_files`,
   `refs free_window_expiry`) return empty despite widespread real
   usage in dozens of files.
2. symbols fuzzy-token matching produces noise rows: aggregate
   precision 0.302 over the 11-task curated bench.

The R4/Trail-Code thesis asked whether a syntactic backend reduces
wrong-file edits. Media-osint recommendation R7 commissioned a
benchmark before any adoption.

## Decision

Add `extensions/code-graph/precise.py`, a tree-sitter backend
(tree-sitter 0.27, tree-sitter-python 0.25, first non-stdlib dependency
class in this extension), exposed opt-in via
`query.py --engine precise` on symbols/refs. The regex engine stays
default; both coexist behind the same CLI.

Key semantics:

- definitions carry qualified names (class nesting)
- refs covers all non-import syntactic references: calls, attribute
  access, callback arguments, return values, assignment aliases,
  decorators. Imports, definition names, and keyword-argument left
  sides are excluded. Parameter names are indistinguishable from
  references without scope resolution - documented noise boundary.
- persistent incremental cache keyed by file mtime+size AND an
  automatic extractor-version hash (inspect.getsource + sha256), so
  logic upgrades force rebuild without manual version discipline
- missing root fails loud with the same error contract as the regex
  path

## Evidence

Bench `.devin/evals/codegraph/bench.json` (11 tasks, gold curated
against ground truth in three waves - the precise engine itself caught
five curation errors, self-demonstrating the precision thesis):

- baseline macro P0.302 R0.455; precise macro P1.000 R1.000
- cost: index build 2.26s vs 0.33s; warm query latency 0.26s vs 0.11s
- token proxy: output bytes ratio 1.04x cheaper aggregate, and precise
  bytes are correct-result bytes while baseline bytes concentrate in
  noise rows and empty-result iterations

Adversarial probing same-day found and fixed four defects before they
reached production use: call-only refs blindness, missing extractor
cache invalidation, silent missing-root (with makedirs side effect
creating typo'd paths), and bench harness measuring library internals
instead of the production consumer path.

## Consequences

- Agents gain real caller discovery for refactoring safety; the
  discovery surface documents `--engine precise` in
  skills/skill-discovery.
- Adoption as default is explicitly a user decision (decision brief
  2026-12-08): evidence is complete, but default-switching affects
  every agent. Recommendation recorded: one week opt-in usage, then
  decide with adoption data.
- Python-only scope; JS/TS expansion is a separate future decision.
- The dependency addition triggered the three-part compliance cascade
  (requirements pin, PIP_TO_IMPORT normalization, envelope stamping),
  all enforced by fail-loud lanes.
