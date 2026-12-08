# 2026-12-02: entry order checked in code

Christina, `ch/entry-order-derived`; PR #19 follow-up

`target.py` fills in `entry_order` = 1 + `n_competitors_at_launch` when it's left out and refuses a scenario where the two disagree (decisions.md 2026-12-02; `target.md`). Torevia unchanged. 7 new tests (409). PR #25 review (Grace): `entry_order` must be a whole number ≥ 1 (8.7 was truncated to 8, 0 accepted); 411 tests.
