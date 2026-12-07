# AI work log

One row per case where AI made a mistake in code, or a prompt/CLAUDE.md decision changed behavior (for report part 5).

| Date | What happened | How we found it | How we fixed it | PR |
|---|---|---|---|---|
| 2026-12-07 | In `data/generate.py`, the AI set the open order of the "covered" item SKU-012 to one EOQ, assuming EOQ always lifts the position above ROP. For SKU-012, EOQ (226) was smaller than the gap (ROP 631 - on hand 378), so the deliberate case was wrong. | The spec-derived test `test_open_order_covers_sku_012` failed (604 > 631 is false) on the first run. | First fix (max(EOQ, floor(ROP) - on_hand + 1)) passed the test but left the position only 0.001 above ROP (631 vs 630.999), which would look like a tie in the UI. Final: open order = max(EOQ, ceil(1.2·ROP) - on_hand), a clear margin. The test was not changed. | T5.1 PR |
