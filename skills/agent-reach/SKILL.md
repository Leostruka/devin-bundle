---
name: agent-reach
description: Use when researching trends or public sources across credential-free channels (YouTube transcripts/metadata, RSS/Atom feeds). Routes to extensions/agent-reach/wrapper.py, a whitelist passthrough to the agent-reach CLI (`get` grammar)
preflight:
  runtime_deps:
    - agent-reach CLI on PATH or uv tool run agent-reach
    - yt-dlp backend for youtube channel
    - feedparser backend for rss channel
  network: API-key-free
  token_cost:
    level: moderate
    why: transcript and feed results can be large bounded text payloads that later feed research synthesis
  scope_limits:
    - credential-free whitelisted channels limited to youtube and rss
    - no flags forwarded; positional arguments only
    - output bounded at 1 MiB per stream with 120s timeout
triggers: [user, model]
---

# Agent Reach

Trend and source research via `extensions/agent-reach/wrapper.py` --
thin passthrough to `agent-reach` on PATH (or `uv tool run agent-reach`).
Upstream 0.1.x reads go through `agent-reach get <channel>[.<command>]`;
channels are installable manifests with per-channel `auth` metadata.

## Scope: credential-free only

Whitelisted channels: `youtube`, `rss` (upstream index `auth:none`;
see `agent-reach list --all`).

Rejected by design (bundle credential policy -- no credentialed
scraping at the bundle boundary): `twitter`, `x`, `reddit`,
`instagram`, `xiaohongshu`, `boss`. Requests for these return
`status: rejected` with the reason; do not work around the block.

## Setup

Channels install one at a time from the upstream index (outside the
wrapper, deliberate env setup):

```bash
uv tool run agent-reach list --all      # channel index + installed state
uv tool run agent-reach install youtube # installs yt-dlp backend
uv tool run agent-reach install rss     # feedparser backend
```

## Commands

```bash
W=extensions/agent-reach/wrapper.py

python $W doctor                          # probe invoker + per-channel status
python $W youtube <query>                 # default youtube command
python $W youtube.transcript <video-id>   # transcript + metadata
python $W rss.feed <feed-url>             # feed items as clean text
python $W <channel>.<command> <query>     # any whitelisted channel.command
```

All output is JSON (`status`, `command`, `stdout`, `stderr`,
`duration_s`); missing toolchain reports `status: missing`; upstream
`get` output arrives with `--json` applied by the wrapper.

## Workflow

1. `doctor` once per session; confirm invoker + channel readiness.
2. Query whitelisted channels; positional args only, no flag passthrough.
3. Cross-check findings across two channels before citing.

## Composition

- `research` skill: synthesize wrapper output into cited findings.
- `social-midia`: when the task is publishing/monitoring rather than
  source gathering; keep credentialed actions there, not here.

## Boundaries

- Credential-free channels only; rejection is policy, not a bug.
- No flags forwarded to the CLI; positional args only (the wrapper adds
  `--json` itself for deterministic output).
- Output bounded at 1 MiB per stream; 120s timeout.

## Curated source candidates

Verified or candidate feeds worth `rss.feed` queries (recorded from
reels batch-5 research; re-verify before citing):

- `https://airesearches.tech/feed` - AI Research newsletter (beehiiv);
  candidate(unverified): HTTP 403 Cloudflare challenge to curl on
  2026-11-07, reachable via browser/session only.
- `github.com/airesearch-official/AI-Weekly-News` - weekly "HUGE AI NEWS"
  archive with summaries + YouTube links (verified repo, 2026-11-07).
- YouTube "AI Research" channel - weekly roundup videos matching the
  carousel format; use `youtube.transcript`.
