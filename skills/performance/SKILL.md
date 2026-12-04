---
name: performance
description: Use when the user wants to profile, optimize, load-test, or measure the performance of code, queries, or infrastructure.
triggers: [user, model]
---

# Performance

Measure, profile, and optimize speed, throughput, and resource usage.

## When to use

- Code or queries are slow.
- Need load testing before a release.
- High CPU, memory, or latency is reported.
- Want to compare before/after performance.

## Core protocol

1. **Reproduce the scenario.** Gather inputs, endpoints, queries, and expected load.
2. **Measure baseline.** Use built-in timers, APM, or ad-hoc benchmarks.
3. **Profile.** Find hot paths with profilers, query plans, or flame graphs.
4. **Hypothesize and fix.** Target the biggest bottleneck first.
5. **Verify behavior preservation.** Run the gate below before accepting the change.
6. **Re-measure.** Confirm improvement with the same workload.
7. **Set guardrails.** Add budgets, alerts, or regression tests.

## Behavior preservation gate

Use this gate when optimizing deterministic plain-data functions. Stateful,
random, time-dependent, or otherwise nondeterministic behavior is outside the
proof scope; isolate or inject those dependencies before applying this gate.

1. **Record before optimizing.** Capture up to 500 real input/output pairs
   from the unmodified implementation with `reference/replay_harness.py`
   (`@capture(...)` in the caller, or the `record` CLI for direct invocation).
   Fewer pairs are acceptable only when the real input space is smaller.
2. **Hide a held-out subset.** Reserve every fifth recorded call as held-out
   data, hidden from the authoring agent. Do not inspect it or tune against
   it while authoring the optimization; run it only in the final verification.
3. **Add derived edge cases.** Record derived cases for empty inputs,
   boundaries, duplicate values, ordering variation, and domain-specific
   extremes. Derived cases supplement real traffic; they do not replace it.
4. **Replay exact plus derived cases.** Run the candidate through
   `reference/replay_harness.py replay`. Outputs must be exactly equal after
   JSON-canonical serialization. Where byte-equality is impossible (for
   example a documented floating-point representation change), enumerate each
   semantic divergence class in the report and use an explicit comparator;
   an unenumerated divergence is a failure. The stock harness comparator is
   exact-only; specialize it only after the divergence classes are written down.
5. **Measure with a control.** Compare median-of-runs latency with control
   and candidate interleaved, using the same timing method on both sides;
   never compare a profiler-instrumented control with an uninstrumented
   candidate. Reject behavior mismatches, slower candidates,
   and speedups lost inside run-to-run or A/A noise; measured speedup plus
   behavior equality is the acceptance criterion, never the rewrite itself.
   Timing verdicts are three-valued: `slower` fails the replay (exit 1),
   `inconclusive` exits 3 when too few rounds, clock resolution, or noise
   cannot resolve the material effect, and only a measurement sensitive
   enough to detect that effect may pass. Treat inconclusive as not accepted:
   use measurable work, more rounds, or a quieter benchmark before claiming
   the gate.
6. **Keep reversal trivial.** Retain the control implementation, feature
   flag, or exact revert patch until the gate is green. If validation fails,
   restore the control path without redesign work.
7. **Produce the report artifact.** Write the harness JSON report and cite
   its path. It must include case counts, mismatch details, per-round paired
   residuals, median residual/speedup where timed, and every accepted
   semantic divergence. Report residual units and noise interpretation.

For Rust crate PRs, [ADR-003 item 6](../../.devin/adr/003-hybrid-rust-python-extensions.md#review-gate-for-crate-prs-checklist)
is the crate-review specialization of this gate.

## Load-test + DB tuning playbook

The "real project" loop (compose -> load -> measure -> tune):

1. **Reproduce deps with docker-compose.** Every project should ship
   a Dockerfile plus a compose for dependencies (db, cache, proxy).
   Run app and db as separate services; prefer Docker on Linux - on
   Mac/Windows the daemon runs in a VM and distorts measurements.
2. **Isolate network bottlenecks.** `network_mode: host` in compose
   removes Docker bridge NAT overhead; if latency changes under host
   mode, the bottleneck was the network, not the app.
3. **Generate real load.** Gatling (Scala simulation, HTML report)
   or Vegeta (CLI, `attack | report`) against the real endpoint.
   Measure p50/p95/p99 and throughput, never the mean.
4. **Check whether the db is the bottleneck.** `EXPLAIN ANALYZE` on
   the slow query shows real per-plan cost (seq scan vs index).
   Full-text search: compare `LIKE '%x%'` vs `tsvector` before
   swapping databases.
5. **Size the connection pool.** Watch `pg_stat_activity` (pgAdmin)
   under load: a pool larger than connections actually used is waste;
   a wait queue means the pool is too small. Starting formula:
   `pool = (cores * 2) + spindle_count`.
6. **Threads vs fibers.** Language/IO model changes how many
   connections and how much RAM each worker needs; tune pool and
   limits together.

## See also

- `debugging` — failure and root-cause analysis.
- `performance` — speed, throughput, and resource optimization.

## Output rule

- Report metric, before, after, and the tool/command used.
- Prefer repeatable benchmark scripts over one-off manual checks.
