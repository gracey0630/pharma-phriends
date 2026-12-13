# 2026-12-11: Demo data never saves over a Team-files drug; #33 and #34 merged

Gabrielle (with Claude Code), `jm/app-team-feedback` (PR #34, after review)

PR #34's review found that in Demo data, "Save changes" on a drug the app had saved with Team files (in `analog_explorer/scenarios/`, with `saved_in_app`) wrote the team's file instead of the sandbox. Delete already checked the folder; saving didn't. Now both use `state.editable`: a drug can be saved over or deleted only from this data mode's folder. In Demo data a Team-files drug shows "Save as a new drug" only, with a caption saying to switch to Team files to change or delete it, and "Save changes" writes to `state.drugs_dir()`. New test `test_demo_data_never_saves_over_a_team_files_drug` (fails on the old code). Spec: `app.md`.

Review nits left open, for Joshua: typing a class code and pressing Enter in Class (ATC 4) saves the bare code ("N05AX") as a new option instead of picking the listed class; and with a Gemini key the app starts in Team files, so a first drug saved in a demo goes straight into `analog_explorer/scenarios/` unless Demo data is picked first.

PR #33 (sign-in screen) and #34 were merged into `main` in that order.
