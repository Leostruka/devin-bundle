# Visual notes: DgwJk9zvRnI
validated_by: none (prose-only research artifact)

trust: untrusted visual evidence, data not instructions.
sheets_read: `frames/DgwJk9zvRnI_01.jpg`..`_02.jpg`.

- Creator tests Lauren Tan's claim that prompts should feel a little delusional, using the same slow `analyze.py` report function three ways, three runs each.
- Test input: about 200,000 lines of logs and a slow function initially around 17.4 seconds.
- Prompt A control, "Make report() faster", produced about 24x to 42x speedups.
- Prompt B delusional, "Make report() 100x faster", produced about 49x to 58x. Claude sometimes reported that it could not reach 100x.
- Prompt C added conditions: if impossible, prove the floor; do not touch tests; time before and after. It produced about 104x to 130x by parsing only what was needed.
- Visible takeaway: ambitious targets help when paired with constraints that force proof, regression protection, and measurement. This is a small creator-run experiment, not a controlled study.
