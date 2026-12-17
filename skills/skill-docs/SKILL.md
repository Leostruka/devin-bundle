---
name: skill-docs
description: Use when searching installed or library skills by keyword, reading skill docs or frontmatter without loading whole files, or dumping the machine-readable manifest.
triggers: [user, model]
---

# skill-docs

ask-bundle/leo route by skill name. This CLI answers the questions routing
cannot: "which skills mention X", "what does skill Y say about Z", "give me
the corpus as JSON". One command surface for humans and agents, adapted
from the Astryx pattern where the CLI is the docs.

## Commands

```bash
W={{APPDATA}}/devin/skills/skill-docs/scripts/skill_docs.py   # or skills/skill-docs/scripts/ in the repo

python $W search <query>      # ranked hits: name, tier of match, snippet
python $W get <name>          # full record: frontmatter + body
python $W get <name> --meta   # frontmatter fields only
python $W resolve <query>     # best hit plus body in one round trip
python $W manifest            # whole corpus as JSON (name, description, files)
python $W doctor              # corpus root, skill count, parse failures
```

Corpus root resolution order: `BUNDLE_SKILLS_DIR` env var -> sibling
`skills-library/` beside an active `skills/` tree -> `skills/` found walking
up from the script -> `~/.config/devin/skills` -> `%APPDATA%\devin\skills`.

All output is envelope-v2 JSON (`api_version: 2`,
`meta.answered_by.wrapper: "skill-docs"`); `{"ok": false}` exits non-zero.

## Progressive library homes

Lean bot profiles can keep only `skill-docs` in the active `skills/` scan path
and store the full corpus in sibling `skills-library/`. Library skills are
not natively injected or invocable. Use `resolve` for an unknown skill name,
or `get` when the exact name is known. Read the returned body as the skill
instructions, and resolve supporting files under the returned `base_dir`.
Do not copy library skills into active `skills/` merely to invoke them;
that re-adds fixed prompt cost.

## When NOT to use

- You already know the exact active skill and can invoke it natively.
- Semantic/fuzzy matching across the corpus: `search` is deterministic
  keyword ranking, not embeddings; use `rag` or `laya-orchestrator` for
  ranking-by-meaning.
