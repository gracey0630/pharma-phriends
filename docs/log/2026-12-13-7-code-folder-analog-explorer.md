# 2026-12-13: The code folder is `analog_explorer/`

Christina (with Claude Code), `ch/rename-analog-explorer`

- **`analog_finder/` → `analog_explorer/`** (`git mv`, history kept), and every reference: imports, tests, the CI workflow, `.env.example`, the notebook, README, CLAUDE.md, docs and specs (decisions.md 2026-12-13).
- **New commands:** `python -m analog_explorer.finder --scenario torevia`, `streamlit run analog_explorer/app/Home.py`, `pytest analog_explorer/tests`, `pip install -r analog_explorer/requirements.txt`. Same for `io`, `evaluate`, `backtest`, `research`, `app.demo`.
- **After you pull:** delete any leftover `analog_finder/` folder (only `__pycache__` can be left in it); rename `ANALOG_FINDER_ROLE` to `ANALOG_EXPLORER_ROLE` in your `.env` if you set it (the old name still works).
- **Open branches:** rebase or merge `main` first; git follows the renamed files, but a new file under `analog_finder/` lands in the old folder, so move it. `gy/evidence-review` holds only work that's already on `main`.
- Unchanged: `data/` (no file names the package), the caches in `data/cache/`, and the "Analog Finder" wording in decisions.md and old notes.

555 tests pass offline (1 new: the old role setting); the notebook matches 47 of 47 checks; the CLI, `io` and the Caplyta backtest give the same numbers; the app launches.
