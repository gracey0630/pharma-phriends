# 2026-12-11: Every label read decided; evidence on in matching; Torevia starts empty

Grace (with Claude Code), `gy/evidence-review`

- **Review done.** Every waiting row of `analog_evidence.csv` is decided (Grace Yoon, through `review.decide`): 82 rows, 62 approved as read, 16 approved with an edit, 4 rejected. Edits and reasons in decisions.md 2026-12-11. The 4 rejected rows are the Claude Code seed launch dates that quote a forecast (Otezla, Tremfya, Skyrizi, Sotyktu). The 28 launch dates the agent couldn't find (no SEC filing, or forecasts only) were never rows; they're still to do by hand.
- **`use_evidence: true`** in `scoring.yaml`, before the step-15 evaluation. Torevia's top 6 keep their order; drugs from other areas with matching reads now rank 7th onward at about 0.6 (Viibryd 0.64). `evaluate.run` no longer refuses evidence on; it and the Backtest page match without evidence and say so. Next: step 15's comparison, in its own PR (bar in decisions.md).
- **Screens that said label reads don't count** now say they do: Overview's data limits (with the lift for analogs that have reads), the Drug profile help texts, and the Backtest badge (unlike Find analogs, no label reads). The memo PDF's accuracy note says these analogs were also matched on label reads, which the evaluation hasn't measured (`MemoInputs.use_evidence`).
- **Dosing fix:** `score.doses_per_week` reads "3 times daily" as 21 a week (it read once daily). No approved value used digits after the review, so no score changed from it.
- **`data/scenarios/torevia/` is no longer committed.** Torevia opens with nothing confirmed in Team files, Demo data and the CLI. The worked session, replayed by the CLI with evidence on (same decisions, new weights 0.17–0.22, year 3 ≤ 0.49), is now `analog_explorer/tests/fixtures/scenarios/torevia/` for the app tests. After a demo in Team files, `git restore data/scenarios/torevia/`. Plan step 16 no longer commits demo outputs.
- **`data/processed/` not rebuilt.** The copied evidence columns in `analogs.csv` / `analog_features` are behind until the next full rebuild with `--refresh`; the finder reads `analog_evidence.csv` directly, and a rebuild showed the approved launch dates move no launch curve. A rebuild from an older `data/raw/` also rewrote `sdud_quarterly` and other tables, so it wasn't committed.

538 tests pass offline.
