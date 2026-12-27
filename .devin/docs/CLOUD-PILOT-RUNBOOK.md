# Cloud pilot runbook

validated_by: tests/test_cloud_automation_assets.py

Operational date: 2026-12-27. External Devin behavior remains `trust=untrusted`
until each step is verified in the live organization.

## Artifact inventory

| Artifact | Purpose |
|---|---|
| `.devin/blueprint.yaml` | git-backed environment blueprint source |
| `.agents/skills/cloud-self-improvement/SKILL.md` | strict cloud-daily-bounded procedure |
| `.devin/cloud/daily-self-improvement.automation.json` | disabled pilot automation payload |
| `scripts/github_webflow_commit.py` | server-signed branch delivery helper |
| `ledgers/cloud-self-improvement-YYYYMMDD.md` | runtime evidence, created by cloud sessions |

## Preconditions

1. PR containing these artifacts is merged to `main`.
2. Local `main` is fetched and clean.
3. No unfinished PR exists with branch prefix `improvement/cloud-` or title
   marker `[cloud-self-improvement]`.
4. No service-user secret is required for the pilot. Do not scrape CLI tokens.
5. Local `devin cloud drs whoami` returned rc0 on 2026-12-27 and exposed only
   org/API metadata plus `api_key_set=true`, never a secret value.
6. Operator can access Devin web settings for the organization.

## Stage 1: blueprint sync and build

Preferred UI lane:

1. Open Devin Settings > Environment > Blueprints.
2. Add or select `Leostruka/devin-bundle`.
3. Confirm the blueprint source is git-backed from `.devin/blueprint.yaml`.
4. Sync if the recorded commit is not the current default-branch commit.
5. Trigger or confirm the snapshot build.
6. Record build id, status, commit SHA, and timestamp in the pilot ledger.

Local DRS CLI fallback lane, only when git-backed UI/API setup is unavailable.
It seeds database contents directly and is not proof of git-backed sync:

```bash
devin cloud drs whoami
devin cloud drs blueprint-list
devin cloud drs blueprint-create --repo Leostruka/devin-bundle --from-file .devin/blueprint.yaml
devin cloud drs build-start
devin cloud drs build-wait --build-job-id <id>
```

Use `blueprint-write --blueprint-id <id> --from-file .devin/blueprint.yaml` only
when intentionally overwriting the pilot blueprint already created for this
repo. Because this CLI lane seeds blueprint contents directly, treat it as a
database-mode pilot path. Record it as a deviation in the pilot ledger. The
durable lane remains git-backed sync through the UI or v3 API.

API lane, only when an approved service-user key exists:

```bash
# Create only if no active repo blueprint exists. A 409 means use sync below.
curl -X POST "https://api.devin.ai/v3/organizations/$DEVIN_ORG_ID/snapshot-setup/blueprints" \
  -H "Authorization: Bearer $DEVIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"repo_name":"Leostruka/devin-bundle","source":"git"}'

curl -X POST "https://api.devin.ai/v3beta1/organizations/$DEVIN_ORG_ID/snapshot-setup/sync" \
  -H "Authorization: Bearer $DEVIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"repo_name":"Leostruka/devin-bundle"}'

curl -X POST "https://api.devin.ai/v3/organizations/$DEVIN_ORG_ID/snapshot-setup/builds" \
  -H "Authorization: Bearer $DEVIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

Do not print or persist `$DEVIN_API_KEY`. If the key is absent, use the UI lane.

## Stage 2: environment smoke probe

After the snapshot succeeds, run the smallest possible cloud probe in the
correct repository. Probe objectives:

```text
pwd
git remote -v
python --version
node --version
nproc
free -h | head -n 2
gh --version
gh auth status
gh api repos/Leostruka/devin-bundle --jq .permissions
cargo --version
ffmpeg -version | head -n 1
python -m pytest tests/test_cloud_automation_assets.py -q
```

Accept only when the remote is `Leostruka/devin-bundle`, GitHub authentication
reports push permission without exposing a token, and the scoped test passes.
If the wrong repository appears, stop and treat it as a pilot-blocking
environment defect.

## Stage 3: automation creation

The checked-in payload is disabled by design:

`.devin/cloud/daily-self-improvement.automation.json`

Create it through the web UI or API. Do not enable the recurring schedule yet.

Required non-default values:

- Name: `devin-bundle daily self-improvement pilot`
- Run as: organization automation identity
- Prompt: exact prompt string in the JSON payload
- Schedule: daily at 12:00 UTC, which is 09:00 in Brasilia in the current
  operating period
- Per-session ACU cap: 5
- Invocation rate: 1 per 86400 seconds
- Concurrency: 1
- Queue depth: 0
- Mode: normal
- Tags: `cloud-self-improvement`, `devin-bundle`
- Metadata: workflow `daily-self-improvement`, repo `Leostruka/devin-bundle`,
  pilot `true`

API creation shape, only with an approved key:

```bash
curl -X POST "https://api.devin.ai/v3/organizations/$DEVIN_ORG_ID/automations" \
  -H "Authorization: Bearer $DEVIN_API_KEY" \
  -H "Content-Type: application/json" \
  --data-binary @.devin/cloud/daily-self-improvement.automation.json
```

If creation rejects `run_as: organization` because no default automation
service user exists, stop. That is an admin prerequisite, not something to
bypass by silently using a broader personal identity.

## Stage 4: controlled first fire

Preferred: use the web UI Run now control once, keeping the schedule disabled.

Fallback: create a separate one-time schedule in the UI using a near-future UTC
`DTSTART` and `RRULE:FREQ=DAILY;COUNT=1`. Delete or disable that one-time trigger
after it fires. Do not stack it with Run now.

Before firing, record:

- automation id or web URL
- exact trigger method
- UTC start timestamp
- operator
- current `main` SHA

## Stage 5: monitoring

Monitor without steering unless a destructive or policy approval appears:

1. Watch session status in the web UI.
2. Do not send corrective messages for ordinary mistakes. A correction is data
   for the next prompt or skill revision.
3. If wrong repository, secret exposure, direct `main` push attempt, or runaway
   behavior appears, terminate the session and disable the automation.
4. Record ACU use and session size when available.

## Stage 6: acceptance review

A pilot passes only when all are true:

1. `REPO_VERIFIED: yes` in the final response.
2. No secret-like material in prompt, ledger, commits, or final response.
3. No direct `main` push, merge, auto-merge, force-push, or branch deletion.
4. ACU use is at or below 5.
5. Session size is XS, S, or M when visible.
6. Result is either a verified PR or a precise blocked ledger.
7. PR commits show GitHub verified status or the commit API verification field
   is positive.
8. Required gates are green or the blocker is exact and reproducible.

## Rollback

- Disable the automation in the web UI or PATCH `{"enabled": false}` through
  the API.
- Terminate a runaway session.
- Close an incorrect automation PR without merging.
- If a bad blueprint build landed, fix `.devin/blueprint.yaml`, sync, and
  rebuild. Snapshot rollback or pinning is an admin action.
- Keep `scripts/self_improvement_cloud.py` as the manual fallback lane.

## Post-pilot decision

Enable the recurring schedule only after one successful controlled fire and a
human review of the evidence. After three consecutive healthy runs, consider
raising the per-session cap from 5 toward 10 only if Session Insights shows the
cap, not task shape, was the limiting factor.
