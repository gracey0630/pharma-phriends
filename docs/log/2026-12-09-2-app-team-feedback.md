# 2026-12-09: App: the team's feedback (drug profile page, review list, curve legend, caveats, second opinion)

Joshua (with Claude Code), `jm/app-team-feedback`, stacked on `jm/app-role-sign-in` (PR #33): retarget to `main` once #33 merges.

The eight items from the team's look at the app (decisions.md 2026-12-09, the team's feedback):

1. **Drug profile page** (`views/drug.py`, the forecaster's landing page): pick a saved drug or click "New drug", fill in the form, save, then "Find analogs for <drug>". The sidebar's "Scenario" box is now **Drug** and lists every saved drug. Saved drugs follow the data mode: Demo data saves them in `data/cache/app_demo/drugs/` ("Reset demo data" deletes them); Team files saves `analog_explorer/scenarios/<slug>.yaml`, which the CLI runs (`--scenario <slug>`) and which you commit. Torevia (written by hand) can only be saved as a new drug. A drug made in the app has **Delete this drug** (a dialog lists the profile and its decision log, weights and curve first); in Team files that deletes them from your computer, so commit the deletion if the team already had them. Code: `app/drugs.py` (form → scenario dict, checked by `target.from_dict`; save), `state.scenarios()` / `scenario_dir()` / `scenario_spec()`, `queue.for_scenario(scenarios_dir=...)`.
2. **Review tags:** `[derived, verify each date]` is gone from the quote; the tags are badges, and "Verify each date" is teal (something to do). `review.split_tags`.
3. **Review list:** click anywhere on a read (no checkbox); ↑ ↓ move between reads. The same pick list is used for "Your drugs".
4. **Competitor notes** leave out "N paid label checks" (`review.reviewer_notes`; the file is unchanged).
5. **Uptake curve:** "Weighted average" and "Typical drug" have their own legend inside the plot; the text under the chart is a short "How to read it" key. Clicking an analog in the legend still picks it out (checked in the browser).
6. **Caveats:** a dialog the first time the curve shows in a session, closed only with "I understand"; then a "Caveats · 5" popover.
7. **Overview** is at the top of the navigation, in no group.
8. **AI second opinion:** an open panel with three agreement figures, a rank chart (hover a line for the AI's reason) and the differences as cards.

**Bug fixed on the way:** in Streamlit 1.67, `st.switch_page` drops every widget's value. Any button that opened another page used to clear the drug, your name and the data mode (back to Team files with a key), including the existing "Check this analog's label reads". The sidebar now keeps its values in plain session keys (`scenario_name`, `kept_reviewer`, `kept_data_mode`) and refills the widgets each run.

Checked: 530 offline tests (`test_drugs.py` is new). In the browser (Demo data, live Gemini): a mock migraine drug saved, scored and given a second opinion (one call); Torevia's from the cache; the review clicks, the dialog and the legend. No team file changed.

Not done: no "reset Team files" on purpose (it would wipe the team's work; delete one drug or restore from git). "Save changes" on a drug made in the app keeps no history (the file is rewritten; Team files has git). Two people saving the same drug at once isn't handled.
