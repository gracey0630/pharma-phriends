"""Analog Explorer app, the entry point. Run from the repo root:  streamlit run analog_explorer/app/Home.py

Sets up the page, the logo, the shared sidebar (drug, your name, data) and the navigation, then runs the page.
The app opens on Sign in (views/sign_in.py: your name and your view) unless ANALOG_EXPLORER_ROLE fixes the role; the
role (state.role) decides the pages, and "Switch role" in the sidebar signs out. Forecaster, in this order:
  Overview            where the forecast stands and what's waiting         views/overview.py  (no group, on top)
  Forecast:
    Drug profile      enter the drug or pick a saved one                   views/drug.py      (lands here)
    Find analogs      the similarity ranking: confirm or reject, cards     views/finder.py
    Uptake curve      the similarity-weighted curve, weights, Bass fits    views/curve.py
  Check the data:
    Review label reads  approve, edit or reject the agent's reads (12)    views/review.py
    Backtest          hide a past launch, compare the finder's curve       views/backtest.py
Label reviewer: Review label reads only, without the scenario's drug.

The page scripts live in views/, not pages/: Streamlit reads a pages/ folder as its older file-based navigation until
st.navigation runs, so a link straight to /finder after a restart showed "Page not found".

Spec and design system: analog_explorer/docs/components/app.md
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:  # streamlit puts only this folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_explorer.app import demo, state, ui  # noqa: E402

st.set_page_config(page_title="Analog Explorer", page_icon=str(HERE / "static" / "favicon.svg"), layout="wide",
                   initial_sidebar_state="expanded")
st.logo(str(HERE / "static" / "logo.svg"), icon_image=str(HERE / "static" / "mark.svg"), size="large")
ui.style()

role = state.role()
if role is None:  # not signed in: the sign-in screen only (decisions.md 2026-12-09)
    page = st.navigation([st.Page(HERE / "views" / "sign_in.py", title="Sign in", icon=":material/login:",
                                  default=True)], position="hidden")
elif role == "reviewer":  # a label reviewer sees the review queue only (state.role)
    page = st.navigation([st.Page(HERE / "views" / "review.py", title="Review label reads",
                                  icon=":material/fact_check:", url_path="review", default=True)],
                         position="hidden")
else:  # the forecaster lands on the drug, then the analogs, then the curve; label review checks the data behind it
    page = st.navigation({
        "": [st.Page(HERE / "views" / "overview.py", title="Overview", icon=":material/space_dashboard:",
                     url_path="overview")],  # no group: open it from anywhere (decisions.md 2026-12-09)
        "Forecast": [st.Page(HERE / "views" / "drug.py", title="Drug profile", icon=":material/medication:",
                             url_path="drug", default=True),
                     st.Page(HERE / "views" / "finder.py", title="Find analogs", icon=":material/compare_arrows:",
                             url_path="finder"),
                     st.Page(HERE / "views" / "curve.py", title="Uptake curve", icon=":material/show_chart:",
                             url_path="curve")],
        "Check the data": [st.Page(HERE / "views" / "review.py", title="Review label reads",
                                   icon=":material/fact_check:", url_path="review"),
                           st.Page(HERE / "views" / "backtest.py", title="Backtest", icon=":material/history:",
                                   url_path="backtest")],
    })

def switch_role():
    """Sign out: back to the sign-in screen, with the name kept for it (the sidebar's name field isn't drawn there,
    so Streamlit would drop its value)."""
    st.session_state["last_name"] = st.session_state.get("reviewer", "")
    st.session_state.pop("role", None)


def choose_drug():
    st.session_state["scenario_name"] = st.session_state["drug_box"]


def keep(key):
    st.session_state[f"kept_{key}"] = st.session_state[key]


if role is None:
    with st.sidebar:
        st.caption("Sign in to start.")
    page.run()
    st.stop()

# The sidebar's name and data mode are kept in plain keys too (kept_*): st.switch_page sends no widget states
# (Streamlit 1.67), so it drops every widget's value, and a page that switches (Find analogs for <drug>, Check this
# analog's label reads) would sign the name out and fall back to the default data mode. Each run puts the kept values
# back before the widgets are drawn; a change in a widget is copied to its kept key (keep).
st.session_state.setdefault("kept_data_mode", st.session_state.get("data_mode") or state.default_mode())
st.session_state.setdefault("kept_reviewer", st.session_state.get("reviewer", ""))
st.session_state["data_mode"] = st.session_state["kept_data_mode"]
st.session_state["reviewer"] = st.session_state["kept_reviewer"]
with st.sidebar:
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        who = ui.esc(state.reviewer() or "no name yet")
        st.html(f'<span class="af-muted" style="font-size:.85rem">Signed in as <b>{who}</b> · '
                f"{state.ROLES[role]}</span>")
        if state.fixed_role() is None:  # a fixed role (ANALOG_EXPLORER_ROLE) can't be switched
            st.button("Switch role", icon=":material/logout:", type="tertiary", key="switch-role",
                      on_click=switch_role)
    if role == "reviewer":
        st.caption("Label review: check each value against its quote and source.")
    else:  # the drug being forecast isn't shown to a label reviewer
        # The chosen drug lives in `scenario_name`, not in the box's own key: Streamlit drops a widget's value on a
        # page switch when code set it (a save, a pick on the Drug profile page), so the box mirrors it each run
        names = state.scenarios()
        st.session_state["scenario_name"] = state.scenario()  # e.g. a demo drug gone after a reset or a mode switch
        st.session_state["drug_box"] = st.session_state["scenario_name"]
        labels = {n: state.drug_label(n) for n in names}  # read now: the box formats its options later, too
        st.selectbox("Drug", names, key="drug_box", format_func=labels.get, on_change=choose_drug,
                     help="The drug being forecast: the saved drug profiles. Add or edit one on the Drug profile "
                          "page.")
    st.text_input("Your name", key="reviewer", placeholder="Saved with each decision", on_change=keep,
                  args=("reviewer",),
                  help="Recorded as approved_by on label reads and decided_by on analog decisions.")
    st.segmented_control("Data", list(state.MODES), format_func=state.MODES.get, key="data_mode", required=True,
                         on_change=keep, args=("data_mode",),
                         help="Demo data: a fixed set of real label reads, a few left to review, in a sandbox copy. "
                              "Team files: data/reference/ and data/scenarios/, as the command line uses them.")
    if state.mode() == "demo":
        st.caption("A demo review queue in a sandbox. Nothing you do here changes the team's files.")
        if st.button("Reset demo data", icon=":material/restart_alt:", type="tertiary"):
            demo.reset()
            for k in [k for k in st.session_state if str(k).startswith(("queue|", "overrides|"))]:
                del st.session_state[k]
            st.session_state.pop("card_cache", None)
            st.rerun()
    else:
        st.caption("Decisions are written to the team's files. Commit them when you're done.")

page.run()
