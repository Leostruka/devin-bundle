# Ratchet gate

validated_by: tests/test_ratchet_check.py

`scripts/ratchet-gate.py` is an opt-in manual/CI gate for legacy violation budgets. Here, a ratchet means a numeric budget that can move only in the improvement direction. Existing violations are allowed at their recorded baseline, improvements can tighten the budget, and regressions fail.

The gate is not wired into hooks. Run it manually or from CI:

```bash
python scripts/ratchet-gate.py --check
python scripts/ratchet-gate.py --update
python scripts/ratchet-gate.py --refresh
```

## Config

The default config is `.devin/ratchets.json`:

```json
{
  "version": 1,
  "metrics": [
    {
      "name": "legacy-file-lines",
      "collector": "file-lines",
      "path": "src/legacy.py",
      "baseline": 900,
      "direction": "decrease",
      "owner": "team-or-person"
    },
    {
      "name": "lint-violations",
      "collector": "command",
      "command": ["python", "tools/count_lint_violations.py"],
      "baseline": 17,
      "direction": "decrease",
      "owner": "team-or-person",
      "timeout_seconds": 30
    }
  ]
}
```

Required metric fields:

| Field | Meaning |
|---|---|
| `name` | Stable, unique metric name. |
| `collector` | `file-lines` or `command`. |
| `baseline` | Last accepted numeric measurement. Missing or `null` baselines fail normal checks. |
| `direction` | `decrease` means lower is better; `increase` means higher is better. Violation and line counts normally use `decrease`. |
| `owner` | Person or team accountable for the budget. |

`file-lines` requires `path`, resolved relative to `--root`. It counts lines in that one declared file.

`command` requires `command` and runs it in `--root`. A string command uses the platform shell; a string list executes directly without a shell. Stdout must be exactly one numeric literal. Nonzero exit, timeout, or extra output is a collector error. Treat the config as executable code and do not put secrets in commands.

## Modes

| Mode | Write behavior | Failure behavior |
|---|---|---|
| `--check` (default) | Never writes. | Fails on worsening, missing baselines, or collector errors. Improvement passes but does not rewrite the baseline. |
| `--update` | Writes each improved baseline, even when another metric fails. | Worsened and missing-baseline metrics still fail. Regressions are never rewritten. |
| `--refresh` | Writes current measurements as baselines, including regressions. | Collector errors still fail. Use only for initial capture or an explicit reset decision. |

Exit codes: 0 pass, 1 ratchet failure or missing baseline, 2 config, collector, or persistence error. JSON stdout uses envelope v2. Any `{"ok": false}` result exits nonzero.

Baseline writes are audit-logged to `.devin/ledgers/ratchet-gate.jsonl` unless `--ledger` selects another path. Each entry records mode, metric, owner, direction, old baseline, and new baseline.

## Migrating a legacy repository

1. Add `.devin/ratchets.json` with only the legacy metrics the project has agreed to improve. Do not adopt a universal file-length limit.
2. Run `python scripts/ratchet-gate.py --refresh` once. This initial baseline is a measurement of the current state, not approval of that state.
3. Review and commit the measured config with the migration change.
4. Run `python scripts/ratchet-gate.py --check` in CI or release checks.
5. After cleanup, run `python scripts/ratchet-gate.py --update` locally and commit the improved baselines with the cleanup.
6. Use `--refresh` after a regression only when the owner deliberately resets the budget. The refresh is ledgered, but the reason belongs in the commit or issue.

The bundle's `.devin/ratchets.json` is a narrow example and manual dogfood config. It covers declared files and counts only; it does not change `file-size-guard.py` or enable a blocking hook.
