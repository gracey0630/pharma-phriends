# 2026-12-08: App: forecaster first, a label reviewer's view, the data beside the similarity

Gabrielle, `gp/app-roles-forecaster-first`

From the team's UI feedback (decisions.md 2026-12-08, spec `app.md`):
- **Two views, set at launch:** `ANALOG_FINDER_ROLE=reviewer` (in `.env` or the environment) gives Review label reads only, with no other pages, no scenario box and no mention of the drug being forecast; the forecaster (default) gets every page. Not access control until there's a login.
- **The forecaster lands on Find analogs**; navigation is Forecast (Find analogs, Uptake curve, Overview), then Check the data (Review label reads, Backtest). Overview lists the analog set first and the label evidence last.
- **Characteristics and their data** on each card (replaces "Score breakdown"): each weighted characteristic with Torevia's value, the analog's, score × weight and its data source (FDA novel approvals list, NLM RxClass, or the label read: approved by whom, or waiting, with the quote), and a button that opens the review page on that analog.
- **Second opinion wording:** "AI" for the model, "recommender" for the score, on screen only.

6 new tests (491). Checked in the browser with both views running (forecaster on 8501, `ANALOG_FINDER_ROLE=reviewer` on 8503). Includes PR #28 (Josh's UI follow-ups, merged into this branch): merging this PR lands both.
