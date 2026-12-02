# Skill mechanics

The skill-specific branch of [`writing-skills`](../SKILL.md): what changes when the document is a skill (frontmatter, the invocation choice, and router skills). Everything else about writing it is the universal reference in `SKILL.md`.

## Invocation

Two choices, trading the two loads:

- A **model-invoked** skill keeps a `description` and `triggers: [user, model]`, so the agent can fire it autonomously — and other skills can reach it. You can still type its name: model-invocation always _includes_ user reach; a description only ever adds agent discovery, never removes the human's. The description is the skill's top-level context pointer, forced to stay loaded at all times — permanent context load in exchange for discoverability. A model-invoked skill whose content is all reference is also one home for shared reference: another skill can invoke it, so reference needed by several skills lives in one place. Mechanics: include `description` and `triggers: [user, model]`, and write a model-facing description carrying the trigger branches (the pointer-writing rules in `SKILL.md` apply in full).
- A **user-invoked** skill uses `triggers: [user]`, so only the human typing its name can invoke it, and other skills cannot reach it. Zero context load, but it spends cognitive load — you are the index that must remember it exists. Mechanics: set `triggers: [user]`; the `description` becomes human-facing — a one-line summary, trigger lists stripped.

Pick model-invocation only when the agent must reach the skill on its own, or another skill must. If it only ever fires by hand, make it user-invoked and pay no context load.

Shared reference that two user-invoked skills both need can live in neither. With no descriptions, neither can fire the other. Push it to a plain file outside the skill system: external reference any skill can point at.

## Operational preflight metadata

Add an optional top-level `preflight:` block when a skill has any operational cost or constraint an invoker should know before starting. Absence means a zero-cost pure-prompt skill. When any field applies, disclosure is mandatory: do not hide prerequisites only in mid-flow prose. Longer procedural tables may remain in the body, but this frontmatter block is the canonical machine-readable summary they consolidate into.

```yaml
preflight:
  platforms:
    - windows
  runtime_deps:
    - ffmpeg
  cache_mb: 250
  network: API-key-free
  token_cost:
    level: heavy
    why: reads large transcripts and fans out card drafting
  scope_limits:
    - credential-free channels only
```

All fields are optional; unknown fields, wrong types, or malformed values fail `validate-skill-format.py`. A missing block is warning-level only.

- `platforms`: list using only `windows`, `linux`, `macos`. Omit when the skill is not platform-restricted.
- `runtime_deps`: non-empty strings naming external runtimes, tools, services, or hardware. Conditional dependencies stay in one honest string, for example `ffmpeg (optional for mp4 recording)`.
- `cache_mb`: non-negative number estimating the local download/cache footprint in MiB. For input-dependent workloads, use the conservative planning unit and state that unit in `scope_limits` (for example, per hour of video).
- `network`: exactly one of `none` (no network in normal operation after setup), `API-key-free` (network required, but the declared path needs no key or credential), or `required` (network plus a credentialed/external service requirement).
- `token_cost`: mapping with required `level` (`negligible`, `moderate`, or `heavy`) and non-empty `why`. Use `heavy` for fanout, multimodal artifact reads, or large transcript/codebase ingestion.
- `scope_limits`: non-empty strings for operational boundaries not captured above: credential scope, isolation/consent requirements, variable cache units, or forbidden use.

The hint picker surfaces restrictions without blocking: single-platform skills get `[win-only]`, `[linux-only]`, or `[macos-only]`; other restricted platform sets get `[platform-restricted]`; `cache_mb >= 100` gets `[heavy-cache]`; `token_cost.level: heavy` gets `[heavy-tokens]`.

## Splitting by invocation

The invocation cut of splitting (the sequence cut lives in `SKILL.md`): split off a model-invoked skill when you have a distinct leading word that should trigger it on its own — a trigger word you actually use in your prompts — or another skill must reach it. You pay context load for the new always-loaded description, so that independent reach has to be worth it.

## Router skills

When user-invoked skills multiply past what you can remember, that piled-up cognitive load is cured by a **router skill**: one user-invoked skill that names the others and when to reach for each, so the human has one skill to remember instead of many. It can only hint, never fire them: user-invoked skills have no description, so nothing but the human can reach them.
