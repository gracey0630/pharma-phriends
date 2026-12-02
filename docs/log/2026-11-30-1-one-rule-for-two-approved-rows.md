# 2026-11-30: one rule for two approved rows

Christina, on `gy/steps-12-13-followups`, PR #18 review

`pipeline.common.latest_approved` (latest `approved_at`, then file order) now decides for `analogs.csv`, `analog_features`, launch quarters and the finder; the first three used file order. Settles plumbing.md's open question. No output changes today. Tests in `test_approved.py`.
