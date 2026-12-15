# Analog Explorer

A US launch forecast depends on two inputs: how big the brand can get (the **ceiling**) and how fast it gets there (the **trajectory**, usually Bass p and q borrowed from past launches). This tool helps a forecaster choose and defend the trajectory; the ceiling is out of scope. It finds comparable past launches and has the forecaster confirm 3–5 of them. It then turns their Medicaid uptake into a similarity-weighted curve with its full range. Every label fact behind a match is quoted, linked and approved by a person.

<img src="docs/architecture_diagram.png" alt="Architecture: Stage 1, the Label Research Agent, reads approved sources and a person reviews each value; Stage 2, the Analog Recommender, ranks candidates for the target drug, the forecaster confirms them, and the tool shows the uptake curve. An optional LLM second opinion is shown beside the ranking only." width="75%">

**Final deliverables**
- [Executive memo](docs/executive_memo/executive_memo.pdf): the team's 3-page write-up: problem, approach, results, recommendations for label reviewers and forecasters, limitations.
- [Walkthrough notebook](notebooks/reproduce_results.ipynb): reruns every result below, offline, in under a minute.
- The app: `streamlit run analog_explorer/app/Home.py`.

**Scope:** US only; novel brands (new molecular entity or new biologic) approved 2010 onward, first indication, no generic within 3 years; pharmacy-dispensed, oral or self-injected. The unit is dispensed prescriptions (TRx) from Medicaid State Drug Utilization Data (SDUD). Details: [user_journey.md](docs/user_journey.md).

## Quick start (offline, no API key)
You need git and Python 3.12+. The data the notebook and the app read is committed, so nothing has to be downloaded or rebuilt.

```bash
git clone https://github.com/gracey0630/pharma-phriends.git && cd pharma-phriends
python3.13 -m venv .venv && source .venv/bin/activate      # any Python 3.12+
pip install -r notebooks/requirements.txt                    # the whole project plus Jupyter
pytest analog_explorer/tests -q                                # all pass, offline
jupyter lab notebooks/reproduce_results.ipynb                # then Run > Run All Cells
streamlit run analog_explorer/app/Home.py                      # the app, at http://localhost:8501
```

<details>
<summary>Setup problems</summary>

- **Python older than 3.12** (macOS ships 3.9): install a newer one first, e.g. `brew install python@3.13`.
- **Apple silicon:** build the venv from a native Python (`python -c "import platform; print(platform.machine())"` prints `arm64`). An Intel Anaconda Python makes some packages (e.g. `cryptography`) build from source and fail.
- **Linux without a GPU:** install the CPU build of torch first, as CI does: `pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu`. Torch is used only by the optional RxBERT embedder.
- Only the tests and the app: `pip install -r analog_explorer/requirements.txt` is enough.
</details>

## Results
The notebook reruns each result and checks it against the value recorded in the docs; its last cell fails if any differs. "Error" is the mean absolute gap between predicted and actual share of peak per quarter over the first 3 years (Q0–Q12); lower is better.

| Result | Rerun | Expected |
|---|---|---|
| The analog pool | notebook §1 | 426 launches; 261 usable curves (213 oral, 48 sc); 268 Bass fits, 106 weak |
| Torevia's top candidates | notebook §2 | Rexulti 0.88, Vraylar 0.84, Nuplazid 0.82, Caplyta 0.81, Latuda 0.76, Lybalvi 0.69 |
| Torevia's uptake curve (Nuplazid rejected, 5 confirmed) | notebook §3 | year 3 ≤ 0.49 of peak (range 0.19–0.80) vs 0.60 for the typical oral launch |
| Leave-one-out accuracy, 258 launches | notebook §4, `python -m analog_explorer.evaluate` | recommender 0.173 vs typical drug 0.169; paired +0.004 (95% interval −0.010 to +0.020); recommender closer for 48% |
| Accuracy by therapeutic area | notebook §4 | nervous system (41 launches): 0.132 vs 0.152, closer for 61%, interval spans 0 |
| Label reads on vs off (step 15) | notebook §4, `python -m analog_explorer.evaluate --evidence` | 44 launches with their own reads: 0.154 off, 0.158 on, +0.004 (−0.012 to +0.020); no measurable change, kept on as a caveat |
| Backtests of Torevia's analogs | notebook §5, `python -m analog_explorer.backtest caplyta_oral` | Caplyta 0.091 vs 0.189; Latuda 0.132 vs 0.224; recommender closer for 4 of 5 |
| Label Research Agent and review | notebook §6 | 96 agent values for 41 analogs, all approved, 17 edited first; 4 seed launch dates rejected |
| RxBERT instead of TF-IDF (433 MB download, not in the notebook) | `python -m analog_explorer.evaluate --embedders tfidf rxbert` | 0.177; misses the adoption bar, TF-IDF stays |
| The AI's blind second opinion (needs a key) | `python -m analog_explorer.finder --scenario torevia --llm-rank --until score` | same top 6; 4 of the top 5 and 8 of the top 10 agree, Spearman +0.90 (one live run, 2026-12-13) |

`SAVE_FIGURES = True` in the notebook's first cell redraws the figures (`docs/executive_memo/figures/`).

## Use the app
Sign in with your name and a view (no password; it's a demo):
- **Forecaster:** Drug profile (Torevia, Cefrava, or a new drug) → Find analogs (confirm or reject candidates; an optional AI second opinion) → Uptake curve (the weighted curve and a one-drug PDF memo). Overview and Backtest too.
- **Label reviewer:** Review label reads: approve, edit or reject each value the agent read.

The sidebar's data mode decides what gets written:
- **Demo data:** a sandbox with a fixed review queue of 5 real label reads. Nothing in the repo changes; "Reset demo data" starts it again.
- **Team files:** writes `data/reference/` and the drug files like the CLI. Commit a review or a new drug on purpose, never demo clicks in `data/scenarios/`.

## Optional: API keys
`cp .env.example .env` (gitignored), then fill in:
- `GEMINI_API_KEY`, `GEMINI_MODEL`: the Label Research Agent (CLI, or "Run the Label Research Agent" on the review page, with a cost cap) and the AI second opinion.
- `SEC_USER_AGENT`: launch dates from SEC EDGAR.

Commands and costs are in [CLAUDE.md](CLAUDE.md#how-to-run).

## Optional: rebuild the data
`data/processed/` is committed. `python -m pipeline.build --refresh` re-downloads every source (~600 MB, 1–1.5 h) and rebuilds; don't commit a rebuild from old downloads. `data/processed/checks.md` is the validation report; sources and freshness rules are in [data_sources.md](docs/data_sources.md).

## Known limitations
The memo's limitations and [status.md](docs/status.md#known-issues) have the full list. The ones that matter most:
- **Medicaid only.** Commercial or Medicare uptake may differ. Suppressed SDUD counts (< 11 Rx) are imputed at 5 and a quarter with no row counts as 0; CMS hasn't confirmed either reading.
- **No average accuracy gain yet.** Matched analogs aren't closer to actual launches than the typical-drug curve, and the reviewed label reads didn't measurably change that (step 15).
- **Label reads exist only for the seed 8 and Torevia's 37 nervous-system analogs** (40 of Torevia's 213 candidates have one). Below the top six the ranking favors drugs that have reads.
- **Not a forecast.** There's no ceiling (epi funnel), access, persistence or Monte Carlo yet; the curve is share of peak, so it describes speed, not size.

## Docs
- [docs/status.md](docs/status.md): what exists, known issues, open items. [docs/decisions.md](docs/decisions.md): decision log. [analog_explorer/docs/components/](analog_explorer/docs/components/): one spec per module. [docs/log/](docs/log/): handoff notes.
- Working rules: [CLAUDE.md](CLAUDE.md#workflow).

## Team
- Christina He, Joshua Mazher, Gabrielle Park, Grace Yoon
- Industry Mentor: Pushpendra Arora, Director, Head of Data Products & AI Ready Data - Global Regulatory Affairs at Johnson & Johnson Innovative Medicine
