# 2026-12-10: App: a larger second-opinion chart, and the memo's caveats first

Joshua (with Claude Code), `jm/app-team-feedback`

Two follow-ups from the team's feedback on this branch:

- **Second-opinion slope chart** (Find analogs, `ui.rank_chart`): it shared the panel with the differences and was hard to follow. It now spans the panel, with the differences below it. It's also taller (38 px a rank, was 24), the names are 14 px (were 12), and the lines, dots and legend are larger (the legend is now one row of 4). The differences no longer scroll in a fixed-height box. Spec: `app.md`.
- **Memo PDF** (`memo.py`): "Read before using" (the caveats plus the evaluation result) opens page 1, before the drug and the curve, instead of closing the memo. To keep page 1 whole with a full drug profile, the curve shrinks (3.3 in down to no less than 2.4 in) instead of leaving the year table alone on page 2. The memo test checks the order. Spec: `memo.md`.

No data changed. The memo was checked by rendering page 1. The chart wasn't rendered here: it needs a Gemini key in the app.
