# score (step 5)
Purpose: rank candidates by the weighted average of per-feature similarities (D6, D7).

Input: candidate table (step 3), embeddings (step 4), approved evidence, `Target`, `config["weights"]` (scoring.yaml merged with the scenario's `preferences`).

Output: `score.score(...)` → score table ([Shared contracts](../../../docs/implementation_plan.md#shared-contracts)): `analog_id`, `rank`, `similarity`, `s_<feature>` for each of `text`, `atc4`, `atc3`, `area`, `line_of_therapy`, `dosing_frequency`, `n_competitors`, `order_of_entry` (NaN = not used), `n_features_used`; sorted by similarity, then `analog_id`. `rerank.rerank(scores)` is a pass-through (D4). CLI: `--until score` prints the top 10 with the breakdown.

similarity = Σ wᵢ sᵢ / Σ wᵢ, over the features both the target and the analog have (and whose weight is > 0).

Depends on: steps 1–4.

Decisions made (how each feature becomes a 0–1 score):
- **text:** cosine of the profile-text vectors, clipped to [0, 1].
- **atc4, atc3, area:** 1 if the target's code is one of the analog's codes (multi-class analogs have several), else 0; not used when the analog has no class (26 analogs).
- **line_of_therapy (categories, decisions.md 2026-11-19):** both sides are a category, *first* (the label limits it to untreated patients), *later* (the label requires prior therapy) or *any* (no prior-therapy requirement); 1 if the same, else 0, with no partial credit (e.g. *any* vs *first*; step 15 can revisit). *not stated* and blank are left out. A value approved before the categories (free text) is read by keywords (`line_keywords`): "no prior therapy required", "regardless of prior" → any; "untreated", "treatment-naive", "first", "1L", "initial" → first; "after", "failed", "inadequate response", "prior", "second", "2L", "treatment-resistant"… → later; "adjunct" and "candidates for systemic therapy" don't say, so they're left out. `line_cross_check(category, quote)` returns the keyword reading of a label quote when it disagrees with the category, for step 11's checks; the 8 seed category rows agree with their quotes (tests).
- **dosing_frequency:** both sides converted to maintenance doses per week ("once daily" 7, "every 4 weeks" 0.25; parenthetical loading or titration notes ignored; the first frequency stated wins), then 1 / (1 + |log₂ ratio|): same frequency 1, twice as often 0.5, 4× 0.33. Unparseable text ("as needed") is not used.
- **n_competitors:** 1 / (1 + |difference| / 2): 2 apart 0.5, 6 apart 0.25.
- **order_of_entry: not scored for analogs in v1.** The pool starts in 2010, so an order computed within it is wrong (Latuda would be the 1st antipsychotic, not ~9th). Its weight in scoring.yaml is 0 (decisions.md 2026-11-18); set it when label reads supply an analog value. # competitors at launch carries most of the same signal.
- **No shrinkage for few features:** an analog scored on text + class can outrank one scored on 7 features. `n_features_used` is in the table so the summary card (step 13) and the reviewer can see it. Revisit with the evaluation (step 8).
- **Ties go to `analog_id`**, so runs are reproducible. A weight of 0 means the feature isn't used (not counted in `n_features_used`). A weight for an unknown feature, or all weights 0, is an error.
- **Weights:** step 1's provisional defaults (text 1, ATC 4 0.25, ATC 3 0.25, area 0.1, line of therapy, dosing and # competitors 1), except order of entry 0 (not scored; decisions.md 2026-11-18). They change only through an evaluation result (steps 8, 9, 15).

- **Evidence features on since 2026-12-11** (`use_evidence: true`, decisions.md; off from 2026-11-18): line of therapy, dosing and # competitors are scored from approved reads. Off, they're NaN in the score table whatever their weights. Step 15's evaluation compares on and off.
- **Dosing as doses per week** (`doses_per_week`): words ("three times daily"), digits ("3 times daily", fixed 2026-12-11: the bare "daily" read it as once daily), "every N weeks"; the first frequency stated wins and parentheses are ignored. "As needed" gives no number, so dosing isn't scored for it.

Result on Torevia (TF-IDF, 2026-11-18, `use_evidence` off): 1 Rexulti 0.699, 2 Vraylar 0.652, 3 Nuplazid 0.614, 4 Caplyta 0.607, 5 Latuda 0.480, 6 Lybalvi 0.423, then Ingrezza 0.140. All 5 expected analogs are in the top 6. With evidence on and every tier 1–2 read decided (2026-12-11): the same top 6 in the same order (Rexulti 0.877, Vraylar 0.839, Nuplazid 0.825, Caplyta 0.812, Latuda 0.764, Lybalvi 0.688), then analogs with matching approved reads (Viibryd 0.637, Qulipta 0.627, Brintellix 0.614, Xcopri 0.613), which scored about 0.12 without evidence: only 40 of the 213 candidates have an approved read, and Torevia's "any" and "once daily" match most reads, so below the top 6 the order is mostly "has reads" rather than "alike". Earlier, with only the seed 8 approved and evidence on, Otezla, Sotyktu and Ibrance (seed evidence, text similarity ≤ 0.08) ranked 6, 8 and 9. Nuplazid (N05AX, but Parkinson's-disease psychosis) is the kind of candidate the confirm loop's rejection is for. Otezla, Sotyktu and Ibrance score above unrelated drugs only because they have approved evidence that partly matches Torevia's profile (e.g. Otezla's 6 competitors).

Open questions:
- Should an analog with approved evidence that mismatches rank below one with no evidence at all? Missing = left out, so evidence can only help when it matches. Live since evidence is on (2026-12-11). Step 15 (2026-12-13, evaluate.md) didn't settle it: no measurable change on average, but six nervous-system drugs (sleep, Parkinson's, epilepsy) got much worse with reads on. Decides: team, when reads cover more of the pool.

Done when: tests cover the formula, missing features and weight overrides; Torevia's 5 known analogs rank near the top with TF-IDF. ✅ (`tests/test_score.py`; ranks 1, 2, 4, 5, 6)
