# 2026-12-02: CLAUDE.md slimmed; status and log moved to docs/

Gabrielle, `gp/claude-md-slim`

`CLAUDE.md` (38 KB → 6 KB) keeps the briefing: scope, conventions, how to run, workflow. Every PR edited its log and pick-up list, so open PRs kept conflicting there ("merge after #N, keep both sides"), and the whole file was loaded into every Claude Code session.
- **What exists, known issues, pick up here** → [docs/status.md](../status.md), unchanged.
- **Log** → one file per entry in `docs/log/` (27 entries, text unchanged; links fixed for the new folder). New handoff notes are new files, so two PRs never touch the same one ([README](README.md)).
- Open PRs that add a CLAUDE.md log line (#19, #20, #21): on rebase, put that line in a new `docs/log/` file instead.
- Proposed next: move "Pick up here" to GitHub issues with owners (team to agree on this PR first).
