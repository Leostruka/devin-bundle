---
name: cli-compatibility-alignment
description: Use when the installed Devin CLI version diverges from validated_cli_version in data/bundle-identity.json - inspect the changelog, probe the binary empirically, update DEVIN-CLI-COMPATIBILITY.md and validation tests, and bump only after green evidence.
triggers: [model]
---

# cli-compatibility-alignment

Authored from the real 3000.15.14 -> 3000.16.11 alignment episode (commit `4c85f0d`, 2026-12-02). The bump is the LAST step, never the first: evidence first, doc second, version pin last.

## Procedure

1. **Detect and scope.** Compare `devin version` against `validated_cli_version` in `data/bundle-identity.json`. List every intermediate stable minor between the two; the target version's capabilities section must cover all of them.

2. **Gather release evidence.** Read the live stable changelog for the target and intermediate versions. The packaged changelog inside the installed distribution can lag the release; when it does, say so in the doc and ground contract statements in binary diffs and local probes instead of prose release notes.

3. **Probe the installed binary empirically.** Do not trust changelog prose for contract surfaces. Minimum probe set, all outputs saved under `.devin/scratch/cli-<version>-probe/`. For the mechanical CLI surface capture, run `python scripts/cli-release-probe.py --out .devin/scratch/cli-<version>-probe --version-label <version>` first and inspect `surface-probe-summary.json`; hook-session/model probes remain separate explicit evidence steps because the runner deliberately does not automate them:
   - Hook stdin capture: register a capture hook for every lifecycle event in an isolated scratch project's `.devin/hooks.v1.json`, run a short non-interactive session, record the exact field sets per event (payload shape IS the contract; e.g. `tool_use_id` presence, `UserPromptSubmit.source`).
   - Packaged docs diff: byte-compare the old and new packaged docs trees; byte-identical hook/sandbox/permissions/subagent docs mean no contract drift regardless of changelog volume.
   - CLI surface: `devin doctor`, `devin models list` (free-window check on pinned models), `devin ls --format json` (object shape), `devin skills list`, `devin rules list`, `devin mcp list --json`, `devin completion --help`; record exit codes.
   - Permission/sandbox edges: `--permission-mode auto` acceptance, `autonomous` without `--sandbox` must exit 1 before session start, sandbox prerequisites on the host OS.
   - `devin -p` piped stdin behavior (callee integrations depend on it).

4. **Write the doc update** in `.devin/docs/DEVIN-CLI-COMPATIBILITY.md`, following its own maintenance rule:
   - New `## <version> capabilities` section with the capability table. Decision vocabulary: `adopted (passive)` for behavior requiring no config, `documented` for user-facing surfaces with nothing to configure, `not adopted` with a rationale, `not applicable` for surfaces with no bundle consumer.
   - Re-verify every prior adoption decision against the probes; note explicitly whether any carried decision required reversal (usually none).
   - Stamp every section header with `(verified <date>, CLI <version>)`.
   - Update the `validated_by:` header to name the new test file.
   - Close with the empirical evidence list (probe outputs, capture paths, validation commands and counts).

5. **Add the validation test** `tests/validation/test_cli_<version_with_underscores>_compatibility.py`. Copy forward the invariants that still hold (free-primary model policy, hook payload acceptance, SessionEnd registration, plugin isolation). Never delete the prior version's test file; versioned test files accumulate as a regression ladder.

6. **Bump the pin** in `data/bundle-identity.json` only now.

7. **Validate before declaring done:**
   - `python -m pytest tests/validation/test_cli_<version>_compatibility.py tests/validation/test_cli_contract_doc.py -q` green (include the prior version file too).
   - `python audit.py` with 0 errors. Check [41] enforces that the doc names the current `validated_cli_version`.
   - `export.ps1 -DryRun` (or `.sh`) clean.
   - `python scripts/managed-reconcile.py` to sync live copies and counts in one pass.

## Pitfalls

- Bumping `bundle-identity.json` before the doc and tests are green reverses the evidence chain; audit check 41 will pass vacuously while nothing was verified.
- Renaming or editing prior versioned test files destroys the regression ladder; add, never replace.
- A capability with no bundle config surface is still a row in the table. `documented`/`adopted (passive)` entries are what make the next alignment cheap.
