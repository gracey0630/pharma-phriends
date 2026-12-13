# 2026-12-12: Final deliverables: README, walkthrough notebook, executive memo

Joshua (with Claude Code), `jm/final-deliverables`

For the course's final deliverables: a repo any teammate can clone and re-run, and a 2-page memo for the forecaster / research reviewer.

- **`notebooks/reproduce_results.ipynb`** reruns every number in the memo from the committed `data/processed/` and `data/reference/`.
  - Offline, no key, about 15 s. Committed with its outputs.
  - Sections: the pool; Torevia's ranking with its label reads; the worked session's curve vs the typical oral launch; leave-one-out; backtests; the agent's reads and their review.
  - Each result is checked against the value recorded in the docs (40 checks); the last cell fails if one differs.
  - It calls the finder's own functions, stops it after scoring and builds the curve in memory, so nothing tracked is written.
  - `notebooks/requirements.txt` adds `jupyterlab==4.6.4` on top of `analog_explorer/requirements.txt`.
- **New result: evaluation by therapeutic area** (notebook §4; it was on the pick-up list).
  - Nervous system (41 analogs): finder 0.132 vs 0.152 for the all-analog median. Paired −0.013 (95% interval −0.031 to +0.009); finder closer on 61%.
  - Worse than the median in L (90 analogs, +0.009) and B (14, +0.033).
  - Backtests of Torevia's analogs: the finder is closer for 4 of 5 (Lybalvi is the exception).
- **`docs/executive_memo/`**: the memo, plus the figures the notebook draws (`notebooks/memo_figures.py`, `SAVE_FIGURES = True`).
  - `executive_memo.docx` is the editable source. After editing, export it from Word over `executive_memo.pdf` and check it's still 2 pages.
  - This PDF was printed from an HTML twin of the same text with Word's own Calibri (headless Chrome), because Word's AppleScript refused to save or export here. Word itself counts the `.docx` at 2 pages, with a line or two to spare.
- **`docs/analog_finder_architecture.png`** (plan step 0's last item): the memo's flow figure with the code behind each step.
- **README** rewritten as a clone-and-reproduce guide:
  - quick start;
  - a results table (claim, command, expected value, where it's recorded);
  - the app and its data modes;
  - optional keys and a data rebuild;
  - corrected layout.
  
  Fixes: the download is ~600 MB, not ~1 GB; `epi_funnel` was never built; Torevia's outputs are no longer committed; and the broken `CLAUDE.md#status--handoff` link.
- **Small doc fixes:**
  - `status.md` had Nuplazid's similarity as 0.83; it is 0.8246 (0.82). The notebook caught it.
  - `data_model.md` linked `../eda/README.md`, which exists only on the `eda` branch.

No code under `analog_explorer/` or `pipeline/` changed, and no data changed.

**If step 15 lands before the presentation:**
1. Rerun the notebook and update its recorded values.
2. Update the memo's section 3 and Table 1, then re-export the PDF.
3. Update the README's results table.
