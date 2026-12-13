# 2026-12-13: The review page can run the Label Research Agent

Grace (with Claude Code), `gy/app-run-agent` (stacked on `gy/demo-real-reads`)

- Review label reads has a **"Run the Label Research Agent"** expander above the filters: analogs (default 3, from the top of the drug's work queue), fields (default all) and a cost cap (default USD 1.00). It calls the CLI's own `main` (`state.run_agent`), so the rules and storage are the CLI's: reads are appended to `data/reference/analog_evidence.csv`, waiting; no existing line changes; approved items aren't read again and waiting ones are skipped; the run report goes to `data/raw/research/runs/`.
- Enabled only in **Team files**, with `GEMINI_API_KEY` and the user's name. Disabled in Demo data (the demo queue is fixed). Launch dates are left out without `SEC_USER_AGENT`. A model with no price in `llm_prices.yaml` is refused (the cap couldn't be kept).
- The log shows line by line while it runs and stays in the expander afterwards. One run at a time per app process (`state.AGENT_LOCK`); leaving the page stops the run but keeps the analogs already read.
- **A run spends money and writes the team file:** commit the new rows (and their review) like any other change to `data/reference/`.
- Tests replace the CLI's `main`, so they stay offline and free. Not yet clicked with a real key: the first real run is a reviewer's call.

549 tests pass offline.
