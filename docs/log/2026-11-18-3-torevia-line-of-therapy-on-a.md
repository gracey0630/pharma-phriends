# 2026-11-18: Torevia line of therapy on a label basis

Grace, `gy/step-08-09`, commit 1

a target's `line_of_therapy` is what its (draft) label says about prior therapy, the same basis as the analogs'; Torevia's is now `any` (was "after at least one generic antipsychotic", its practice line, which stays in `target_patient_definition`). The scorer knows only first / later, so `any` isn't scored until the category contract (open question in decisions.md, a PR before step 11). Side effect: the old `later` no longer counts against the seed analogs' `first`, so Otezla moves 7th → 6th (0.440), above Lybalvi (0.412); the committed demo outputs were regenerated rejecting Nuplazid and Otezla (indication), with the same 5 confirmed analogs, weights and curve. Docs: example_drug.md, data_model.md (`target_drug`), decisions.md.
