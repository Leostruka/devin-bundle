# Card: DgLWIWFhnN1 - Nod agent writes and repairs n8n workflows
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/viktorkav/reel/DgLWIWFhnN1/ | channel: viktorkav | date: 20261125 | title: Video by viktorkav
VISUAL: Portuguese demonstration of Nod building a Black Friday price-watching workflow, converting the one-off reasoning task into an n8n workflow, then repairing a Shopee price node after the store page changed (`frames/DgLWIWFhnN1_01.jpg`..`_03.jpg`). Forced-PT ASR primary (`transcripts/DgLWIWFhnN1.pt.json`).
CITED: Nod and n8n. Supplementary GitHub metadata verifies `n8n-io/nod` as an Apache-2.0 open-source personal agent repository. Official Nod docs say it can build and test n8n workflows, inspect failed executions, and fix failing steps.
CLAIMS:
- observed - The reel explicitly states the division: "Agente pensa, workflow repete". The agent handles changing reasoning work, then deterministic workflow code repeats it.
- observed - In the demo, Nod reads n8n execution logs, inspects the Shopee page, rewrites only the broken node, publishes the fix, and the next execution recovers.
- externally-observed - `n8n-io/nod` exists and official docs describe building/testing workflows plus diagnosing failed executions.
- self-reported - The creator says he did not manually edit any node.
- unverified - No independent reliability, permission-boundary, diff-review, rollback, or cost evaluation is shown.
PAIN-VOCAB: workflows break when websites change; agents should repair deterministic automations rather than repeat reasoning forever.
BUNDLE-RELEVANCE: very high. Strong pattern for self-healing deterministic pipelines: agent diagnoses once, workflow repeats, agent returns only on evidence of failure.
EVIDENCE-QUALITY: observed=2 externally-observed=1 self-reported=1 unverified=1
