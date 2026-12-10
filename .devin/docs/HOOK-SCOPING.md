# Hook/rule scoping policy (ISSUE_08 C11)

Some checks only apply in a specific context: OS semantics, a tool, an
event. A check that fires where it cannot apply is payload noise, and an
os-blind arm can produce wrong verdicts on another platform.

## The three existing scope layers (keep them distinct)

| Layer | Where | Scopes on | Example |
|---|---|---|---|
| Event/tool matcher | `hooks.v1.json` group `matcher` regex | lifecycle event + tool name | `^(exec|mcp_call_tool)$` on PostToolUse |
| Child list | `_hookrun` wrapper scripts | which check modules run under a matcher | `post-exec.py` runs 7 children |
| Inline arm guard | inside gate code | os, payload fields, shell form | `os.name == "nt"` on Gate 9/10 |

`data/hook-scope.json` is the declared registry for the third layer only.
It does NOT duplicate matcher or child-list information, since those
already have a single source of truth and a second copy would drift.

## Fail-safe invariant

**Undecidable scope = run.** Scope metadata may narrow an arm only where
the mismatch is provable (e.g. `os.name` is a constant). Absence from the
registry means universal scope. The registry is documentation + test
input; nothing reads it at runtime, so it can never starve a security
gate. This deliberately avoids the narrow-scoping risk in the issue: a
runtime filter that skips a guard on the wrong host re-opens the hole it
was built to close.

## Declared scoped arms

See `data/hook-scope.json`. Current entries, all `os: ["nt"]`:

- `destructive-gate/g9-reserved-names`: Win32 device names are legal
  filenames on POSIX.
- `destructive-gate/g10-ads`: `name:stream` is NTFS-only; `:` is legal
  in POSIX filenames.
- `destructive-gate/g10-dot-space`: Win32 strips trailing `.`/` `.
- `validate-tool-args/reserved-name`: same Win32 write semantics via
  `_check_reserved_name` early return.
- `architecture-gate/msys-drive`: `/d/x` -> `D:\x` is MSYS/Git-Bash
  translation; guarded in C121 (previously ran on all platforms, where
  `/d/x` is a real POSIX absolute path).
- `staged-artifact-guard/msys-drive`: same translation for commit repo
  resolution; on POSIX `/d/x` remains a real absolute path.

## Guard tests

`tests/test_hook_scope.py` pins: (a) registry sanity (unique ids, files
exist, non-empty os/guard fields); (b) every declared arm still contains
its guard string in source, since removing a guard cannot be caught by
host tests (`os.name` is constant here); (c) the MSYS translation runs
under `os.name == "nt"` and is skipped when os.name is patched, verified
by the unconverted target path.

## Adding a scoped arm

1. Write the arm with its guard inline (`os.name`, payload field check).
2. Add a registry entry: id `<script>/<arm>`, file, os list, guard string,
   why.
3. The contract test fails if the guard text disappears. That is the
   intended tripwire, not a nuisance.

## Not scoped, deliberately

- Rule text in `AGENTS.md` / `.devin/global_rules.md`: platform-agnostic
  today (checked 2026-11-25, single `%APPDATA%` mention with POSIX
  sibling). If os-scoped rule text ever appears, scope belongs in the
  text itself ("on Windows bash: ..."), not in a loader.
- `PINNED_CONSTRAINTS`: universal governance by design.
- Tool/event scope: stays in `hooks.v1.json` matchers and `_hookrun`
  child lists; do not mirror into the registry.
