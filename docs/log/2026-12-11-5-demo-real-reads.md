# 2026-12-11: Demo data is a fixed review queue of real reads

Grace (with Claude Code), `gy/demo-real-reads` (stacked on `gy/evidence-review`)

- `app/demo_evidence.csv` is now a whole evidence file: the team's reviewed reads, with 5 put back to the agent's original read, waiting (`demo.DEMO_ROWS`): Caplyta's line of therapy (approve), Nurtec's dosing (edit, then approve), Tremfya's launch date (reject: a forecast), Rexulti's line of therapy and Lybalvi's competitor count (left waiting). The sandbox copies only that file. The 15 `agent:fake` sample reads and their FakeLLM builder are gone; `python -m analog_explorer.app.demo` now rebuilds the file from the team's file and the reads as they were at `a3bbd90`.
- Find analogs has a line above the cards counting the label reads behind them ("N of 15 approved, M waiting, K not read. Only approved reads are scored.").
- In Demo data, Caplyta ranks 6th until its line of therapy is approved, then 4th: the top 5 differ from Team files until the demo reads are decided.
- The default data mode is unchanged (Team files with a key). The demo script is in `app.md`: forecaster in Team files, label reviewer in a second window in Demo data.
- **No reset needed after pulling:** the sandbox stamps the `demo_evidence.csv` it was copied from (`demo_evidence.sha256`); a sandbox from an older file, or with no stamp (every one made before this PR), is reset on the next page load, decisions and demo drugs included.

- Review page: an agent reader shows as its model name ("Read by gemini-4-hydrogen"; the file keeps `agent:gemini:gemini-4-hydrogen`, `ui.reader_name`). The forecast warning names the words that matched (`review.forecast_cues`, e.g. `("expects")`) instead of listing every cue, and the reader's `[excerpt, verify]` tag is no longer a forecast cue: it marks a partial quote, and the 4 tagged launch dates are still flagged by their words (`review.md`).

546 tests pass offline.
