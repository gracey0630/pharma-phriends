# 2026-11-18: Analog Finder steps 2–7, finder core

Joshua, `jm/step-02-07-finder-core`

target drug (Torevia's profile), hard filters + holdout, TF-IDF profile embeddings, hybrid scoring, confirm loop and the weighted uptake curve; `python -m analog_explorer.finder --scenario torevia` runs end to end offline. 133 tests. Decisions per step in decisions.md (2026-11-18) and `analog_explorer/docs/components/`. `pipeline/checks.py`: the funnel rules moved into `funnel_steps()` / `usable()` so the finder shares them; `checks.md` unchanged. Torevia (TF-IDF, provisional weights): Rexulti, Vraylar, Nuplazid, Caplyta, Latuda, Lybalvi rank 1–6; the demo outputs reject Nuplazid (Parkinson's psychosis) and confirm the 5 expected analogs; year-3 weighted share ≤ 0.48 of peak (band 0.19–0.80). Holdout runs write to gitignored `data/scenarios/<scenario>-holdout-<ids>/`. Shared contracts: candidate table and `uptake_curve` gain columns (additive).
