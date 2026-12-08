# 2026-11-17: implementation plan

Christina, `main`, PR #7

added [implementation_plan.md](../implementation_plan.md) for the Analog Finder and wrote its agreed decisions D1–D8 and the evaluation method into the docs (plan step 0): decisions.md, user_journey.md (v2), data_model.md (`target_drug`, `analog_recommendations`, `analog_weights`, new `uptake_curve`, `data/scenarios/`, `data/cache/`), data_sources.md (approved-source list), example_drug.md. Old versions are in `docs/archive/`. Main changes from the v1 journey: no agent re-rank; top 5 confirmed one at a time; curve weights = normalized similarity; label expansion and multi-route are warnings, not exclusions. `.gitignore` (`data/cache/`), `.env.example` (`GEMINI_MODEL`, `SEC_USER_AGENT`) and README updated for the finder. No code or data changed. Merged without a PR review: the team agreed the plan together in person.
