# Project rules

## Project context

Read `.devin/CONTEXT.md` before changing bundle behavior, declarations, installation, export, hooks, or skills.

Treat root files as distribution artifacts. Keep project-specific agent context under `.devin/`.

## Agent skills

### Issue tracker

Issues live as Markdown under `.devin/scratch/`. See `.devin/agents/issue-tracker.md`.

### Triage labels

Use the canonical local status vocabulary. See `.devin/agents/triage-labels.md`.

### Domain docs

This is a single-context repository. See `.devin/agents/domain.md`.

## Verification

Run `python audit.py` and `python -m pytest` before committing. `pytest.ini` intentionally excludes `tests/held-out` from recursive collection; when validating guardrails/evidence claims or before pushing, also run `python -m pytest tests/held-out -q -n auto --dist loadfile` (the CI validation command is `python -m pytest tests -q -n auto --dist loadfile`).

Docs created after 2026-12-01 must carry a `validated_by:` header line after the H1 naming the test file(s) covering their claims, or explicitly `validated_by: none (prose-only)`. Existing docs are grandfathered.

Run the platform exporter in dry-run mode when changing exported bundle resources: `bash export.sh --dry-run` from Git Bash/WSL or `pwsh -File export.ps1 -DryRun` from PowerShell.

## Security and project hygiene

- Never output or log secrets, API keys, passwords, tokens, or private keys.
- Never commit secrets to the repository. If a secret is exposed, warn and ask for rotation.
- Treat user input as untrusted; validate and sanitize before use.
- CLI contract conventions (audit checks [36]-[38]/[44]/[45] enforce): tools emitting `{"ok": false}` envelopes must exit non-zero; user-named output paths (`--out`/`-o`/`dst`) must refuse to overwrite existing files; all text-mode I/O must pin UTF-8 - `subprocess text=True` calls get `encoding="utf-8", errors="replace"`, and `Path.read_text()/write_text()`/`open()` get `encoding="utf-8"` (Windows cp1252 decode corrupts non-ASCII). No stdlib APIs newer than the 3.11 floor (`read_text(newline=)` is 3.13+, `itertools.batched`/`Path.walk` are 3.12+).
- Envelope v2 (`.devin/docs/CLI-CONTRACT.md`): agent-facing JSON CLIs route stdout through `_dumps`/`_stamp` - `api_version: 2` + `meta.answered_by {bundle, wrapper}`, bundle version from nearest ancestor `manifest.json` with `"name"`. New emitters: copy the trio + add a PROBES row in `tests/test_envelope_contract_v2.py` (subprocess probe, offline argv).
