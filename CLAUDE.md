# Pharma Phriends: Launch Analog and Input Tool

Team project. Helps a pharma forecaster choose and defend the **trajectory** of a launch forecast (uptake shape, Bass p/q from analog launches). The other input, the **ceiling** (peak patients, M; epi funnel), is out of scope: not built.

## Read first
1. [docs/user_journey.md](docs/user_journey.md): what the tool does, step by step (changes via PR)
2. [docs/data_sources.md](docs/data_sources.md): what we pull, source rules, freshness checks
3. [docs/data_model.md](docs/data_model.md): tables, dependencies, workstreams, build status
4. [docs/decisions.md](docs/decisions.md): decision log and open questions
5. [docs/status.md](docs/status.md): what exists, known issues, open items
6. [docs/implementation_plan.md](docs/implementation_plan.md): how the Analog Explorer (`analog_explorer/`) is built: 17 steps, one PR each, agreed decisions D1–D8, shared contracts between modules
7. [docs/executive_memo/](docs/executive_memo/): the executive memo (the team's write-up, final deliverable); [notebooks/reproduce_results.ipynb](notebooks/reproduce_results.ipynb) reruns the results

**The docs are the spec.** Build code to match them. If the design needs to change, change the doc in the same PR.
## Fixed scope
- US only; novel NDA/BLA brands (NME or new biologic), first indication, no generic entry in the first 3 years
- Pharmacy-dispensed, self-administered (oral or self-injected); no clinic-administered drugs
- Unit = dispensed prescriptions (TRx); analog curves are Medicaid (SDUD), Medicare Part D for cross-checks only
- Analog pool: launches from 2010 onward
- Out of scope for now: fills conversion, access scenarios, Monte Carlo

## Conventions
- Key: `analog_id` = `brand_key` + `route_group` (e.g. `skyrizi_sc`). One analog = brand × route group.
- Time series in long format: `analog_id, source, payer, period, metric, value, pulled_at`
- Never mix Medicaid and Medicare in one curve
- Suppressed SDUD rows (< 11 Rx) are imputed at 5 Rx (bounds 1 and 10, kept as `trx_low` / `trx_high`); `trx` is that mid estimate and `trx_reported` the visible sum. A quarter with no SDUD row is 0 TRx. Both readings are model assumptions, not confirmed with CMS
- Indication, dosing and class come from the **original** approval label (Drugs@FDA ORIG), never DailyMed (current label)
- Agent-extracted values are saved with quote + source link and need human approval before use; the agent fetches from the approved-source list only (data_sources.md) and never overwrites an approved row
- The Analog Explorer matches on approved evidence only. Ranking is deterministic; cards are templates, and the model's second opinion is shown beside the ranking, never changes it (D4)
- Folders: `data/raw/<source>/` downloads, unchanged, plus a manifest (gitignored); `data/reference/` manual / approved tables; `data/processed/` tables built by code; `data/scenarios/<scenario>/` per-forecast outputs (none committed: Torevia starts empty, its worked session is a test fixture; don't commit demo clicks); `data/cache/` embedding cache (gitignored)
- Code: `pipeline/` builds the data; `analog_explorer/` reads `data/processed/` and never changes the pipeline
- Secrets in `.env` (gitignored); see `.env.example`

## How to run
- **Setup:** Python 3.12+: `python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt`. `notebooks/requirements.txt` adds Jupyter; `analog_explorer/requirements.txt` is enough for the tests and the app.
- **Tests:** `pytest analog_explorer/tests` (offline, no key).
- **Data:** `data/processed/` is committed; rebuild only to change or refresh it.
  - `python -m pipeline.build` rebuilds from `data/raw/` (~2 min); `--refresh` re-downloads every source first (~600 MB, about an hour). Refresh before any final build.
  - `python -m pipeline.labels <ApplNo>` downloads the ORIG label and extracts its text.
- **Notebook:** `jupyter lab notebooks/reproduce_results.ipynb` reruns and checks every result in the README's results table (< 1 min); `SAVE_FIGURES = True` redraws the figures in `docs/executive_memo/figures/`. When a recorded result changes, update the notebook's check and the README's results table together, and the write-up if it quotes the number.
- **Finder:** `python -m analog_explorer.finder --scenario torevia`: the interactive confirm loop. Flags: `--auto-confirm`, `--holdout <analog_id>`, `--until filters|embed|score|loop`, `--resume`, `--llm-rank` (the model's blind ranking; needs a key). `python -m analog_explorer.io --scenario torevia` prints the merged config.
- **Evaluation:** `python -m analog_explorer.evaluate` (leave-one-out; `--analogs`, `--out`, `--evidence` for label reads on vs off; errors in `data/cache/evaluation/`). `python -m analog_explorer.backtest caplyta_oral` backtests one launch.
- **Label Research Agent:** needs `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env` to write, `SEC_USER_AGENT` for launch dates.
  - `python -m analog_explorer.research.queue --scenario torevia` lists the reads still needed (`--analogs`, `--fields`, `--todo-only`, `--limit`).
  - `python -m analog_explorer.research --analogs latuda_oral` reads them (`--fields`, `--limit` analogs, default 5; `--redo`; `--dry-run`; `--source-url URL` for a launch-date page a person found; `--max-cost USD`, prices in `analog_explorer/config/llm_prices.yaml`).
- **App:** `streamlit run analog_explorer/app/Home.py` from the repo root. Restart it after editing anything outside `app/views/` (Streamlit reloads pages, not the modules they import).
  - Sign in with a name and a view: **forecaster** (every page) or **label reviewer** (Review label reads only). `ANALOG_EXPLORER_ROLE` in `.env` fixes one view.
  - Data mode in the sidebar: **Demo data** (a sandbox, the default without a key; "Reset demo data") or **Team files** (writes `data/reference/` and `data/scenarios/` like the CLI; commit on purpose).
  - Page details and the demo script: `analog_explorer/docs/components/app.md`. `python -m analog_explorer.app.demo` rebuilds the demo's review queue (`app/demo_evidence.csv`).

## Status
Steps 1–14 of the Analog Explorer are merged, plus the app's backtest page, memo PDF and the model's second opinion (#24, #26), and step 15's comparison of label reads on vs off (#41); the final deliverables are the README, `notebooks/reproduce_results.ipynb` and `docs/executive_memo/`. What exists, known issues and open items are in [docs/status.md](docs/status.md). Handoff notes, newest last, are in [docs/log/](docs/log/) (`ls docs/log`).

## Workflow
- **Small tasks go straight to `main`:** doc edits, open questions, approving or fixing a few `analog_evidence` rows, a small bug fix in one module. `git pull` first, keep the commit small, push right away.
- **Use a branch + PR** (`<workstream>/<topic>`, e.g. `b/sdud-ndc-map`) for work that takes more than a day, adds or reworks a `pipeline/` module, changes a rule in the docs, or rebuilds `data/processed/` (big diffs that collide easily).
- **Analog Explorer steps:** one step = one branch = one PR, merged in plan order, branch `<initials>/step-<NN>-<name>` (e.g. `ab/step-05-scoring`). Each PR has code, tests, its component spec (`analog_explorer/docs/components/<name>.md`) and every doc it changes; another team member reviews and runs the step's "Done when" check. `pytest analog_explorer/tests` stays green offline on `main`: GitHub Actions runs it on every PR and push to `main` (`.github/workflows/tests.yml`); don't merge a PR whose check is red. Full rules: [implementation_plan.md](docs/implementation_plan.md#working-agreements).
- Either way, add a handoff note for anything a teammate should know about: a new file `docs/log/<YYYY-MM-DD>-<n>-<topic>.md` (`<n>` = next number for that day; see [docs/log/README.md](docs/log/README.md)). One file per note, so PRs never conflict on the log. Update [docs/status.md](docs/status.md) when what exists, a known issue or an open item changes.
- When you add or change a table, update its data_model.md build status; when you settle an open question, log it in decisions.md and remove the question. Same commit or PR.