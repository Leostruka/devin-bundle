# DRS blueprint spec - devin-bundle

validated_by: tests/test_cloud_automation_assets.py

Issue #456. Updated 2026-12-27 after a fresh entitlement probe. The older
`Organization not found` result is point-in-time evidence, not current truth.
On 2026-12-27 the local probe reported DRS entitled and `blueprint-list` rc0.
Only a `Leostruka/Backup-email` blueprint was visible; no `devin-bundle`
blueprint existed yet.

## Source of truth

The git-backed blueprint source is `.devin/blueprint.yaml` at the repository
root. It uses the documented blueprint sections:

- `initialize`: Python, Node.js, ffmpeg, Rust, Cargo, and GitHub CLI setup.
- `maintenance`: pinned Python validation dependencies and a non-secret staged
  live home under the user cache, isolated from the real Devin config home and
  used only for meaningful export dry-run validation.
- `knowledge`: validation, held-out, audit, export dry-run, and Rust commands.
- `runs-on`: default Linux platform.

The old draft keys `system_dependencies`, `setup_commands`, and a declarative
`secrets` list are not the documented schema and must not be used.

## Scope decision

The blueprint is intentionally test-oriented, not a full replica of the local
Windows desktop. It does not preinstall every extension venv or multi-GB model
cache. The daily cloud improvement loop needs repository tests, audit, export
validation, and small script work. Heavy GUI, media-generation, and local-model
dependencies remain opt-in work inside a specifically scoped session.

## Security constraints

1. Never embed secrets in blueprint YAML.
2. Never place `credentials.toml` or private keys in the image.
3. Use organization or repository secrets only when a task requires them, then
   reference them by environment variable name.
4. Prefer no secrets for the daily self-improvement pilot.
5. Do not reuse or scrape local CLI credentials.

## Rollout verification plan

1. Merge `.devin/blueprint.yaml` to the default branch.
2. Add or sync `Leostruka/devin-bundle` in Settings > Environment > Blueprints.
3. Confirm the blueprint source is Git-backed and records the expected commit.
4. Trigger a snapshot build.
5. If the build fails, read the failing step, fix the blueprint, sync, and
   rebuild. Do not create a parallel database-only variant unless git-backed
   mode is unavailable.
6. Run a small cloud probe in the correct repository.
7. Verify `python --version`, `node --version`, `gh auth status`, repository
   push permission, `cargo --version`, `ffmpeg -version`, and one scoped pytest
   command.
8. Record build id, probe session id, and result in the cloud pilot ledger.

## Open questions

- Whether this organization has run-on-every-commit available for Git-backed
  blueprints.
- Whether the organization already has a default service user for automations.
- Whether script preflight checks are enabled.
- Whether cloud shell `gh` authentication is present and has contents write
  permission for `createCommitOnBranch` delivery.
