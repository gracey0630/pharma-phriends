# 2026-12-02: app: typical-drug curve, backtest page, memo PDF

Gabrielle, `gp/app-baseline-backtest-memo`, on top of PR #21

curve page: the typical drug (median of every usable analog in the route group, `curve.typical_curve`) dashed next to the weighted curve, a Typical column, and a "Memo (PDF)" download (`memo.py`). New Backtest page and `python -m analog_explorer.backtest`: hold out a past launch, compare the finder's curve with the actual and typical ones (Caplyta 0.091 vs 0.189). Specs `backtest.md`, `memo.md`; app.md, curve.md, decisions.md. 13 new tests (376). No data changed.
