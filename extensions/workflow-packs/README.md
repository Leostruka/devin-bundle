# workflow-packs

validated_by: tests/test_workflow_packs.py

Declarative vertical workflow packs (ticket 06 of the visual-cited
refinement program): system-of-record, state machine, gold cases and
progressive trust, instead of narrative ad-hoc skills.

**The manifest is parsed, never executed.** Any executable-looking key
(`command`, `script`, `run`, ...) anywhere in `pack.json` fails lint
closed. Gold validation at this layer is self-consistency evidence:
the pack's own fixtures must satisfy the contracts the pack declares.
Runtime execution of a pack is out of scope by design.

```bash
python extensions/workflow-packs/packs.py lint    <pack-dir>
python extensions/workflow-packs/packs.py dry-run <pack-dir>
python extensions/workflow-packs/packs.py gold    <pack-dir>
python extensions/workflow-packs/packs.py promote <pack-dir> [--state-file F]
python extensions/workflow-packs/packs.py rollback <pack-dir>
python extensions/workflow-packs/packs.py status  <pack-dir>
```

Verdict taxonomy mirrors the adversarial eval claim schema (ticket 02):
`validated | inconclusive | infra_failure | rejected`. `infra_failure`
(unreadable fixture) never counts as a behavioral failure.

Progressive trust: `promote` advances one level only when gold is
freshly `validated`; `rollback` pops the last promotion and restores
the exact prior level. State file defaults to
`.devin/workflow-packs/<name>.json`.

Example: `examples/trivial-pack` validates end-to-end (lint, dry-run
to terminal state, gold 2/2, promote shadow->assist->auto, rollback).
