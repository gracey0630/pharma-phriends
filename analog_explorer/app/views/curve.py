"""Uptake curve (journey steps 4-5): the confirmed analogs' share of peak by quarter, averaged with similarity weights
(D5), the band of the confirmed analogs, the weights with the forecaster's overrides, and the Bass fits.

Built by finder/curve.py, unchanged; the outputs are saved to analog_weights.csv and uptake_curve.csv when they change.
The first time the curve shows in a session, a dialog lists the caveats and asks the forecaster to acknowledge them
(decisions.md 2026-12-09); they stay one click away in the side column.
Spec: analog_explorer/docs/components/app.md
"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from analog_explorer.app import state, ui  # noqa: E402
from analog_explorer import memo  # noqa: E402
from analog_explorer.finder import curve  # noqa: E402

YEARS = {4: "Year 1", 8: "Year 2", 12: "Year 3", 20: "Year 5"}

name = state.scenario()
fd = state.finder(name)
q = state.queue(fd, name)
t = fd.target
drug = fd.candidates.set_index("analog_id").drug_name.to_dict()

ui.header("Uptake curve",
          f"Share of peak prescriptions by quarter since launch, averaged over {ui.esc(t.name)}'s confirmed analogs "
          "with similarity weights. Illustrative: it shows how the analog work feeds a forecast, and isn't one.")

if len(q.confirmed) < q.min_confirmed:
    st.info(f"Confirm at least {q.min_confirmed} analogs to build the curve ({len(q.confirmed)} so far). Each "
            "confirmed analog adds its uptake, weighted by how similar it is.", icon=":material/show_chart:")
    st.page_link("views/finder.py", label="Find analogs", icon=":material/arrow_forward:")
    st.stop()

overrides = state.overrides(name, q.confirmed)
try:
    w, u, b, upper = state.build_curve(fd, q.confirmed, overrides)
except curve.CurveError as e:
    st.error(f"The weight overrides can't be used: {e}", icon=":material/error:")
    if st.button("Clear the overrides", icon=":material/restart_alt:"):
        state.set_overrides(name, {})
        st.rerun()
    st.stop()
folder = state.save_curve(name, w, u)
typ = state.typical(fd)


@st.dialog("Before you use this curve", width="medium", dismissible=False)
def acknowledge():
    """The caveats, once per session, before the curve is read (decisions.md 2026-12-09)."""
    st.html('<p class="af-step-body" style="margin-bottom:.4rem">The curve shows how the analog work feeds a '
            "forecast; it isn't a forecast. Read these before you use it or pass it on:</p>")
    ui.points(None, curve.caveats(fd.config["use_evidence"]))
    st.caption("They stay under Caveats beside the chart, and the memo PDF prints them in full.")
    if st.button("I understand", type="primary", icon=":material/check:", key="caveats-ok"):
        st.session_state["caveats_ack"] = {"by": state.reviewer() or "unknown",
                                           "at": datetime.now().strftime("%H:%M")}
        st.rerun()


if not st.session_state.get("caveats_ack"):
    acknowledge()

with st.container(horizontal=True, gap="small"):
    if state.mode() == "demo":
        st.badge("Demo data", icon=":material/science:", color="orange")
    st.badge("Illustrative", icon=":material/info:", color="orange",
             help="Not a forecast: placeholder inputs, Medicaid-derived shapes, few analogs (user journey step 5).")
    st.badge(f"{len(w)} analogs · Medicaid prescriptions", icon=":material/stacked_line_chart:", color="gray")
    bounded = [drug[a] for a in w.analog_id if a in upper]
    if bounded:
        st.badge(f"Upper bound: {', '.join(bounded)}", icon=":material/vertical_align_top:", color="gray",
                 help="These analogs haven't reached a confirmed peak (no full Q0-Q28 window), so their share of peak "
                      "is an upper bound, and so is the curve where they count (≤).")

# --- the chart --------------------------------------------------------------------------------------------------
lc = fd.tables["launch_curves"]
lines = lc[lc.analog_id.isin(w.analog_id) & ~lc.provisional.astype(bool) & lc.q_since_launch.between(0, 20)
           & lc.share_of_peak.notna()].copy()
lines["analog"] = lines.analog_id.map(drug)
lines["weight"] = lines.analog_id.map(w.set_index("analog_id").weight)
# Legend entry "Rexulti · 0.24": colour by confirmation order (w's order), so an override doesn't repaint the lines
legend = {a: f"{drug[a]} · {wt:.2f}" for a, wt in zip(w.analog_id, w.weight)}
lines["legend"] = lines.analog_id.map(legend)
palette = [ui.ANALOG_COLORS[i] if i < len(ui.ANALOG_COLORS) else ui.ANALOG_EXTRA for i in range(len(w))]
color = alt.Color("legend:N", scale=alt.Scale(domain=[legend[a] for a in w.analog_id], range=palette),
                  legend=alt.Legend(title="Analog · weight", orient="top", direction="horizontal", columns=0,
                                    symbolType="stroke", symbolStrokeWidth=3, symbolSize=260, labelFontSize=12,
                                    titleFontSize=12, titleFontWeight=500, labelColor="#3F5257",
                                    titleColor="#5B6B70"))
# Hover a line, or click legend entries (each click turns one on or off), to bring those lines forward
# and fade the others. Two selections: the legend binding works only in the first layer with the colour legend (the
# lines), and hovering needs the invisible wide lines on top. A line stands out if either picks it.
hovered = alt.selection_point(name="hovered", fields=["legend"], on="pointerover", clear="pointerout")
clicked = alt.selection_point(name="clicked", fields=["legend"], bind="legend", toggle="true")
NONE_PICKED = "!length(data('hovered_store')) && !length(data('clicked_store'))"


def picked(on, off):
    """An encoding that is `on` for the picked lines (or every line when none is picked) and `off` for the rest."""
    return {"condition": [{"test": NONE_PICKED, "value": on}, {"param": "hovered", "empty": False, "value": on},
                          {"param": "clicked", "empty": False, "value": on}], "value": off}


faded = picked(1, 0.15)
curve_df = u.dropna(subset=["weighted_share_of_peak"]).copy()
curve_df["label"] = [ui.share(v, n > 0) for v, n in zip(curve_df.weighted_share_of_peak, curve_df.n_upper_bound)]
curve_df["band"] = [f"{a:.2f}–{b_:.2f}" for a, b_ in zip(curve_df.band_min, curve_df.band_max)]

x = alt.X("q:Q", title="Quarters since launch", scale=alt.Scale(domain=[0, 20], nice=False),
          axis=alt.Axis(values=list(range(0, 21, 2)), labelExpr="'Q' + datum.value", grid=False))
y = alt.Y("v:Q", title="Share of peak", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format=".1f", tickCount=5))
band = alt.Chart(curve_df).mark_area(color=ui.ACCENT, opacity=0.12).encode(
    x=alt.X("quarter:Q", scale=alt.Scale(domain=[0, 20], nice=False), title=None),
    y=alt.Y("band_min:Q", scale=alt.Scale(domain=[0, 1]), title=None), y2="band_max:Q")
analog_lines = alt.Chart(lines.rename(columns={"q_since_launch": "q", "share_of_peak": "v"}))
analogs = analog_lines.mark_line(strokeWidth=1.75).encode(
    x=x, y=y, color=color, opacity=faded, strokeWidth=picked(2.25, 1.5)).add_params(clicked)
# The same lines, wide and invisible and on top, so a 1.5 px line is easy to hover; they carry the hover and tooltip
hit = analog_lines.mark_line(strokeWidth=12, opacity=0.001).encode(
    x=x, y=y, detail="legend:N",
    tooltip=[alt.Tooltip("analog:N", title="Analog"), alt.Tooltip("q:Q", title="Quarter"),
             alt.Tooltip("v:Q", title="Share of peak", format=".2f"),
             alt.Tooltip("weight:Q", title="Weight", format=".2f")]).add_params(hovered)
typ_df = typ.dropna(subset=["typical_share_of_peak"]).rename(columns={"quarter": "q", "typical_share_of_peak": "v"})
# A name at the end of each line, the weighted and typical curves included; names ending in the same quarter are
# spread apart so none sits on another
ends = lines.sort_values("q_since_launch").groupby("analog_id").tail(1).rename(
    columns={"q_since_launch": "q", "share_of_peak": "v"})[["q", "v", "analog", "legend"]]
w_end = curve_df.iloc[[-1]].rename(columns={"quarter": "q", "weighted_share_of_peak": "v"})
labels = pd.concat([ends.assign(kind="analog"),
                    pd.DataFrame({"q": w_end.q.values, "v": w_end.v.values, "analog": ["Weighted average"],
                                  "kind": ["weighted"]}),
                    pd.DataFrame({"q": typ_df.q.max(), "v": typ_df.v.iloc[-1], "analog": ["Typical drug"],
                                  "kind": ["typical"]})], ignore_index=True)
labels["label_y"] = labels.groupby("q").v.transform(ui.spread)
end_label = alt.Chart(labels).mark_text(align="left", dx=5, fontSize=11, color="#3F5257")
end_labels = (end_label.transform_filter(alt.datum.kind == "analog").encode(
                  x="q:Q", y="label_y:Q", text="analog:N", opacity=faded)
              + end_label.transform_filter(alt.datum.kind != "analog").mark_text(
                  align="left", dx=5, fontSize=11, fontWeight=600, color="#1C2B2F").encode(
                  x="q:Q", y="label_y:Q", text="analog:N"))
# The weighted average and the typical drug, in their own legend beside the analogs' (team feedback 2026-12-09): one
# layer, with colour and dash on the same field so Vega-Lite draws one legend with a dashed "Typical drug"
SERIES = ["Weighted average", "Typical drug"]
reference = pd.concat([
    curve_df.rename(columns={"quarter": "q", "weighted_share_of_peak": "v"})[["q", "v", "n_analogs"]].assign(
        series=SERIES[0]),
    typ_df[["q", "v", "n_analogs"]].assign(series=SERIES[1])], ignore_index=True)
# Inside the plot's top-left corner, below the year labels: every curve starts near 0, so it's always empty there
series_legend = dict(title=None, orient="none", legendX=10, legendY=22, direction="vertical", symbolType="stroke",
                     symbolStrokeWidth=3, symbolSize=260, labelFontSize=12, labelColor="#3F5257", padding=6,
                     fillColor="rgba(255,255,255,0.9)", strokeColor=ui.LINE, cornerRadius=3)
reference_lines = alt.Chart(reference).mark_line().encode(
    x=x, y=y,
    color=alt.Color("series:N", scale=alt.Scale(domain=SERIES, range=[ui.ACCENT, "#1C2B2F"]),
                    legend=alt.Legend(**series_legend)),
    strokeDash=alt.StrokeDash("series:N", scale=alt.Scale(domain=SERIES, range=[[1, 0], [6, 4]]),
                              legend=alt.Legend(**series_legend)),
    strokeWidth=alt.StrokeWidth("series:N", scale=alt.Scale(domain=SERIES, range=[3, 1.75]), legend=None),
    tooltip=[alt.Tooltip("series:N", title="Line"), alt.Tooltip("q:Q", title="Quarter"),
             alt.Tooltip("v:Q", title="Share of peak", format=".2f"),
             alt.Tooltip("n_analogs:Q", title="Analogs")])
hover = alt.selection_point(fields=["q"], nearest=True, on="pointerover", empty=False, clear="pointerout")
points = alt.Chart(curve_df.rename(columns={"quarter": "q", "weighted_share_of_peak": "v"})).mark_circle(
    size=70, color=ui.ACCENT).encode(
    x=x, y=y, opacity=alt.condition(hover, alt.value(1), alt.value(0)),
    tooltip=[alt.Tooltip("q:Q", title="Quarter"), alt.Tooltip("label:N", title="Weighted share of peak"),
             alt.Tooltip("band:N", title="Band (min–max)"), alt.Tooltip("n_analogs:Q", title="Analogs")]
).add_params(hover)
marks = pd.DataFrame({"q": list(YEARS), "label": list(YEARS.values())})
rules = alt.Chart(marks).mark_rule(color="#C3CED2", strokeDash=[3, 3]).encode(x="q:Q")
rule_labels = alt.Chart(marks).mark_text(align="left", dx=4, y=8, fontSize=11, color="#5B6B70").encode(
    x="q:Q", text="label:N")
# Independent colour scales: the analogs' legend (which a click binds to) and the reference lines' legend
chart = (band + rules + rule_labels + analogs + reference_lines + points + end_labels + hit).resolve_scale(
    color="independent", strokeDash="independent").properties(height=420).configure_view(
    strokeWidth=0).configure_axis(labelColor="#3F5257", titleColor="#3F5257", domainColor="#C3CED2",
                                  tickColor="#C3CED2", gridColor="#E6ECEE", labelFontSize=12, titleFontSize=12,
                                  titleFontWeight=500)

left, right = st.columns([2.1, 1], gap="large")
with left:
    st.altair_chart(chart, width="stretch")
    st.html('<div class="af-label">How to read it</div>')
    ui.key([("Weighted average", "the confirmed analogs' share of peak, each weighted by its similarity (Weights, "
                                 "below)"),
            ("Shaded band", "the lowest to the highest confirmed analog in each quarter"),
            ("Typical drug", f"the median of every usable {t.route_group} analog ({int(typ.n_analogs.max())}), with "
                             "no matching. If the weighted average sits near it, the analogs add little"),
            ("Gaps", "where an analog has no data for a quarter, the average uses the analogs that do"),
            ("Pick out lines", "hover a line, or click names in the analog legend; click again to let go")])

with right:
    st.subheader("At a glance", anchor=False)
    glance = u.set_index("quarter").loc[list(YEARS)]
    typical_at = typ.set_index("quarter").typical_share_of_peak
    rows = "".join(
        f"<tr><td>{YEARS[qq]} <span class='af-muted'>Q{qq}</span></td>"
        f"<td class='af-num' style='font-weight:600'>{ui.share(r.weighted_share_of_peak, r.n_upper_bound > 0)}</td>"
        f"<td class='af-num af-muted'>{r.band_min:.2f}–{r.band_max:.2f}</td>"
        f"<td class='af-num af-muted'>{ui.share(typical_at.get(qq))}</td>"
        f"<td class='af-num af-muted'>{int(r.n_analogs)}</td></tr>" for qq, r in glance.iterrows())
    st.html("<table class='af-table'><thead><tr><th></th><th class='af-num'>Weighted</th><th class='af-num'>Band</th>"
            "<th class='af-num' title='Median of every usable analog in the route group'>Typical</th>"
            f"<th class='af-num'>Analogs</th></tr></thead><tbody>{rows}</tbody></table>")
    st.space("small")
    # Acknowledged in the dialog on the first view; here to read again. The memo PDF prints them in full
    shown_caveats = curve.caveats(fd.config["use_evidence"])
    with st.popover(f"Caveats · {len(shown_caveats)}", icon=":material/warning:", width="stretch", key="caveats"):
        ui.points(None, shown_caveats, small=True)
        ack = st.session_state.get("caveats_ack")
        if isinstance(ack, dict):
            st.caption(f"Acknowledged by {ack.get('by', 'unknown')} at {ack.get('at', '')} this session.")

st.space("medium")
wcol, bcol = st.columns([1.15, 1], gap="large")

with wcol:
    st.subheader("Weights", anchor=False)
    st.caption("Each analog's similarity, normalized to sum to 1 (D5). Set an override with a reason; the other "
               "analogs share what's left in proportion to their similarity. 0 drops an analog.")
    table = pd.DataFrame({
        "analog_id": w.analog_id, "Analog": w.analog_id.map(drug), "Similarity": w.similarity.round(3),
        "Weight": w.weight.round(3), "Override": w.override_weight,
        "Reason": w.override_reason.fillna("")})
    with st.form("weights", border=False):
        edited = st.data_editor(
            table, hide_index=True, width="stretch", key=f"weights-{len(w)}-{','.join(w.analog_id)}",
            disabled=["analog_id", "Analog", "Similarity", "Weight"], column_order=["Analog", "Similarity", "Weight",
                                                                                     "Override", "Reason"],
            column_config={"Similarity": st.column_config.NumberColumn(format="%.3f"),
                           "Weight": st.column_config.NumberColumn(format="%.3f", help="Used in the curve"),
                           "Override": st.column_config.NumberColumn(min_value=0.0, max_value=1.0, step=0.01,
                                                                     format="%.2f", help="Blank = from similarity"),
                           "Reason": st.column_config.TextColumn(width="large", help="Required with an override")})
        apply, clear = st.columns([1, 1])
        submitted = apply.form_submit_button("Apply overrides", icon=":material/check:", type="primary",
                                             width="stretch")
        cleared = clear.form_submit_button("Clear overrides", icon=":material/restart_alt:", width="stretch",
                                           disabled=not overrides)
    if submitted:
        new = {}
        for r in edited.itertuples(index=False):
            if pd.notna(r.Override):
                new[r.analog_id] = {"weight": float(r.Override), "reason": str(r.Reason or "").strip()}
        try:
            curve.weights(list(w.analog_id), fd.scores, new)
        except curve.CurveError as e:
            st.error(str(e).capitalize(), icon=":material/error:")
        else:
            state.set_overrides(name, new)
            st.rerun()
    if cleared:
        state.set_overrides(name, {})
        st.rerun()

with bcol:
    st.subheader("Bass fits", anchor=False)
    st.caption("Each confirmed analog's fitted innovation (p) and imitation (q), Q0–Q20 (bass_fits.csv).")
    body = []
    for r in b.itertuples(index=False):
        flags = [f for f, on in [("weak fit", r.weak_fit_flag), ("low volume", r.low_volume),
                                 ("peak not confirmed", r.analog_id in upper)] if on is True or on == 1]
        nums = (f"<td class='af-num'>{r.p:.4f}</td><td class='af-num'>{r.q:.3f}</td><td class='af-num'>{r.m:.2f}</td>"
                f"<td class='af-num'>{r.fit_quality:.2f}</td>" if pd.notna(r.p) else
                "<td class='af-muted' colspan='4'>no fit</td>")
        body.append(f"<tr><td>{ui.esc(r.drug_name)}</td>{nums}"
                    f"<td class='af-muted'>{ui.esc(', '.join(flags))}</td></tr>")
    st.html("<table class='af-table'><thead><tr><th>Analog</th><th class='af-num'>p</th><th class='af-num'>q</th>"
            "<th class='af-num'>m</th><th class='af-num'>R²</th><th>Flags</th></tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>")

st.space("small")
with st.container(horizontal=True, gap="small", vertical_alignment="center"):
    st.download_button("Uptake curve (CSV)", u.to_csv(index=False), f"{name}_uptake_curve.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
    st.download_button("Weights (CSV)", w.to_csv(index=False), f"{name}_analog_weights.csv", "text/csv",
                       icon=":material/download:", on_click="ignore")
    st.download_button("Memo (PDF)", lambda: memo.build_pdf(state.memo_inputs(fd, q, w, u, upper)),
                       f"{name}_analog_memo.pdf", "application/pdf", icon=":material/picture_as_pdf:",
                       on_click="ignore", type="primary",
                       help="One-page-plus summary for leadership: the drug, the curve against the typical drug, the "
                            "analogs and why, the rejected ones, approved quotes with links, and the caveats.")
    st.caption("Saved as analog_weights.csv and uptake_curve.csv whenever they change.",
               help=f"`{state.where(folder)}`")
