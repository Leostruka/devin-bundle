# ui-oracle

validated_by: tests/test_ui_oracle.py

Agent-legible UI oracle, framework-independent contract with the
browser as first adapter (ticket 07 of the visual-cited refinement
program). Two independent evidence channels - pixels (screenshot) and
tree (DOM) - and assertions can span both; a single channel lying
never produces a confident pass.

**Security invariant (hard): no eval-shaped CDP method passes the
transport boundary.** Only typed protocol domains are used:
`Page.navigate/captureScreenshot`, `DOM.getDocument/querySelector/
getOuterHTML`, `Input.dispatchMouseEvent/insertText`. `Runtime.*` and
script-injection methods are refused with `PermissionError`, pinned by
tests. This is why the oracle does not reuse the computer-use JS
collector path.

```bash
python extensions/ui-oracle/oracle.py navigate URL [--endpoint H:P]
python extensions/ui-oracle/oracle.py capture --out shot.png
python extensions/ui-oracle/oracle.py inspect
python extensions/ui-oracle/oracle.py act click --x 40 --y 140
python extensions/ui-oracle/oracle.py assert \
    --expect-selector "#cta" \
    --expect-text "Revenue" \
    --expect-region-lit 25,125,70,70,200,255
python extensions/ui-oracle/oracle.py report --out-dir out/
```

Reports carry sha256-hashed artifacts so downstream evidence chains
pin exactly what was observed. `capture --out` refuses to overwrite.

Golden suite (tests/test_ui_oracle.py) measures false-positive and
false-negative rates against positive/negative controls with a live
headless chromium; skips cleanly when no browser is available.
Measured on 2026-12-14: FP 0/4, FN 0/5 (Windows, Chrome headless=new,
800x600).

Known performance boundary: pure-stdlib PNG unfiltering costs ~15s per
800x600 screenshot in the assert path. Acceptable for the spike;
production path is the Rust hybrid core (ADR-003) or clipped
screenshots, documented not hidden.
