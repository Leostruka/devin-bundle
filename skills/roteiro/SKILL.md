---
name: roteiro
description: Use when planning a day against a real calendar; pack tasks into free slots, re-plan moved meetings, and flag what fits or slips. Uses extensions/gcal free/busy data (offline ICS).
disable-model-invocation: true
---

# roteiro: day planning against real free/busy

Given a task list and today's calendar availability, produce an ordered
roteiro (schedule) with explicit overcommit flags. The packing is
deterministic (`extensions/gcal/plan.py`); the agent's job is assembling
inputs and interpreting the output; never invent free time.

## Input contract

Tasks JSON: `[{"name": "...", "minutes": N, "priority": 1..5}]`
(priority 1 = first). Sources: `.devin/scratch/*/issues/` open items,
`.devin/apps/*/APP.md` prompts, or the user's explicit list.

Calendar: the extension is offline ICS-only (the Google OAuth and
CalDAV network backends were removed 2026-12-19 - no credentials, no
event writes). `python extensions/gcal/wrapper.py free-busy` requires
a source: `--ics FILE` for a local export or `--ics-url URL` for an
unauthenticated iCal feed (Google Calendar "secret address in iCal
format" works read-only). Output: `{status, source, busy, free_slots,
all_day?}`. `all_day` lists informational all-day events
(reminders/holidays) that do NOT block slots - only `busy` (timed,
non-transparent) does. ics sources may under-report recurring events:
RRULE is counted (`recurring_events` + `hint` in output) but not
expanded - each recurring VEVENT contributes only its first instance.
TZID parameters are honored via zoneinfo (needs system tzdata or
`pip install tzdata`; unresolved TZIDs warn and assume UTC).

## Run

```sh
python extensions/gcal/wrapper.py free-busy --ics cal.ics \
  --from 2026-11-06T08:00:00Z --to 2026-11-06T20:00:00Z
python extensions/gcal/wrapper.py free-busy \
  --ics-url https://example.com/feed/basic.ics
python extensions/gcal/wrapper.py plan --tasks tasks.json --ics cal.ics
```

`plan` prints `roteiro`: `{schedule:[{task,start,end}], unscheduled,
slack_min, overcommit}`.

## Rules

- **Never fabricate availability.** If `free-busy` returns `missing`
  (no `--ics`/`--ics-url` source given), say so and ask the user for
  an export, a feed URL, or the day's constraints manually.
- **Atomic blocks.** A task fits whole or goes to `unscheduled`; do not
  hand-split tasks to make the plan look fuller.
- **Overcommit is a finding, not a failure.** Report what slips and by
  how much; the human decides what drops.
- **Re-plan triggers**: meeting moved/added, task finished early,
  priority change: re-run `plan` with the updated inputs, don't patch
  the old roteiro by hand.

## Writes are out of scope

The wrapper is read/plan-only since the network backends were removed:
`add`/`apply` report `status: removed`. To put blocks on a real
calendar the user edits their calendar app directly - or, if a write
path is ever needed again, it must arrive as a new reviewed backend,
not a revival of the removed OAuth machinery.

## Done when

Every input task is either in `schedule` with a concrete start/end or
named in `unscheduled`, and slack is reported.

## Cross-skills

- `adaptive-agenda-calendar-routine-engine` orchestrates; roteiro is its day-packing executor for the micro agenda's HH:MM-HH:MM blocks over extensions/gcal free/busy.
