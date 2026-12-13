# 2026-12-09: App opens on a sign-in screen; forecaster or label reviewer

Joshua, `jm/app-role-sign-in`

The app now opens on **Sign in**: type your name, then "Continue as forecaster" or "Continue as label reviewer" (decisions.md 2026-12-09, amends 2026-12-08). The name fills the sidebar's "Your name". "Switch role" in the sidebar goes back to sign in. No password in the demo; a real login is the later version. `ANALOG_FINDER_ROLE` in `.env` still fixes a view (no sign-in, no switching); leave it blank to sign in.

**Side-by-side demo:** `streamlit run analog_explorer/app/Home.py`, then open http://localhost:8501 in two browser windows. Each window is its own session: sign in as forecaster in one and label reviewer in the other. Both work on the same data (pick Demo data in both so nothing touches the team's files), so a read the reviewer approves shows in the forecaster's window on its next rerun.

Code: `views/sign_in.py` (new), `Home.py` (sign-in navigation, signed-in line and "Switch role"), `state.py` (`fixed_role`, `role`). Tests: 6 new in `test_app.py` (503 offline); `run_app` signs in as forecaster by default.
