# 2026-11-19: PR #12 (step 10) reviewed and merged

Christina, `main`

"Done when" checks pass (Latuda's 4 fields; Torevia 1,017 reads for 258 analogs). Two gate fixes pushed to the branch before merging, each with tests (210): saved file names keep their unique key when the URL's name has a dot (`report.2016-q1.htm` and `report.2016-q2.htm` both saved as `report.html`, overwriting each other); URL paths with `.` or `..` segments (also percent-encoded) are refused, since `requests` resolves them and `/h--lundbeck-a-s/../h--other/` passed the company path rule (redirects were already checked where they land). Spec `sources_queue.md` updated. Merged on the reviewer's approval with the fixes explained on the PR; Gabrielle to look over the two commits (`63a020b`, `57c5240`). Follow-ups in "Pick up here" item 2.
