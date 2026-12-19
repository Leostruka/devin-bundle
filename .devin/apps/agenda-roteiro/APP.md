# Agenda Roteiro (agenda-roteiro)

intent: build each day's roteiro from real calendar free/busy + open tasks
kind: agentic-app
schedule: daily morning (scheduled-turns) + on-demand re-plan when meetings move
inputs: offline ICS calendar via extensions/gcal (`--ics FILE` export or `--ics-url URL` feed; backends de rede removidos 2026-12-19); task list from .devin/scratch open issues or user prompt
outputs: roteiro JSON {schedule, unscheduled, slack_min, overcommit} + a short plan message (writes are out of scope since the backends were removed - `add`/`apply` report status: removed)
done-when: every task is scheduled with concrete start/end or named unscheduled, slack reported, overcommit flagged to the user

## Prompt

Fetch free/busy: `python extensions/gcal/wrapper.py free-busy --ics <file> [--from <day-start> --to <day-end>]` or `--ics-url <feed-url>` (offline ICS-only since 2026-12-19; if the user has no export or feed, ask for the day's constraints manually; never fabricate). Collect today's candidate tasks (open scratch issues + user's list) with minutes and priority. Run `python extensions/gcal/wrapper.py plan --tasks <file> --ics <file>` and emit the roteiro: scheduled blocks in order, then "does not fit" list with total slack. Re-plan on calendar changes instead of editing the roteiro by hand. Writes are out of scope: `add`/`apply` report `status: removed`; putting blocks on a real calendar is a manual user step. See skills/roteiro for the full contract.

## Run log

- 2026-11-08 first REAL run: Google OAuth (oauth_setup.py -> credentials.toml [gcal], 3 scopes incl. calendar.calendars) -> Calendar API enabled -> `free-busy` source=api (all-day "Mensalidade united" reported informational, timed busy=[]) -> `plan` over slots.json -> `apply --confirm` created AGdevin calendar + 4 events, all confirmed, 0 failed. Roteiro: .devin/scratch/dev-org-ladder/roteiro.json. Found+fixed: freeBusy endpoint counted all-day events as full-day busy -> switched to events.list; apply crashed on plan envelope -> unwrap fix.
- 2026-11-08 PM first MONDAY run (for 2026-11-09): `free-busy` api source=ok, busy=[] -> slots-2026-11-09.json (09-12 + 14-18 BRT work windows) -> `plan --slots` over tasks-2026-11-09.json (3 tasks: #395/#409/#413, #396/#397/#398, #411) -> roteiro-2026-11-09.json: all scheduled, 0 unscheduled, slack 30min, overcommit=false. Scheduled-turns prompt written: `.devin/scheduled/agenda-roteiro.md` (OS registration is user-run per skill guards).
- (first real run pending credentials; --ics dev mode verified 2026-11-06)
