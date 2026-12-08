# 2026-11-20: Analog Finder step 13, summary cards

Gabrielle, `gp/step-13-summaries`

`finder/summarize.py`: a card per candidate (headline, similarities, differences, scored features with weights, flags, approved quotes), built from the facts only; the CLI shows one for each candidate it asks about and, with `--auto-confirm`, for each confirmed analog. `summaries: template` in `scoring.yaml`; `--summaries auto|gemini` uses Gemini with a key (facts as JSON, text fact-checked, template on any failure, cached in `data/cache/cards/`), not run live yet. Spec `summarize.md`; 13 new tests (268). Torevia: Nuplazid's card shows same ATC 4 class but "hallucinations, delusions, parkinson, psychosis".
