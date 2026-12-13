# 2026-12-13: Executive memo matches the current app and code

Christina (with Claude Code), `jm/final-deliverables` (PR #37 review)

- **Second opinion, rerun live on today's code** (`gemini-4-hydrogen`, one call; label reads on since 2026-12-11): the same top 6 as the score, 4 of the top 5 and 8 of the top 10 agree (was 7), Spearman +0.90 (was +0.83); Nuplazid 3rd → 6th again, Latuda 5th → 3rd. Recorded in `llm_rank.md`; the memo's section 3 and the README's results table now give these numbers.
- **Figure 1** (`notebooks/memo_figures.py`, also `docs/analog_finder_architecture.png`): "AI writes the candidate cards" was wrong (cards are templates, `summaries: template`); the note now says the optional AI second opinion ranks blind and its picks can be added to decide on (PR #35), but it never changes the ranking.
- **Bottom line:** "In schizophrenia it leans the right way" → "In the nervous system", the group the evidence is for (41 launches; section 3 already said so).
- **README:** the second opinion sits above the cards (since 2026-12-11), not beside them.
- The PDF is now Word's own export of the `.docx` (2 pages, Word's count), not the Chrome-printed copy. Notebook rerun in place for the new figure: 40 of 40 checks match.
