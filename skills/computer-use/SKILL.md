---
name: computer-use
description: Use when built-in computer is unavailable or insufficient for screen/desktop control, clicks, typing, screenshots, or terminals; for recording, OCR/WGC, CDP/BiDi fallback, scoped input, or devices.
preflight:
  runtime_deps:
    - computer-use extension isolated Python venv
    - ffmpeg (optional for mp4/webm recording; Pillow fallback exists)
    - adb (optional for Android environments)
    - QEMU or container runtime (optional for isolated guests)
  network: none
  token_cost:
    level: moderate
    why: screenshots, contact sheets, UI trees, and terminal output are image/text artifacts that can consume substantial vision and context tokens
  scope_limits:
    - controls the local user screen unless an approved isolated environment is selected
    - isolated guest lifecycle requires TTY consent
    - screenshots are disposable unless the user asks to keep them
triggers: [user, model]
---

# Computer Use

Local GUI automation. The scripts live in the `computer-use` extension, not in
this skill — this file is only the router pointer.

## Native-first routing (CLI 3000.18.2+)

Use the built-in `computer` tool first for host desktop inspection or control
when it can do the job: capabilities, inspect/query/diff, screenshot,
accessibility actions, pointer input, typing, keys, scroll, and drag. Do not
shell out to this extension for those basic operations.

Use the extension only when a named differential is required:

- terminal PTY/session links, owned PTY waits, or control of an existing terminal window;
- external browser CDP/BiDi binding, cookies/storage/network/console access, or browser event streams;
- recording/contact sheets for transient or animated behavior;
- OCR text-to-coordinates, WGC occluded-window capture, hint overlays, or scoped/background channels;
- QEMU/container isolation or ADB/Android targets;
- reproducible motion/typing profiles, JSON CLI/MCP composition, or the physical confirm substrate described below.

If the built-in tool can perform the host action but fails for a concrete
reason, record that reason and use the smallest extension command that completes
the task. This is a routing fallback, not a migration or deprecation of the
extension.

## Where it is

- Bundle source: `extensions/computer-use/`
- Installed: `%APPDATA%\devin\extensions\computer-use\` (Windows) or
  `~/.config/devin/extensions/computer-use/` (POSIX)
- **Full docs: `USAGE.md` inside that directory** — read it first.

## Confirm substrate (privileged actions)

Physical approval is enforced outside prompt space for privileged actions:

- terminal write paths (`type`/`key`/`send`/`exec`/`spawn`/`send-to`): per-exact-command approval
- local mouse/keyboard physical synthesis (not scoped channels, not dry-run): class-level approval (`mouse:input-synthesis` / `keyboard:input-synthesis`, TTL window)

```bash
PY cu_confirm.py daemon            # operator starts once; pops dialogs on requests
```

Approval requires physical human input: low-level hooks reject injected events
(SendInput/pynput/MCP cannot approve; canary-tested). Daemon absent = fail-closed
refusal. Unattended/test contexts: mint a token with the daemon secret and pass
`--approval-token` or `CU_APPROVAL_TOKEN`; `CU_CONFIRM_INTERACTIVE=0` disables the
interactive dialog fallback. Token TTL defaults 60s (approve op accepts `ttl_s` up
to 300). Positive-path validation is inherently interactive: start the daemon, run
a gated command, physically press Y.

## Quick start

Before invoking the extension for physical input, ask the user which action
profile to use (`ask_user_question`: `fast` / `smooth` / `human`),
then persist it:

```bash
PY profile.py --set human              # writes session file in OS temp dir
```

Always invoke via the extension's isolated venv Python:

- Windows: `%APPDATA%\devin\extensions\computer-use\.venv\Scripts\python.exe`
- POSIX: `~/.config/devin/extensions/computer-use/.venv/bin/python`

```bash
PY screenshot.py --hints               # Vimium-style badges on real UI elements
PY screenshot.py --grid                # fallback when UIA has no elements
PY mouse.py click --hint as            # click element center by hint id
PY mouse.py click X Y                  # or click physical pixel directly
PY type_text.py "text" | --keys ctrl+c # type / hotkey
PY record.py --seconds 5               # screen video + contact-sheet PNG
PY terminal.py bind --hwnd <n>          # read/control an existing terminal
PY terminal.py spawn --shell cmd        # or own a PTY session (daemon)
PY terminal.py link <src> <dst>         # pipe session A output into B input
PY terminal.py links | unlink <id>      # inspect / stop a link
PY browser.py bind --endpoint <url> --pid <p>  # browser via CDP/BiDi
# Android: envs/<id>.json {"provider":"adb","serial":"..."} then:
PY screenshot.py --env <id> --hints     # uiautomator tree -> hint badges
PY mouse.py click --hint as --env <id>  # tap element center via adb
PY terminal.py exec "ls /sdcard" --env <id>  # adb shell
```

## Browser work

Prefer the **`phi-browser` skill** for any browser automation task - it
drives Phi Browser's agent Spaces over CDP, reusing the user's login state
while they can watch live or take control. `browser.py bind` stays the
fallback for non-Phi browsers and raw CDP/BiDi endpoints.

Terminal/browser details (read paths, send/exec/recv, events daemon) are in
`USAGE.md` - same directory.

Extension workflow, after a differential justifies it:
`screenshot.py --hints` → pick the target by `name`/`type` from the
JSON (or the badge letters in the PNG) → `mouse.py click --hint <id>` →
re-screenshot to verify. For visual checks (images, canvas, rendered content)
use plain `screenshot.py`; hints only cover interactive elements.

Recording: `record.py` writes a video file (mp4/webm via ffmpeg, animated
webp/gif via Pillow fallback) **plus a contact-sheet PNG**. Read the sheet
with the `read` tool to see what happened; video can't be viewed directly.
Use for transient bugs, animations, flicker, and anything a single
screenshot misses.

Screenshots are disposable: keep the default temp path, and delete the shots
you created when the task ends. Only write `--out` elsewhere if the user asks
to keep one.

Isolated environments: any CLI takes `--env <env_id>` to act inside an
approved QEMU/container guest instead of the host — lifecycle via
`env.py` (doctor/create/start/stop/restart/reset; TTY consent required).
Details and limits: `USAGE.md` → "Isolated environments".

If the venv is missing, run the bundle installer (`install.ps1`/`install.sh`)
or create it per `USAGE.md`.

## Proof-artifact convention (review the proof, not the diff)

A UI-affecting change is not verified by reading its diff. The proof is the
rendered result. Convention (ig8yt1 cycle, from Lauren Tan's verified talk:
agents run the app themselves and produce visual evidence):

1. **Any change that alters what a user sees** produces at least one
   proof-artifact: a screenshot or contact sheet of the affected surface
   after the change.
2. **Reference the artifact in the verification report or PR** by path,
   with one line on what it proves (state X renders, error Y gone).
   Static screenshot is the default; recording/contact-sheet only for
   transient or animated behavior.
3. **Before/after pairs** when fixing a visual bug: the artifact pair is
   the evidence the bug existed and is gone.
4. Keep artifacts disposable per the screenshot rule above unless the user
   or PR needs them persisted.

These artifacts are natural candidates for future behavior-eval grading of
state (yt7 issue-06 bridge): proof today, graded replay tomorrow.

## Playtest pattern (interactive apps/games)

A successful build is not a playtest. To verify an interactive app behaves:

1. `open` the app (launch or focus its window) and grab the first state.
2. `act` in batches - a list of input + wait steps per call, not one keystroke
   at a time; re-read state after each batch.
3. `capture` a screenshot after every act batch as evidence.
4. `close` the session when the verdict is recorded.
5. If the app can expose it, prefer a `__PLAYTEST__.snapshot()` hook for
   machine-readable state over OCR/pixels.
6. Multiplayer/multi-window: one session per player, act in each, compare
   snapshots.

Verdict goes in the run report: what was acted, what state/screens showed,
pass/fail vs expectation (pattern adopted from ohmygame-studio, Apache-2.0).
