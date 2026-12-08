# 2026-11-20: PRs #13 and #14 reviewed and merged; step 11 landed; seed categories approved

Joshua, `main`

both PRs' review checks pass (225 and 255 tests; the 8 new rows verbatim; Torevia's top 10 unchanged; Latuda dry run writes nothing; tier 2 is 32). #14 was merged into its stacked base `ch/lot-categories` after #13 had merged, so PR #15 carried it to `main` (no new code). Approved the 8 seed line-of-therapy categories (6 `any`, Siliq `later`, Ibrance `first`), each checked against its quote; `analog_features` picks them up at the next `pipeline.build`. Review notes for later (not blocking): Torevia's competitor count may be 6, not 5: Fanapt (iloperidone, 2009) has 3 approved ANDAs, all discontinued in Drugs@FDA, so `first_anda` may count a generic that was never sold; `check_competitors` doesn't check that a competitor's ORIG was an NME (submission class); launch dates aren't checked against the approval date or the quote.
