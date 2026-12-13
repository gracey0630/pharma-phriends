"""Overview: the drug being forecast, where each stage of the work stands, and the next thing to do. In the navigation
on its own, above the Forecast group, so it can be opened from anywhere.

Spec: analog_explorer/docs/components/app.md
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_explorer.app import drugs, state, ui  # noqa: E402
from analog_explorer.finder import curve, loop  # noqa: E402
from analog_explorer.research import review  # noqa: E402

name = state.scenario()
spec = state.scenario_spec(name)
fd = state.finder(name)
t, tgt = fd.target, spec.get("target", {})
ev = review.load(state.evidence_path())
counts = review.counts(ev)
q = state.queue(fd, name)
drug = fd.candidates.set_index("analog_id").drug_name.to_dict()

ui.header(f"{t.name} launch analogs",
          f"Choose and defend the trajectory input for {ui.esc(t.name)}'s launch forecast: the past launches it "
          "is most like, the uptake curve they imply, and the label evidence behind them.")
with st.container(horizontal=True, gap="small"):
    if state.mode() == "demo":
        st.badge("Demo data", icon=":material/science:", color="orange",
                 help="A fixed demo set of real label reads, a few left to review, in a sandbox copy; the team's files "
                  "aren't changed.")
    label, why = state.card_source(fd)
    st.badge(label, icon=":material/description:", color="gray", help=why)
st.space("small")

work, profile = st.columns([1.35, 1], gap="large")

# --- the three stages: (title, status, note, page, link label) ---------------------------------------------------
expected = set(spec.get("expected_analogs") or [])
waiting_expected = int(((ev.status == "waiting") & ev.analog_id.isin(expected)).sum())
note = f"{counts['approved']} approved · {counts['rejected']} rejected"
if waiting_expected:
    note += f" · {waiting_expected} waiting for {t.name}'s expected analogs"
steps = [("Label evidence behind the matches",
          f"{counts['waiting']} label reads wait for review" if counts["waiting"] else "Every label read is decided",
          note, "views/review.py", "Review label reads")]

log = q.to_frame()
rejected = log[(log.decision == "rejected") & log.analog_id.isin(q.rejected)].drop_duplicates("analog_id", keep="last")
parts = [f"{len(q.open)} to decide"] if q.open else []
if len(rejected):
    parts.append("rejected: " + "; ".join(
        f"{drug[r.analog_id]} ({loop.REJECT_REASONS.get(str(r.reason).split(':')[0], r.reason)})"
        for r in rejected.itertuples()))
parts.append(f"{len(fd.candidates)} usable {t.route_group} analogs scored")
steps.append(("Analog set",
              f"{len(q.confirmed)} confirmed: {', '.join(drug[a] for a in q.confirmed)}" if q.confirmed
              else f"Top {fd.config['top_k']} shown, none confirmed yet",
              " · ".join(parts), "views/finder.py", "Find analogs"))

if len(q.confirmed) >= q.min_confirmed:
    try:
        w, u, _, upper = state.build_curve(fd, q.confirmed, state.overrides(name, q.confirmed))
    except curve.CurveError as e:
        body, note = "The weights need fixing", str(e)
    else:
        y3 = u.set_index("quarter").loc[12]
        body = (f"Year 3 (Q12): {ui.share(y3.weighted_share_of_peak, y3.n_upper_bound > 0)} of peak; "
                f"analog band {y3.band_min:.2f}–{y3.band_max:.2f}")
        note = f"Similarity-weighted over {len(w)} analogs · Medicaid prescriptions · illustrative"
else:
    body = f"Needs {q.min_confirmed} confirmed analogs ({len(q.confirmed)} so far)"
    note = "The curve averages the confirmed analogs' uptake, weighted by similarity."
steps.append(("Uptake curve", body, note, "views/curve.py", "Uptake curve"))
if drugs.made_in_app(spec):
    saved = spec["saved_in_app"]
    made = f"Saved in the app by {saved.get('by', 'unknown')} on {str(saved.get('at', ''))[:10]}"
else:
    made = "The team's scenario file, written by hand"
profile_step = ("Drug profile", " · ".join(x for x in [t.name, t.route_group, tgt.get("class_narrow", t.atc4)] if x),
                made, "views/drug.py", "Drug profile")
# the journey's order: the drug, then the forecast; the label evidence behind it last, to check
steps = [profile_step] + steps[1:] + steps[:1]

with work:
    st.subheader("Where the work stands", anchor=False)
    with st.container(border=True, key="steps"):
        for i, (title, body, note, page, label) in enumerate(steps, 1):
            with st.container(key=f"step-{i}"):
                text, link = st.columns([3, 1.45], vertical_alignment="center")
                text.html(f'<p class="af-step-title">{ui.esc(title)}</p><p class="af-step-body">{ui.esc(body)}</p>'
                          f'<p class="af-step-note">{ui.esc(note)}</p>')
                link.page_link(page, label=label, icon=":material/arrow_forward:")
    st.space("small")
    with st.expander("Scope and data limits", icon=":material/info:"):
        st.markdown(
            "- **US only.** Novel brands (new molecular entity or new biologic), first indication, no generic entry in "
            "the first three years; pharmacy-dispensed and self-administered.\n"
            "- **Curves are Medicaid prescriptions** (SDUD), so they may differ from commercial or Medicare uptake.\n"
            "- **Suppressed Medicaid rows** (under 11 prescriptions) are imputed at 5, and a quarter with no row "
            "counts as 0. Neither reading is confirmed with CMS.\n"
            "- **Share of peak** is against each analog's Q0–Q28 peak. For recent launches without the full window it "
            "is an upper bound, shown as ≤.\n"
            "- **Label reads** (line of therapy, dosing, launch date, competitors) count only after a person approves "
            "them. Approved line of therapy, dosing and competitors count in matching (`use_evidence`, on since "
            "2026-12-11, before an evaluation): analogs with matching reads score above analogs with none, and the "
            "backtests don't use reads yet (plan step 15).")

with profile:
    st.subheader("Drug profile", anchor=False)
    entry = []
    if t.order_of_entry:
        n = t.order_of_entry
        entry.append(f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')} "
                     "branded entrant")
    if t.n_competitors is not None:
        entry.append(f"{t.n_competitors:g} competitors at launch")
    route = " · ".join(x for x in [t.route_group, (t.dosage_form or "").lower(), t.dosing_frequency,
                                   f"{tgt['days_supply']}-day supply" if tgt.get("days_supply") else ""] if x)
    ui.facts([
        ("Indication", ui.esc(t.indication_text)),
        ("Patients", ui.esc(tgt.get("target_patient_definition", ""))),
        ("Class", ui.esc(tgt.get("class_narrow", t.atc4)) + ' <span class="af-muted">(ATC&nbsp;4)</span>'),
        ("Route and dosing", ui.esc(route)),
        ("Line of therapy", ui.esc(t.line_of_therapy) + ' <span class="af-muted">(label basis)</span>'
         if t.line_of_therapy else ""),
        ("Entry", ui.esc(", ".join(entry)) + (' <span class="af-muted">(estimates)</span>' if t.is_estimate else "")),
        ("vs. standard of care", ui.esc(tgt.get("efficacy_safety_vs_soc", ""))),
        ("Expected launch", ui.esc(tgt.get("launch_date", ""))),
    ])
    st.caption(f"From {state.where(state.scenario_path(name))}")
    st.page_link("views/drug.py", label="Edit the drug profile", icon=":material/edit:")
