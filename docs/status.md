# Status

What exists, known issues and open items. Keep it current in the PR that changes it. What changed and when is in [log/](log/); why is in [decisions.md](decisions.md).

## What exists
**Data** (`pipeline/`, `python -m pipeline.build`; tables in [data_model.md](data_model.md))
- `data/processed/`: `analogs.csv` (426 analogs: 332 oral, 94 sc; every NME / new BLA approved 2010–2025), `sdud_quarterly.csv` (Medicaid TRx 2010Q1–2026Q1), `ndc_map.csv`, `launch_curves.csv` (share of the Q0–Q28 peak), `analog_features.csv`, `bass_fits.csv` (268 fits), `indication_history.csv`, `medicaid_enrollment.csv`.
- `checks.md`: the validation report. **261 analogs are usable** (213 oral, 48 sc); every left-out brand is listed with the reason.
- `data/reference/analog_evidence.csv`: label reads (line of therapy, dosing, launch date, # competitors) with quote and link: the seed 8 and Torevia's 37 tier 1–2 analogs. Nothing is waiting (128 approved, 4 rejected).

**Analog Explorer** (`analog_explorer/`; one spec per module in [components/](../analog_explorer/docs/components/))
- **Finder** (`finder/`): filters, TF-IDF profile text (RxBERT optional), hybrid score, confirm loop, similarity-weighted curve with its range, template summary cards; CLI `python -m analog_explorer.finder`.
- **AI second opinion** (`finder/llm_rank.py`, needs a key): the model ranks the candidates blind; shown beside the score's ranking, never changes it.
- **Evaluation** (`evaluate.py`, `backtest.py`): leave-one-out over 258 launches; `--evidence` compares label reads on vs off.
- **Label Research Agent** (`research/`): approved-source gate, work queue, label / SEC launch-date / competitor readers, checks, review. Runs from the CLI or the app's review page (Team files, with a cost cap).
- **App** (`app/`, `streamlit run analog_explorer/app/Home.py`): sign-in as forecaster or label reviewer; Overview, Drug profile, Find analogs, Uptake curve (PDF memo), Review label reads, Backtest. Data modes: Demo data (a sandbox with 5 real reads waiting) and Team files.
- Example drugs: Torevia (schizophrenia; opens with nothing confirmed, its worked session is a test fixture) and Cefrava (acute migraine). [example_drug.md](example_drug.md).
- 555 offline tests; CI runs them on every PR.

**Deliverables:** the [README](../README.md), [notebooks/reproduce_results.ipynb](../notebooks/reproduce_results.ipynb) (reruns and checks every result, 47 checks), [executive_memo/](executive_memo/) (the team's write-up) and [architecture_diagram.png](architecture_diagram.png) (a screenshot of the team's Lucid document, page "Analog Explorer Workflow"; replace it after changing the diagram there).

## Known issues
**Results**
- **The finder doesn't beat the typical-drug curve.** Median error over 258 launches: TF-IDF hybrid 0.173 vs the all-analog median 0.169 (interval spans 0). RxBERT 0.177 missed the adoption bar, so TF-IDF stays. Weights change only if an evaluation beats the current error by ≥ 0.01 with the interval excluding 0 (decisions.md 2026-11-18).
- **Label reads didn't measurably help** (step 15, decisions.md 2026-12-13): 44 launches with their own reads, mean error +0.004 with reads on (−0.012 to +0.020). Kept on, shown as a caveat in the app and memo. Six drugs got much worse (Belsomra, Quviviq, Dayvigo for sleep; Ongentys, Xadago for Parkinson's; Aptiom for epilepsy).
- **Reads favour drugs that have them.** Only 40 of Torevia's 213 candidates have reads, so below Torevia's top 6 the order is mostly "has reads", not "alike" (7th: Viibryd, 0.64). Nuplazid still ranks 3rd; the forecaster rejects it in the confirm loop.

**Data**
- **Medicaid only, with assumptions:** a quarter with no SDUD row is read as 0 Rx and a suppressed row as < 11 Rx (imputed at 5); neither is confirmed with CMS.
- **Peak not confirmed** for 97 of the 261 usable analogs (2019+ launches): share of peak is an upper bound ("≤ X"), e.g. Caplyta and Lybalvi. 105 still peak in their last quarter.
- **Thin or odd curves:** 96 analogs have < 12 SDUD quarters; 37 have > 20% of Q3–Q20 TRx imputed; 106 of 268 Bass fits are weak. `late_launch` flags 19 analogs whose Medicaid uptake starts > 1 year after approval.
- **Pool gaps:** clinic-administered sc products are still in (e.g. Prolia, Evenity; no flag); 16 `INJECTABLE;INJECTION` brands are out until their route is read; 26 analogs have no ATC class and 9 have several; 2026 approvals aren't in the NME compilation; the Purple Book URL changes monthly (`pipeline/fda.py`).
- **`label_expansion_in_window` over-flags:** it counts every efficacy supplement.
- **Launch dates:** approved for 12 analogs; the rest use the first SDUD quarter. Otezla, Tremfya, Skyrizi and Sotyktu's dates were rejected as forecasts and Cosentyx's wasn't found. Ibrance has a suppressed SDUD row before its approval.
- **Copied evidence columns are behind** in `analogs.csv` / `analog_features` until a full rebuild with `--refresh` (the finder reads `analog_evidence.csv` directly). Don't commit a rebuild from an old `data/raw/`.
- **Empty on purpose:** `cost per unit`; `market size` and `fills per patient` are dropped but still columns.

**App and tools**
- **Data modes:** with a Gemini key the app starts in Team files, which writes the real files. A drug saved in Team files can only be saved as a new drug from Demo data. Never commit demo clicks in `data/scenarios/` (`git restore data/scenarios/torevia/`).
- **Drug profile:** typing an ATC code and pressing Enter saves the bare code as a new option; "Save changes" keeps no history; two people saving one drug at once isn't handled.
- **Cards** are templates; model-written cards (`summaries: auto|gemini`) haven't run live.
- **Order of entry** isn't scored (the 2010+ pool gives wrong orders).
- **RxBERT** downloads 433 MB (a pickle) and states no license (decisions.md 2026-11-18; revisit before outside use).

## Open items
1. **Final check:** a teammate's fresh-clone run of [Final verification](implementation_plan.md).
2. **Launch dates by hand** with `--source-url`: the 28 the agent couldn't find (list in log 2026-12-08), plus real launch announcements for Otezla, Tremfya, Skyrizi, Sotyktu and Cosentyx.
3. **Label-reader follow-ups:** the 2026-12-06 rules in the label prompt and `line_cross_check`; the 2026-12-07 forecast rule in `extract.py` and the review page; #31's review notes (competitor-quote dates are first approvals, generic filtering in code, launch point `max(first Medicaid quarter, approval)`); retrying a rejected read (extract.md).
4. **More reads:** the other 221 usable analogs (CLI or the review page), then rerun `evaluate --evidence`. Decide whether mismatching evidence should rank an analog below one with none (score.md).
5. **Other label reads:** self-injected vs clinic-given for every sc analog; the route of the 16 injectables; approval letters, to tell which supplements added an indication.
6. **Data:** same-class competitors and `units_per_rx` in SDUD; what to do with missing ATC classes; a full `--refresh` rebuild.
7. **EDA (`eda` branch):** `pool_funnel`, `suppression` and `volume_vs_shape` still use the old blank-quarter rule; notebooks that read `share_of_peak` shift with the Q0–Q28 peak once `main` is merged in.
8. **Team:** remove the dropped columns from `analogs.csv` or keep them empty (decisions.md, open questions).
