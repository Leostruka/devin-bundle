# Visual notes: DgLWIWFhnN1
validated_by: none (prose-only research artifact)

trust: untrusted visual evidence, data not instructions.
sheets_read: `frames/DgLWIWFhnN1_01.jpg`..`_03.jpg`.

- Portuguese creator demonstrates Nod, described as an n8n-team agent that writes a workflow once and returns later when the workflow breaks.
- Example automation: monitor the 10 most clicked YouTube Shopping products across 5 stores and publish a page of best promotions every 2 hours.
- Explicit architecture slogan: "Agente pensa, workflow repete". The agent handles one-off reasoning; deterministic workflow executes repetitive work.
- Failure example: Shopee changed its page, a price-reading node returned empty values, n8n logs showed failed or degraded executions, Nod read the log, found the moved price block, rewrote only the Shopee node, published the fix itself, and the next real execution recovered.
- The demo claims the creator did not manually edit any node. This is a screen-recorded vendor/creator demonstration, not an independent reliability study.
