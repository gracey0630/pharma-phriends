"""Backtest: hide a past launch, let the finder pick its analogs as if it were new, and compare the predicted curve
with what happened and with the typical drug. One row of the leave-one-out evaluation, shown in full (backtest.py).

Spec: analog_explorer/docs/components/backtest.md
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import altair as alt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from analog_explorer import backtest, evaluate  # noqa: E402
from analog_explorer.app import state, ui  # noqa: E402
from analog_explorer.finder import embed  # noqa: E402

YEARS = {4: "Year 1", 8: "Year 2", 12: "Year 3", 20: "Year 5"}
DEFAULT = "caplyta_oral"
# Step 15 (decisions.md 2026-12-13), from `python -m analog_explorer.evaluate --evidence`; rerun it and update this
# as more label reads are approved.
EVIDENCE_NOTE = ("Label reads were tested separately, on the 44 past launches that have them: they made no "
                 "measurable difference (mean gap 0.154 without, 0.158 with).")

name = state.scenario()
fd = state.finder(name)
cfg, tables = fd.config, fd.tables


@st.cache_resource(show_spinner="Running the recommender with this launch held out...", max_entries=32)
def _run(analog_id, scenario, stamp):
    return backtest.run(analog_id, tables, cfg, cache=embed.EmbeddingCache(cfg["paths"]["cache"]))


@st.cache_data(show_spinner="Testing every past launch (about 20 seconds)...", max_entries=4)
def _evaluate(scenario, stamp):
    return evaluate.run(tables, cfg, cache=embed.EmbeddingCache(cfg["paths"]["cache"]))


ui.header("Backtest",
          "Pick a past launch and hide it. The recommender chooses its analogs from the rest of the pool as if it were "
          "new, and the page compares the predicted curve with what actually happened and with the typical drug. "
          "It's how much to trust the curve for a new drug.")

options = backtest.choices(tables)
names = tables["candidate_pool"].set_index("analog_id").brand_name
pick = st.selectbox("Past launch", options, index=options.index(DEFAULT) if DEFAULT in options else 0,
                    format_func=lambda a: f"{names.get(a, a)} ({a.rsplit('_', 1)[-1]})", key="backtest_analog",
                    help="Past launches with data for each of their first 12 quarters (Q0–Q12).")
stamp = Path(cfg["paths"]["processed"], "launch_curves.csv").stat().st_mtime_ns
b = _run(pick, name, stamp)
drug = b.candidates.set_index("analog_id").drug_name.to_dict()

with st.container(horizontal=True, gap="small"):
    st.badge(f"Held out: {b.name}", icon=":material/visibility_off:", color="gray")
    st.badge(f"{state.drug_label(name)}'s matching settings", icon=":material/tune:", color="gray",
             help="Same filters, text matching and weights as Find analogs, but without label reads. The evaluation "
                  "found no measurable difference between the two.")
    if not b.peak_confirmed:
        st.badge("Its peak isn't confirmed", icon=":material/vertical_align_top:", color="orange",
                 help="Under the full Q0–Q28 window, so its actual share of peak is an upper bound.")

closer = b.error_finder < b.error_typical
m1, m2, m3 = st.columns(3)
m1.metric("Recommender's gap, Q0–Q12", f"{b.error_finder:.3f}",
          help="Mean absolute gap between the predicted and the actual share of peak over the first 3 years.")
m2.metric("Typical drug's gap", f"{b.error_typical:.3f}",
          help="The same gap for the typical-drug curve (median of the other usable analogs in the route group).")
m3.metric("Closer", "Recommender" if closer else "Typical drug",
          f"{abs(b.error_typical - b.error_finder):.3f} smaller gap", delta_color="normal" if closer else "inverse")

# --- chart ------------------------------------------------------------------------------------------------------
pred = b.predicted.dropna(subset=["weighted_share_of_peak"])
series = pd.concat([
    pd.DataFrame({"q": b.actual.index, "v": b.actual.values, "series": f"{b.name}, actual"}),
    pd.DataFrame({"q": pred.quarter, "v": pred.weighted_share_of_peak, "series": "Recommender's prediction"}),
    pd.DataFrame({"q": b.typical.quarter, "v": b.typical.typical_share_of_peak, "series": "Typical drug"}),
]).dropna()
colors = alt.Scale(domain=[f"{b.name}, actual", "Recommender's prediction", "Typical drug"],
                   range=["#1C2B2F", ui.ACCENT, "#93A6AC"])
x = alt.X("q:Q", title="Quarters since launch", scale=alt.Scale(domain=[0, 20], nice=False),
          axis=alt.Axis(values=list(range(0, 21, 2)), labelExpr="'Q' + datum.value", grid=False))
y = alt.Y("v:Q", title="Share of peak", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format=".1f", tickCount=5))
band = alt.Chart(pred).mark_area(color=ui.ACCENT, opacity=0.10).encode(
    x=alt.X("quarter:Q", scale=alt.Scale(domain=[0, 20], nice=False), title=None),
    y=alt.Y("band_min:Q", scale=alt.Scale(domain=[0, 1]), title=None), y2="band_max:Q")
lines = alt.Chart(series).mark_line().encode(
    x=x, y=y, color=alt.Color("series:N", scale=colors, legend=alt.Legend(title=None, orient="bottom")),
    strokeWidth=alt.condition(alt.datum.series == "Typical drug", alt.value(1.75), alt.value(2.75)),
    strokeDash=alt.condition(alt.datum.series == "Typical drug", alt.value([6, 4]), alt.value([1, 0])),
    tooltip=[alt.Tooltip("series:N", title="Curve"), alt.Tooltip("q:Q", title="Quarter"),
             alt.Tooltip("v:Q", title="Share of peak", format=".2f")])
window = alt.Chart(pd.DataFrame({"q0": [0], "q1": [12]})).mark_rect(color="#E6ECEE", opacity=0.45).encode(
    x="q0:Q", x2="q1:Q")
marks = pd.DataFrame({"q": list(YEARS), "label": list(YEARS.values())})
rules = alt.Chart(marks).mark_rule(color="#C3CED2", strokeDash=[3, 3]).encode(x="q:Q")
rule_labels = alt.Chart(marks).mark_text(align="left", dx=4, y=8, fontSize=11, color="#5B6B70").encode(
    x="q:Q", text="label:N")
chart = (window + band + rules + rule_labels + lines).properties(height=400).configure_view(strokeWidth=0)

left, right = st.columns([2.1, 1], gap="large")
with left:
    st.altair_chart(chart, width="stretch")
    st.caption("Shaded grey: Q0–Q12, where the gaps are measured. Teal band: range of the recommender's 5 analogs.")
with right:
    st.subheader("The recommender picked", anchor=False)
    sim = b.scores.set_index("analog_id").similarity
    wt = b.weights.set_index("analog_id").weight
    rows = "".join(f"<tr><td>{ui.esc(drug[a])}</td><td class='af-num'>{sim[a]:.2f}</td>"
                   f"<td class='af-num af-muted'>{wt[a]:.2f}</td></tr>" for a in b.confirmed)
    st.html("<table class='af-table'><thead><tr><th>Analog</th><th class='af-num'>Similarity</th>"
            f"<th class='af-num'>Weight</th></tr></thead><tbody>{rows}</tbody></table>")
    st.caption("The top 5, confirmed without review (the evaluation's rule). In the app a forecaster would reject "
               "poor matches first, so this is a floor on how the recommender does.")

st.space("small")
with st.expander("Across all past launches", icon=":material/insights:"):
    st.caption("The same test for every past launch with data for its full first 3 years, matched on text and drug "
               "class only, without label reads.")
    if st.button("Run the full backtest", icon=":material/play_arrow:", key="run-evaluation") or \
            st.session_state.get("evaluation_ran"):
        st.session_state["evaluation_ran"] = True
        errs = _evaluate(name, stamp)
        col = f"error_{cfg['embedder']}_hybrid"
        d = errs.dropna(subset=[col, "error_all_analog_median"])
        wins = float(np.mean(d[col] < d.error_all_analog_median))
        a1, a2, a3 = st.columns(3)
        a1.metric("Median gap, recommender", f"{d[col].median():.3f}")
        a2.metric("Median gap, typical drug", f"{d.error_all_analog_median.median():.3f}")
        a3.metric("Recommender closer on", f"{wins:.0%}", help=f"of {len(d)} past launches")
        here = d[d.analog_id == pick]
        if len(here):
            st.caption(f"{b.name}: {here[col].iloc[0]:.3f} vs {here.error_all_analog_median.iloc[0]:.3f}, the same "
                       "as above.")
        st.caption(EVIDENCE_NOTE)
