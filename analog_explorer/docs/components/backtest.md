# backtest (app page "Backtest")
Purpose: show how much to trust the finder's curve, on one launch at a time. Pick a past launch, hide it, let the finder choose its analogs from the rest of the pool as if it were new, and compare the predicted curve with what happened and with the typical drug.

Run: the app's Backtest page, or `python -m analog_explorer.backtest caplyta_oral [--scenario torevia]`.

Input: `data/processed/` and a scenario's config (filters, embedder, weights, `top_k`).
Output: nothing saved. `backtest.run` returns the held-out target, its score table and candidates, the top 5 (auto-confirmed), weights, the predicted `uptake_curve`, the actual curve, the typical-drug curve (the analog left out) and the two errors.

Decisions made:
- **One row of the evaluation, in full.** Same target (`evaluate.target_for`: the analog's own indication, first ATC 4 code, route group, dosage form; no evidence), same filters with the analog held out, same scoring without evidence (`use_evidence=False` passed in, whatever `scoring.yaml` says; the evaluation's `--evidence` compares label reads on and off, decisions.md 2026-12-13, but the page shows the text-and-class row), top 5 auto-confirmed, same error (mean absolute gap in share of peak, Q0–Q12) for the finder and the typical drug. Tested: a backtest's errors equal that analog's row in `evaluate.run`.
- **Analogs offered:** usable, with all of Q0–Q12 (`evaluate.held_out_ids`); the page defaults to Caplyta.
- **Auto-confirmed, not reviewed:** a forecaster would reject poor matches (Nuplazid), so a backtest is a floor on the finder. The page says so.
- **All analogs, on request:** a button runs `evaluate.run` for the config's embedder (~20 s, cached per data build) and shows the median gaps and how often the finder is closer. Off by default so the page opens fast.

Result (2026-12-02, TF-IDF): Caplyta: finder 0.091 vs typical 0.189; Latuda: 0.132 vs 0.224, both closer with the finder (the antipsychotics launch slower than a typical oral drug). Across all 258: as in decisions.md 2026-11-18 (finder 0.173, typical 0.169).

Open questions:
- Pick the top 5 after rejecting obvious mismatches (a scripted "forecaster")? Would show the finder with review, not just its floor. Decides: team.
