# 2026-12-13: Step 15: label reads on vs off in the evaluation; kept on, as a caveat

Grace (with Claude Code), `gy/step-15-evidence-eval`

- `python -m analog_explorer.evaluate --evidence` runs each hybrid again matching on approved label reads ("+ label reads"): the candidates' reads, and the held-out analog's own (`evaluate.own_reads`: line of therapy, dosing, # competitors at launch). It prints the step 15 bar (`evidence_bar`): paired, on the held-out analogs with an approved read of their own. Without `--evidence` nothing changes.
- **Result** (TF-IDF, 44 analogs with their own reads): mean error 0.154 off, 0.158 on, **+0.004** (95% interval −0.012 to +0.020); median −0.004; better on 55%. Six sleep/epilepsy drugs get much worse (Belsomra, Ongentys, Quviviq, Aptiom, Xadago, Dayvigo); Siliq, Onfi and Hetlioz gain most. Per-analog table in `evaluate.md`.
- **Decision** (decisions.md 2026-12-13): `use_evidence` stays on, with the result as a caveat. The literal bar says off; the difference is within noise. Written down because it reads the bar after seeing the result.
- The caveat shows in the app and the memo: `curve.caveats(use_evidence)` adds `EVIDENCE_CAVEAT` (the curve page's dialog and popover, now 6 caveats; the memo; the CLI), and the memo's accuracy note gives the result instead of "hasn't measured yet". The Backtest page's badge says the evaluation compares the two.
- Not done: the Backtest page with reads on; re-tuning weights; rerunning `--evidence` as reads cover more analogs.

553 tests pass offline.
