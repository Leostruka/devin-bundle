# ADR 012: kev as laya replacement, rejected for now, shadow-eval first
validated_by: none (prose-only)

## Status

Rejected for now (2026-12-08) - evidence path stays open via shadow-eval

## Context

The user asked whether laya (PyPI `laya==0.5.10`, the bundle's System-1
decision engine behind ui-target, skill-family, skill-pick, compact-gate,
cmd-risk, media-intent and filebool profiles) should be replaced by kev
(github.com/jaredpalmer/kev, Kev 1.0: LoRA adapters + decision heads on
Qwen3.5/3.8 bases behind a TypeSafe System One API).

Verified facts shaping the decision:

- Host hardware: RTX 3050 Laptop 4GB VRAM. Vendor table: only Kev-0.8B
  fits ("any 4 GB GPU"); Kev-4B needs L40S/H100-class GPUs. Whether CPU
  serving a 4B model meets interactive hook latency is unmeasured
  (single forward pass, so plausibly sub-second for short states, but
  8-16GB weight memory pressure on a laptop and no published CPU
  numbers; laya serves 33ms GPU / 200-460ms CPU today with a model
  purpose-built small). The hardware blocker stands on the GPU-viable
  size being vendor-disclaimed for tool routing, independent of the
  CPU latency question.
- Vendor limitation disclosure (kev-1.0 release notes): Kev-0.8B When2Call
  accuracy fell below chance (0.133) after its documents-and-skills stage;
  "do not use it for tool-call routing". Tool routing is the bundle's
  central laya use (skill-family-v1, skill-pick-v1).
- Abstention: kev HAS abstention machinery, but not as a typed
  first-class outcome. Verified by repo-wide scan: training data
  includes none-of-the-above style options (kev/data.py NONE_OPTIONS:
  "Something else", "Not listed here", "none_of_these"), evaluate.py
  has a dedicated test_none_of_the_above, and metrics.py implements
  threshold-based selective abstention ("None for abstain-all"). What
  is missing vs. the bundle contract is the typed reserved-candidate
  semantics with echo verification (`__none__` may never be a real
  candidate; recommendation echoes request_id/context). Whether kev's
  trained none-of-the-above plus thresholding reproduces that contract
  faithfully is exactly what shadow-eval kill criterion #5 adjudicates;
  equivalence must not be assumed. (Correction of the initial scan,
  which covered too few files and overclaimed absence.)
- laya is Apache-2.0, actively maintained (0.5.13 latest vs. pin 0.5.10),
  requires_python >=3.10 (covers the bundle's 3.14), ~1GB download,
  non-autoregressive by design. No evidence of deficiency in production
  profiles exists.
- kev is not on PyPI (name collision), needs Python 3.12/3.13 (torch
  wheels), install-from-source via uv: a permanent sidecar runtime.
- Disk: kev-0.8B path needs ~5-6GB free, host has ~1.3GB (see D3 in the
  session decisions document).

## Decision

Do not replace laya with kev now. The evidence path stays open:

1. Execute the shadow-eval designed in issue 06
   (.devin/scratch/media-driven-improvements/issues/06-kev-shadow-eval-design.md)
   when disk headroom allows. Its kill criteria (paired-bootstrap accuracy,
   option-order flip rate >2%, Brier delta +0.02, memory budget,
   abstention contract fidelity absent or non-configurable) adjudicate adoption
   empirically on frozen profiles, per Rule 15.
2. If shadow-eval ever shows kev superior beyond noise, the hardware
   constraint pushes serving to offload (issue 10 cloudgpu contract or
   kev's own Modal deploy), not local execution.
3. Independently, the laya pin 0.5.10 → 0.5.13 bump is routine maintenance
   candidates' list material, gated on the bootstrap smoke test.

## Consequences

- No migration work is commissioned. No kev code enters the repo.
- Re-execution trigger: shadow-eval results, host hardware change
  (larger GPU or sanctioned offload), or kev family maturation addressing
  the tool-routing and abstention gaps.
- Full analysis with vendor-claim trust labels:
  .devin/scratch/KEV-REPLACEMENT-ANALYSIS-20261208.md (session artifact,
  gitignored; this ADR carries the durable decision).
