"""Sign in (decisions.md 2026-12-09): your name and your view, forecaster or label reviewer.

Shown by Home.py until a role is chosen, unless ANALOG_EXPLORER_ROLE fixes one. The demo asks no password; in use, a
login decides the view. The page never names the drug being forecast, since a label reviewer signs in here too.
Spec: analog_explorer/docs/components/app.md (Roles)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_explorer.app import state, ui  # noqa: E402

VIEWS = {"forecaster": ("Enter your drug, find the past launches most like it and build its uptake curve.",
                        ":material/show_chart:"),
         "reviewer": ("Check the AI's label reads against their quotes and sources.", ":material/fact_check:")}

_, mid, _ = st.columns([1, 2.2, 1])
with mid:
    ui.header("Analog Explorer", "Choose your view to start.")
    with st.form("sign-in", border=False):
        name = st.text_input("Your name", value=st.session_state.get("last_name", ""), key="sign_in_name",
                             placeholder="Saved with each decision")
        chosen = None
        for col, (r, (blurb, icon)) in zip(st.columns(2), VIEWS.items()):
            with col, st.container(border=True):
                st.subheader(state.ROLES[r], anchor=False)
                st.caption(blurb)
                if st.form_submit_button(f"Continue as {state.ROLES[r].lower()}", icon=icon, key=f"sign-in-{r}",
                                         type="primary" if r == "forecaster" else "secondary",
                                         width="stretch"):
                    chosen = r
    st.caption("Demo: no password. In use, signing in decides your view.")

if chosen:
    if not name.strip():
        with mid:
            st.error("Enter your name to continue.")
    else:
        st.session_state["role"] = chosen
        st.session_state["reviewer"] = st.session_state["last_name"] = name.strip()
        st.session_state["kept_reviewer"] = name.strip()  # the sidebar's name survives page switches (Home.py)
        st.rerun()
