# Pharma Phriends: Launch Analog and Input Tool

Team project. Helps a pharma forecaster choose and defend two launch-forecast inputs: the **ceiling** (peak patients, M) and the **trajectory** (uptake shape, Bass p/q from analog launches).

## Read first
1. [docs/user_journey.md](docs/user_journey.md): what the tool does, step by step (draft; changes via PR)
2. [docs/data_sources.md](docs/data_sources.md): what we pull, source rules, freshness checks
3. [docs/data_model.md](docs/data_model.md): tables, dependencies, workstreams, build status
4. [docs/decisions.md](docs/decisions.md): decision log and open questions
5. [docs/status.md](docs/status.md): what's built, known issues, what to pick up next
6. [docs/implementation_plan.md](docs/implementation_plan.md): how the Analog Finder (`analog_finder/`) is built: 17 steps, one PR each, agreed decisions D1–D8, shared contracts between modules
7. [docs/executive_memo/](docs/executive_memo/): the 2-page executive memo (final deliverable); [notebooks/reproduce_results.ipynb](notebooks/reproduce_results.ipynb) reruns its numbers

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
- The Analog Finder matches on approved evidence only. Ranking is deterministic; the language model writes summary cards and doesn't re-rank (D4)
- Folders: `data/raw/<source>/` downloads, unchanged, plus a manifest (gitignored); `data/reference/` manual / approved tables; `data/processed/` tables built by code; `data/scenarios/<scenario>/` per-forecast outputs (none committed: Torevia starts empty, its worked session is a test fixture; don't commit demo clicks); `data/cache/` embedding cache (gitignored)
- Code: `pipeline/` builds the data; `analog_finder/` (planned) reads `data/processed/` and never changes the pipeline
- Secrets in `.env` (gitignored); see `.env.example`

## How to run
- Setup: Python 3.12+ (`python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt`).
- `python -m pipeline.build` rebuilds everything. The first run downloads ~600 MB (mostly SDUD) and takes about an hour; later runs take ~2 min from `data/raw/`.
- `--refresh` re-downloads every source; do this before any final build.
- `data/processed/` is committed, so you only need to rebuild to change or refresh the data.
- Label helper: `python -m pipeline.labels <ApplNo>` downloads the ORIG label and extracts its text.
- Walkthrough notebook: `pip install -r notebooks/requirements.txt`; `jupyter lab notebooks/reproduce_results.ipynb` reruns every number in the executive memo offline (< 1 min) and checks it against the recorded value; `SAVE_FIGURES = True` rewrites the memo's figures. When a recorded result changes, update the notebook's check, the memo (`docs/executive_memo/executive_memo.docx`, then export the PDF, still 2 pages) and the README's results table together.
- Analog Finder: `pip install -r analog_finder/requirements.txt`; `pytest analog_finder/tests` (offline, no key needed); `python -m analog_finder.io --scenario torevia` prints the merged config and what loads; `python -m analog_finder.finder --scenario torevia` runs the finder (interactive confirm loop; `--auto-confirm`, `--holdout <analog_id>`, `--until filters|embed|score|loop`, `--resume`, `--llm-rank` for the model's blind ranking next to the score's, needs a key); `python -m analog_finder.backtest caplyta_oral` backtests one past launch (also the app's Backtest page); `python -m analog_finder.evaluate` runs the leave-one-out evaluation (`--analogs`, `--out`, `--evidence` to compare label reads on vs off; per-analog errors in `data/cache/evaluation/`); `python -m analog_finder.research.queue --scenario torevia` lists the label reads still needed (`--analogs`, `--fields`, `--todo-only`, `--limit`); `python -m analog_finder.research --analogs latuda_oral` runs the Label Research Agent on them (`--fields`, `--limit` analogs, default 5; `--redo`, `--dry-run`, `--source-url URL` for a launch-date page a person found; `--max-cost USD` stops before the next analog once the run has cost that much, prices in `analog_finder/config/llm_prices.yaml`). Needs `GEMINI_API_KEY` and `GEMINI_MODEL` in `.env` to write, and `SEC_USER_AGENT` for launch dates. `streamlit run analog_finder/app/Home.py` opens the app (run from the repo root; restart it after editing anything outside `app/views/`: Streamlit reloads the pages, not the modules they import). It opens on Sign in: your name and your view, **forecaster** (every page) or **label reviewer** (Review label reads only); no password in the demo, "Switch role" in the sidebar signs out, and `ANALOG_FINDER_ROLE` in `.env` fixes one view. Sidebar: the drug, your name (required to decide) and the data mode: **Demo data** (sandbox copy, the default without `GEMINI_API_KEY`; "Reset demo data" starts it again) or **Team files** (writes `data/reference/` and `data/scenarios/` like the CLI; commit them after). Pages: Overview; Drug profile, where the forecaster starts (pick a saved drug or enter a new one; saved in the sandbox in Demo data, as `analog_finder/scenarios/<slug>.yaml` in Team files; hand-written files only "Save as a new drug"; one made in the app has "Delete this drug"); Review label reads (partial quotes, launch dates and competitor counts need the "checked against the source" tick; in Team files, "Run the Label Research Agent" runs `python -m analog_finder.research` with a cost cap); Find analogs (confirm, reject with a reason, restore, start over; a "Show second opinion" toggle with a key); Uptake curve (caveats to acknowledge on first view; overrides need a reason). `python -m analog_finder.app.demo` rebuilds the demo's fixed review queue (`app/demo_evidence.csv`: the team's reviewed reads with 5 put back to waiting); the demo script is in `app.md`.

## Status
Steps 1–14 of the Analog Finder are merged, plus the app's backtest page, memo PDF and the model's second opinion (#24, #26); the rest, the known issues and what to pick up next are in [docs/status.md](docs/status.md). Handoff notes, newest last, are in [docs/log/](docs/log/) (`ls docs/log`).

## Workflow
- **Small tasks go straight to `main`:** doc edits, open questions, approving or fixing a few `analog_evidence` rows, a small bug fix in one module. `git pull` first, keep the commit small, push right away.
- **Use a branch + PR** (`<workstream>/<topic>`, e.g. `b/sdud-ndc-map`) for work that takes more than a day, adds or reworks a `pipeline/` module, changes a rule in the docs, or rebuilds `data/processed/` (big diffs that collide easily).
- **Analog Finder steps:** one step = one branch = one PR, merged in plan order, branch `<initials>/step-<NN>-<name>` (e.g. `ab/step-05-scoring`). Each PR has code, tests, its component spec (`analog_finder/docs/components/<name>.md`) and every doc it changes; another team member reviews and runs the step's "Done when" check. `pytest analog_finder/tests` stays green offline on `main`: GitHub Actions runs it on every PR and push to `main` (`.github/workflows/tests.yml`); don't merge a PR whose check is red. Full rules: [implementation_plan.md](docs/implementation_plan.md#working-agreements).
- Either way, add a handoff note for anything a teammate should know about: a new file `docs/log/<YYYY-MM-DD>-<n>-<topic>.md` (`<n>` = next number for that day; see [docs/log/README.md](docs/log/README.md)). One file per note, so PRs never conflict on the log. Update [docs/status.md](docs/status.md) when what exists, a known issue or the pick-up list changes.
- When you add or change a table, update its data_model.md build status; when you settle an open question, log it in decisions.md and remove the question. Same commit or PR.