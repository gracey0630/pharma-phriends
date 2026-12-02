# Handoff log

One file per handoff note, named `<YYYY-MM-DD>-<n>-<topic>.md` (`<n>` = 1, 2, … in order within the day), so `ls docs/log` lists them oldest first and two PRs never edit the same file.

Write one for anything a teammate should know about: what changed, on which branch or PR, what it means for the data or the pick-up list, and what's not done. Template:

```markdown
# 2026-12-02: <what happened>

<who>, `<branch>` (PR #N)

<what changed and why; what's left>
```

Before 2026-12-02 these notes were the "Log" section of `CLAUDE.md` (moved here unchanged, one file per entry).
