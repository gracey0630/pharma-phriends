# llm_rank (the model's blind ranking)
Purpose: a second opinion on the candidates. The model ranks them from their drug information alone, without the scores, and its picks are shown next to the score's ranking, so the forecaster and the team can see where a reader of the labels and the similarity score agree and where they don't. It never changes what the forecaster decides on (D4, amended 2026-12-03).

Input: the `Target`, the candidate table (step 3), the score table (step 5, for the comparison only), approved evidence (only when `use_evidence` is on), the language model (`llm.get_llm()`), and `llm_rank` in `scoring.yaml` (`enabled`, `top_n`).

Output:
- `llm_rank.rank(target, cands, llm, top_n, evidence, use_evidence, cache_dir, scenario)` → `BlindRanking`: `picks` [{`analog_id`, `model_rank`, `reason`}] best first, `model`, `top_n`, `n_candidates`, `made_at`, `problems` (IDs dropped from the answer).
- `llm_rank.compare(scores, ranking, top_k)` → (table, summary). Table: one row per analog the model picked or the score put in its top n: `analog_id`, `score_rank`, `similarity`, `model_rank` (blank = not in the model's top n), `reason`, `where` (`both` / `model only` / `score only`). Summary: `overlap_top_k`, `overlap_top_n`, `spearman` (the model's picks, its rank vs the score's), `median_score_rank` of its picks.
- CLI: `python -m analog_finder.finder --scenario torevia --llm-rank` (or `--no-llm-rank`; default `llm_rank.enabled`) prints the model's picks with their score ranks after the score's top 10, then the agreement line. Works with `--until score`.
- App: a "Show the model's blind ranking" toggle on Find analogs. On, a panel shows the agreement (three numbers) and the side-by-side table, and each candidate card says "model #k" or "not in the model's top n".

Depends on: steps 3 and 5 (candidates, scores); `llm.py`; step 14 (the app page).

Decisions made:
- **Side by side only.** The confirm loop, the weights and the curve use the score's ranking; `rerank.py` stays a pass-through. The model's ranking is never saved to the scenario outputs.
- **Off by default, a switch per run.** `llm_rank.enabled: false` in `scoring.yaml` (a scenario may override it under `config:`); `--llm-rank` / the app toggle turn it on. It costs one model call per scored candidate set, and the toggle keeps that a choice.
- **No key, no ranking.** Without `GEMINI_API_KEY` the CLI stops with an error and the app's toggle is disabled with the reason: FakeLLM's skeleton answer would look like a real ranking.
- **What the model sees: the score's inputs, minus the scores.** The target and each candidate as plain text: name, ATC 4 class (code and name), route and form, the "indicated for" sentences of the indication at approval (`embed.indication_statement`). Line of therapy, dosing and # competitors only when `use_evidence` is on, for both sides, as for the score. No similarity, rank or per-feature score.
- **Order means nothing.** Candidates go in `analog_id` order (the candidate table's), not the score's, and the prompt says so.
- **Names are given.** The model is told to judge comparability from the information given, not from what it knows about how a launch went (sales, uptake). That's an instruction, not a guarantee: the model knows these drugs, so its ranking may carry outcome knowledge. Fine for a second opinion; it's why the model's ranking isn't scored in `evaluate.py` (open question).
- **Top n, not the whole list.** The model picks its best `top_n` (default 10) of all the candidates, each with a reason of at most 25 words. Ranking all 213 of Torevia's candidates in one answer would be long and unreliable at the bottom, where nothing is decided.
- **Answers are cleaned, not trusted.** An ID that isn't a candidate, or a repeat, is dropped and listed in `problems` (shown in the CLI and the app); the list is cut at `top_n`; an answer with no candidate is an error.
- **The comparison is code.** Overlap of the two top-k (k = `top_k`, 5) and top-n lists, Spearman correlation over the model's picks, and the median score rank of its picks. The model doesn't judge the comparison.
- **Reasons are shown as the model's, unchecked.** They're labelled "Model's reason"; the card fact check (`summarize.fact_check`) doesn't apply, since the model may cite information about either drug.
- **Cache:** `data/cache/llm_rank/<scenario>/<key>.json` (gitignored; FakeLLM answers are never cached, so tests can't leave one there); the key hashes the model, the schema and the full prompt (so a new candidate, approved value, `top_n` or prompt asks again). The app also keeps the answer for the session; turning the toggle off and on asks again (or reads the file cache).

Result (2026-12-03, live, `gemini-4-hydrogen`, one call, ~15 s): on Torevia (213 candidates, prompt ~22,000 tokens) the model's top 6 are the score's top 6, the 5 expected analogs and Nuplazid, but it moves Nuplazid from 3rd to 6th ("treats Parkinson's disease psychosis rather than schizophrenia", the reason the demo session rejects it) and Latuda from 5th to 2nd ("exact same schizophrenia-only indication"). Below that the two differ: the model picks psychiatric drugs (Brintellix and Viibryd for depression, Ingrezza for tardive dyskinesia, Dayvigo), the score neurology ones (Firdapse, Austedo, Wakix). Agreement: 4 of the top 5, 7 of the top 10, Spearman +0.83. Every ID was a real candidate; the ATC classes in its reasons match `analog_features`.

Open questions:
- **A model explanation of the disagreements** (planned next): code picks the biggest disagreements from `compare`; the model explains each from both sides' facts, fact-checked. Decides: team, in its own PR.
- **Evaluating the model's ranking** in `evaluate.py` (leave-one-out): it would cost one call per held-out analog (258) and the model's outcome knowledge would flatter it. Worth it with names hidden? Decides: team (step 15).
- **Model for this call:** `GEMINI_MODEL` today, as for the agent and the cards (#20 left the card model on hold). Decides: team.

Done when: `--llm-rank` prints the model's picks next to the score's with the agreement line, and the score's ranking and outputs are unchanged ✅ (`tests/test_cli.py`); without a key it's a clear error and the app toggle is disabled ✅; the app shows the panel and the card badges with the toggle on ✅ (`tests/test_app.py`); prompt, cleaning, cache and comparison tested on FakeLLM ✅ (`tests/test_llm_rank.py`). A live run on Torevia waits for a key.
