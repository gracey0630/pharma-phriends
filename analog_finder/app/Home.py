"""Analog Finder app, the entry point. Run from the repo root:  streamlit run analog_finder/app/Home.py

Sets up the page, the logo, the shared sidebar (scenario, your name, data) and the navigation, then runs the page.
The role (state.role, set at launch with ANALOG_FINDER_ROLE) decides the pages. Forecaster, in this order:
  Find analogs        the similarity ranking: confirm or reject, cards     views/finder.py   (lands here)
  Uptake curve        the similarity-weighted curve, weights, Bass fits    views/curve.py
  Overview            where the forecast stands and what's waiting         views/overview.py
  Review label reads  approve, edit or reject the agent's reads (12)      views/review.py
  Backtest            hide a past launch, compare the finder's curve       views/backtest.py
Label reviewer: Review label reads only, without the scenario's drug.

The page scripts live in views/, not pages/: Streamlit reads a pages/ folder as its older file-based navigation until
st.navigation runs, so a link straight to /finder after a restart showed "Page not found".

Spec and design system: analog_finder/docs/components/app.md
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:  # streamlit puts only this folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_finder import io  # noqa: E402
from analog_finder.app import demo, state, ui  # noqa: E402

st.set_page_config(page_title="Analog Finder", page_icon=str(HERE / "static" / "favicon.svg"), layout="wide",
                   initial_sidebar_state="expanded")
st.logo(str(HERE / "static" / "logo.svg"), icon_image=str(HERE / "static" / "mark.svg"), size="large")
ui.style()

role = state.role()
if role == "reviewer":  # a label reviewer sees the review queue only (state.role)
    page = st.navigation([st.Page(HERE / "views" / "review.py", title="Review label reads",
                                  icon=":material/fact_check:", url_path="review", default=True)],
                         position="hidden")
else:  # the forecaster lands on the similarity ranking; label review is there to check the data behind it
    page = st.navigation({
        "Forecast": [st.Page(HERE / "views" / "finder.py", title="Find analogs", icon=":material/compare_arrows:",
                             url_path="finder", default=True),
                     st.Page(HERE / "views" / "curve.py", title="Uptake curve", icon=":material/show_chart:",
                             url_path="curve"),
                     st.Page(HERE / "views" / "overview.py", title="Overview", icon=":material/space_dashboard:",
                             url_path="overview")],
        "Check the data": [st.Page(HERE / "views" / "review.py", title="Review label reads",
                                   icon=":material/fact_check:", url_path="review"),
                           st.Page(HERE / "views" / "backtest.py", title="Backtest", icon=":material/history:",
                                   url_path="backtest")],
    })

st.session_state.setdefault("data_mode", state.default_mode())
with st.sidebar:
    if role == "reviewer":
        st.caption("Label review: check each value against its quote and source.")
    else:  # the drug being forecast isn't shown to a label reviewer
        st.selectbox("Scenario", state.scenarios(), key="scenario_name",
                     format_func=lambda s: io.load_scenario(s).get("name", s.title()),
                     help="A scenario file in analog_finder/scenarios/: the drug being forecast and its preferences.")
    st.text_input("Your name", key="reviewer", placeholder="Saved with each decision",
                  help="Recorded as approved_by on label reads and decided_by on analog decisions.")
    st.segmented_control("Data", list(state.MODES), format_func=state.MODES.get, key="data_mode", required=True,
                         help="Demo data: the team's evidence plus sample agent reads, in a sandbox copy. "
                              "Team files: data/reference/ and data/scenarios/, as the command line uses them.")
    if state.mode() == "demo":
        st.caption("Sample reads in a sandbox. Nothing you do here changes the team's files.")
        if st.button("Reset demo data", icon=":material/restart_alt:", type="tertiary"):
            demo.reset()
            for k in [k for k in st.session_state if str(k).startswith(("queue|", "overrides|"))]:
                del st.session_state[k]
            st.session_state.pop("card_cache", None)
            st.rerun()
    else:
        st.caption("Decisions are written to the team's files. Commit them when you're done.")

page.run()
