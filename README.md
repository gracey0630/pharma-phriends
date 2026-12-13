# Pharma Phriends: Launch Analog and Input Tool

Helps a pharma forecaster choose and defend the two inputs a US launch forecast depends on: how big the brand can get (the **ceiling**) and how fast it gets there (the **trajectory**, usually Bass p and q borrowed from past launches). The tool finds comparable past launches and has the forecaster confirm 3–5 of them. It then turns their Medicaid uptake into a similarity-weighted curve with its full range. Every label fact behind a match is quoted, linked and approved by a person.

![How the tool works: public data and reviewed label facts build the analog library ahead of time; for each new drug the forecaster enters a profile, the finder ranks candidates, the forecaster confirms 3-5, and the tool draws the uptake curve and memo](docs/executive_memo/figures/how_it_works.png)

**Final deliverables**
- [Executive memo](docs/executive_memo/executive_memo.pdf): 2 pages for forecasters and research reviewers ([editable .docx](docs/executive_memo/executive_memo.docx)).
- [Walkthrough notebook](notebooks/reproduce_results.ipynb): reruns every number in the memo, offline, in under a minute.
- The app: `streamlit run analog_finder/app/Home.py`.

**Fixed scope:**
- US only.
- Novel brands (new molecular entity or new biologic) approved 2010 onward, first indication, no generic within 3 years.
- Pharmacy-dispensed and oral or self-injected.
- Unit: dispensed prescriptions (TRx) from Medicaid State Drug Utilization Data (SDUD).

Details: [docs/user_journey.md](docs/user_journey.md).

## Quick start (offline, no API key)
You need git and Python 3.12+ (CI uses 3.13). The data the notebook and the app read (`data/processed/`, `data/reference/`) is committed, so nothing has to be downloaded or rebuilt first.

```bash
git clone https://github.com/gracey0630/pharma-phriends.git && cd pharma-phriends
python3.13 -m venv .venv && source .venv/bin/activate      # any Python 3.12+
pip install -r notebooks/requirements.txt                    # the whole project plus Jupyter (torch is the large one)
pytest analog_finder/tests -q                                # 542 passed, offline (2026-12-12)
jupyter lab notebooks/reproduce_results.ipynb                # then Run > Run All Cells
streamlit run analog_finder/app/Home.py                      # the app, at http://localhost:8501
```

To run the notebook without opening it (it fails if any result differs from the recorded value):
```bash
jupyter nbconvert --to html --execute notebooks/reproduce_results.ipynb --output-dir /tmp/pharma-phriends
```

Setup notes:
- **Python older than 3.12** (macOS ships 3.9)? Install a newer one first, e.g. `brew install python@3.13`.
- **Apple silicon:** build the venv from a native Python. `python -c "import platform; print(platform.machine())"` must print `arm64`. An Intel Anaconda Python prints `x86_64`, and some packages (e.g. `cryptography`) then try to build from source and fail.
- **Linux without a GPU:** install the CPU build of torch first, as CI does: `pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu`. Torch is used only by the optional RxBERT embedder.
- To run only the tests and the app, `pip install -r analog_finder/requirements.txt` is enough.

## Reproduce the results
Each row is a claim in the memo, where to rerun it, and the value you should get. The notebook's sections check all of them; its last cell fails if any differs.

| Result | Rerun | Expected | Recorded in |
|---|---|---|---|
| The analog pool | notebook §1 | 426 launches; 261 usable curves (213 oral, 48 sc); 268 Bass fits, 106 weak | `data/processed/checks.md` |
| Torevia's top candidates | notebook §2, or `python -m analog_finder.finder --scenario torevia --until score` | Rexulti 0.88, Vraylar 0.84, Nuplazid 0.82, Caplyta 0.81, Latuda 0.76, Lybalvi 0.69 | [status.md](docs/status.md) |
| Torevia's uptake curve (Nuplazid rejected, 5 confirmed) | notebook §3, or the app: Find analogs, then Uptake curve | year 3 ≤ 0.49 of peak (range 0.19–0.80) vs 0.60 for the typical oral launch | `analog_finder/tests/fixtures/scenarios/torevia/` |
| Leave-one-out accuracy, 258 launches | notebook §4, or `python -m analog_finder.evaluate` (~15 s) | finder 0.173 vs typical drug 0.169; paired +0.004 (95% interval −0.010 to +0.020); finder closer for 48% | [decisions.md](docs/decisions.md) 2026-11-18 |
| Accuracy by therapeutic area | notebook §4 | nervous system (41 launches): 0.132 vs 0.152, closer for 61%, interval spans 0 | first computed in the notebook (2026-12-12) |
| Backtests of Torevia's analogs | notebook §5, or `python -m analog_finder.backtest caplyta_oral` | Caplyta 0.091 vs 0.189; Latuda 0.132 vs 0.224; finder closer for 4 of 5 | [backtest.md](analog_finder/docs/components/backtest.md) |
| Label Research Agent and review | notebook §6 | 96 agent values for 41 analogs, all approved, 17 edited first; 4 seed launch dates rejected | [decisions.md](docs/decisions.md) 2026-12-11 |
| RxBERT instead of TF-IDF (not in the notebook: 433 MB download) | `python -m analog_finder.evaluate --embedders tfidf rxbert` | 0.177; misses the adoption bar, TF-IDF stays the default | [decisions.md](docs/decisions.md) 2026-11-18 |
| The AI's blind second opinion (needs a key) | `python -m analog_finder.finder --scenario torevia --llm-rank --until score` | same top 6; 4 of the top 5 and 8 of the top 10 agree, Spearman +0.90; Nuplazid 3rd → 6th (one live run, 2026-12-13, label reads on) | [llm_rank.md](analog_finder/docs/components/llm_rank.md) |

"Error" throughout is the mean absolute gap between predicted and actual share of peak per quarter over the first 3 years (Q0–Q12); lower is better.

**The memo's figures** come from the notebook: set `SAVE_FIGURES = True` in its first code cell and run it. That rewrites `docs/executive_memo/figures/` and `docs/analog_finder_architecture.png`. The memo's text lives in the `.docx`; after editing it, export it over `executive_memo.pdf` (Word: File > Save As > PDF) and check it's still 2 pages.

## Use the app
```bash
streamlit run analog_finder/app/Home.py     # from the repo root
```
Sign in with your name and a view (no password; it's a demo):
- **Forecaster** (every page):
  1. **Drug profile:** pick Torevia or enter a new drug.
  2. **Find analogs:** candidate cards show the data behind each similarity feature. Confirm or reject (a rejection needs a reason); the optional AI second opinion appears above them, and its other picks can be added to decide on.
  3. **Uptake curve:** acknowledge the caveats; weights can be overridden with a reason; Bass fits are listed; a one-drug PDF memo downloads once 3+ analogs are confirmed.
  
  Overview and Backtest are there too.
- **Label reviewer:** Review label reads only. Approve, edit or reject each value; partial quotes, launch dates and competitor counts need the "checked against the source" tick.

The sidebar's data mode decides what gets written:
- **Demo data** (the default without a Gemini key) is a sandbox under `data/cache/app_demo/` with sample label reads. "Reset demo data" starts it again, and nothing in the repo changes.
- **Team files** writes `data/reference/analog_evidence.csv`, `data/scenarios/<drug>/` and drugs saved in the app (`analog_finder/scenarios/<drug>.yaml`), like the CLI. Commit a review or a new drug on purpose. Demo clicks in `data/scenarios/` are never committed: delete the folder to start over.

`ANALOG_FINDER_ROLE` in `.env` can fix one view. Restart the app after editing anything outside `app/views/`.

## Optional: with API keys
`cp .env.example .env`, then fill in what you need. `.env` is gitignored.

| Variable | What it unlocks |
|---|---|
| `GEMINI_API_KEY`, `GEMINI_MODEL` | The Label Research Agent writes rows (without a key it's a dry run), Gemini-written candidate cards (`--summaries gemini`), and the AI second opinion (`--llm-rank`, or the toggle in Find analogs). The agent's model is `gemini-4-hydrogen`; prices are in `analog_finder/config/llm_prices.yaml`. |
| `SEC_USER_AGENT` | Launch dates from SEC EDGAR, which requires a descriptive User-Agent with your contact. |
| `ANALOG_FINDER_ROLE` | Fixes the app's view to `forecaster` or `reviewer`. |

`OPENFDA_API_KEY` is listed in `.env.example` but nothing reads it yet.

```bash
python -m analog_finder.research.queue --scenario torevia --todo-only   # label reads still needed, in order
python -m analog_finder.research --analogs latuda_oral --dry-run        # print what the agent would write
python -m analog_finder.research --analogs latuda_oral --max-cost 1     # write approved=false rows for review
```
The first live batch (74 label reads and 9 launch dates for 37 analogs) cost about $1.42. Competitor counts use web search and cost more (about $5 for 9 analogs). `--max-cost` stops a run before the next analog once it reaches the cap.

## Optional: rebuild the data from source
`data/processed/` is committed; rebuild only to refresh or change it.
```bash
python -m pipeline.build --refresh   # re-download every source (~600 MB, mostly SDUD; 1-1.5 h), then build
python -m pipeline.build             # rebuild from data/raw/ (a few minutes)
```
- Both need the network: the SDUD catalog and the RxClass version are checked on every build.
- Don't commit a rebuild made from old downloads; it changes `sdud_quarterly.csv` and other tables. Refresh first.
- The Purple Book file is published monthly; update its URL in `pipeline/fda.py`.
- `data/processed/checks.md` is the validation report (pool funnel, flags, exclusions).
- `python -m pipeline.labels <ApplNo>` downloads an original approval label and extracts its text.

Sources, their hosts and freshness rules are in [data_sources.md](docs/data_sources.md).

## Repository layout
```
notebooks/          reproduce_results.ipynb (reruns the memo's numbers), memo_figures.py, requirements.txt
analog_finder/      the Analog Finder: reads data/, never changes the pipeline
├── finder/         target, filters, embed (TF-IDF / RxBERT), score, loop (confirm), curve, summarize, llm_rank
├── research/       Label Research Agent: sources (approved-source gate), queue, extract, verify, review
├── app/            Streamlit app (Home.py, views/), demo sandbox
├── evaluate.py     leave-one-out evaluation;  backtest.py: one held-out launch;  memo.py: the app's PDF
├── config/         scoring weights, approved sources, LLM prices;  scenarios/: drug profiles (torevia.yaml)
├── tests/          offline tests (FakeLLM, fixtures; CI runs them on every PR)
└── docs/components/  one spec per module
pipeline/           builds data/processed/ from public sources: fda, sdud, ndc, rxclass, enrollment,
                    curves, features, bass, labels, checks, build
data/
├── raw/            downloads, unchanged, + manifest (gitignored)
├── reference/      analog_evidence.csv: label reads with quote, link and who approved them
├── processed/      tables built by code (committed): analogs, sdud_quarterly, launch_curves,
│                   analog_features, bass_fits, ndc_map, ... and checks.md
├── scenarios/<s>/  the finder's outputs per drug (not committed)
└── cache/          embeddings, the app's demo sandbox, evaluation output (gitignored)
docs/               the spec docs below, executive_memo/, log/ (handoff notes), archive/
```

## Docs
| Doc | What's in it |
|---|---|
| [docs/executive_memo/](docs/executive_memo/) | The 2-page executive memo (PDF and editable .docx) and its figures. Not the app's one-drug memo PDF (`analog_finder/memo.py`). |
| [docs/user_journey.md](docs/user_journey.md) | What the tool does, step by step |
| [docs/data_sources.md](docs/data_sources.md) | What we pull, from where, source rules, freshness checks |
| [docs/data_model.md](docs/data_model.md) | Tables, dependencies, build status |
| [docs/decisions.md](docs/decisions.md) | Decision log and open questions |
| [docs/status.md](docs/status.md) | What's built, known issues, what to pick up next |
| [docs/implementation_plan.md](docs/implementation_plan.md) | How the Analog Finder was built: 17 steps, decisions D1–D8, module contracts |
| [docs/example_drug.md](docs/example_drug.md) | Torevia, the fictional example drug |
| [docs/analog_finder_architecture.png](docs/analog_finder_architecture.png) | The flow above, with the code behind each step |
| [analog_finder/docs/components/](analog_finder/docs/components/) | One spec per Analog Finder module |
| [docs/log/](docs/log/) | Handoff notes, one file each, newest last |
| [CLAUDE.md](CLAUDE.md) | Short project briefing (loaded by Claude Code; useful for anyone) |

## Known limitations
The memo's section 5 and [status.md](docs/status.md#known-issues-details-in-checksmd) have the full list. The ones that matter most:
- **Medicaid only.** Commercial or Medicare uptake may differ. Suppressed SDUD counts (< 11 Rx) are imputed at 5 and a quarter with no row counts as 0; CMS hasn't confirmed either reading.
- **No average accuracy gain yet.** Matched analogs aren't closer to actual launches than the typical-drug curve. The evaluation matches on indication text and class only; whether the reviewed label reads help is the next test (plan step 15).
- **Label reads exist for Torevia's nervous-system analogs only** (40 of its 213 candidates). Below the top six the ranking favors drugs that have reads.
- **Not a forecast.** There's no ceiling (epi funnel), access, persistence or Monte Carlo yet; the curve is share of peak, so it describes speed, not size.

## Team and working together
Christina, Gabrielle, Grace and Joshua.
- Small changes go straight to `main`; bigger work goes on a branch with a PR. GitHub Actions runs `pytest analog_finder/tests` on every PR and push to `main` ([tests.yml](.github/workflows/tests.yml)).
- Change a rule, a table or a journey step only together with its doc, and add a handoff note to `docs/log/`.
- Full rules: [CLAUDE.md](CLAUDE.md#workflow) and [implementation_plan.md](docs/implementation_plan.md#working-agreements).
