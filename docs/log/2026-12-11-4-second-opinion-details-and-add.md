# 2026-12-11: AI second opinion: Details disclosure, badges, "Add to To decide"

Gabrielle (with Claude Code), `gp/second-opinion-details`

Three changes to the second-opinion panel on Find analogs (decisions.md 2026-12-11, amends D4):

1. **Details disclosure:** the panel shows the three figures and the slope chart; the difference cards, the "Not in the AI's top n" and "Both rank alike" lines and the full table sit behind one closed "Details: …" expander whose label counts what's inside. Since the panel went full width this morning it was ~1,100 px tall and pushed To decide off the screen.
2. **Badges, not symbols, on the cards:** + / ▲ / ▼ beside a tinted box read as expand / collapse. The cards now say how the rankings differ as a coloured badge in words ("AI's pick only", "AI ranks it lower"). The side-by-side table and the "Not in the AI's top n" line lost theirs too (the table's first column, How, says it in words), and recommender's pick only is burgundy `#8E1B3F` instead of teal, which was too close to the AI's blue in the chart.
3. **Add to To decide:** each AI pick the recommender hasn't shown yet has a button (needs your name). `loop.CandidateQueue.add` shows it with the candidates, logged as `shown` with the reason `added from the AI second opinion`; confirm or reject it like the others. The recommender's ranking and its next-ranked replacements don't change, and a resumed session replays the addition.

Code: `finder/loop.py` (`add`, `ADDED`), `app/ui.py` (`so_card`, `so_details_label`, `second_opinion(add_cards=)`), `app/views/finder.py` (`blind_panel`, `add_button`). Specs: `loop.md`, `llm_rank.md`, `app.md`; D4 in implementation_plan.md. Tests: `test_add_shows_a_later_candidate_and_keeps_the_ranking` (+2 invalid actions) in `test_loop.py`, `test_second_opinion_details_and_adding_an_ai_pick` in `test_app.py`. Checked in the browser with a made-up AI ranking (FakeLLM fixture, no Gemini call).

Open: an added analog is weighted by its similarity like any other, so it usually weighs little in the curve; whether AI picks should count differently is for the team.
