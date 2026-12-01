# Independent-review provenance schema

Machine-checkable provenance records prove that implementation review came
from an agent identity independent of the implementer. The format is shared
by SDD progress ledgers, AFK issue answers, and issue-factory board rows.

## Record format

Use one semicolon separated `Provenance:` line immediately after the
completion line, or put the same key-value payload in the factory board's
`provenance` column:

```text
Provenance: implementer_id=<agent-id>; implementer_profile=<profile-or-model>; reviewer_id=<agent-id>; reviewer_profile=<profile-or-model>; qa_ci_id=<agent-id>; diff=<diff-artifact-path>; evidence=<gate-evidence-path>; verdict=<review-verdict>
```

Required for multi-agent implementation records:

| field | meaning |
| --- | --- |
| `implementer_id` | Dispatch/session id of the implementer. |
| `implementer_profile` | Implementer profile or model, for example `implementer/swe-2-flash-high`. |
| `reviewer_id` | Dispatch/session id of the independent reviewer. |
| `reviewer_profile` | Reviewer profile or model, for example `reviewer/swe-2-1-max`. |
| `diff` | Path to the review package or diff artifact the reviewer received. |
| `evidence` | Path to VF/gate evidence, usually the implementer report or verification section. |
| `verdict` | Review verdict, for example `pass`, `pass-with-fixes`, or `parked`. |

Optional:

| field | meaning |
| --- | --- |
| `qa_ci_id` | QA/CI dispatch/session id when a QA/CI agent was used. |
| `qa_ci_profile` | QA/CI profile or model when known. |

Paths are repo-relative by default. If repo-relative resolution fails, the
validator also tries paths relative to the record file. Evidence paths may
carry a `#section` fragment; the fragment is ignored for file existence.

## Escape hatches

Trivial inline edits do not require reviewer provenance. Use exactly one of:

```text
Provenance: trivial: true
Provenance: mode=inline; author_id=<author-id>
```

`mode=inline` is the single-author escape hatch. Do not use it for work that
was dispatched to an implementer subagent.

## Validation

Run report mode:

```bash
python scripts/review-provenance.py .devin/sdd
```

Run strict mode for one completed plan:

```bash
python scripts/review-provenance.py .devin/sdd/<completed-plan>/progress.md --strict
```

Default mode is nonblocking and reports validation problems as warnings.
Strict mode exits 1 when an explicit provenance record has missing reviewer
identity, self-review, missing artifacts, or a missing verdict. Both modes
exit 2 for unreadable input.

Legacy completion records without any provenance payload are reported as
`legacy_exempt` and do not fail strict mode during the transition. Use
`--no-legacy-exemptions` when a CI lane is ready to require the schema for
every new completion record.

The validator is report-only infrastructure in this iteration. `python -u
audit.py` runs it as check [48] over `.devin/sdd/` and
`.devin/ledgers/*factory*.md`; invalid explicit provenance is a warning,
not an audit error. It is not wired into write hooks.
