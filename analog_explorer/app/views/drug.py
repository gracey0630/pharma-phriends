"""Drug profile (journey step 1): the drug being forecast, entered in a form or picked from the ones saved before.

The forecaster's opening page: pick or enter the drug here, then Find analogs, then Uptake curve. Saving writes a
scenario file, the one the CLI runs with --scenario <slug> (drugs.py builds and checks it); where it goes follows the
data mode (state.drugs_dir): the demo sandbox, or analog_explorer/scenarios/ with Team files. A hand-written file
(Torevia's) opens in the form but is saved as a new drug only, so its comments and committed outputs stay as they are.

Spec: analog_explorer/docs/components/app.md
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_explorer import io  # noqa: E402
from analog_explorer.app import drugs, state, ui  # noqa: E402
from analog_explorer.finder.target import LINE_CATEGORIES  # noqa: E402

ROUTES = {"oral": "Oral", "sc": "Self-injected (SC)"}
DOSING = ["once daily", "twice daily", "three times daily", "once weekly", "every 2 weeks", "every 4 weeks",
          "every 8 weeks", "every 12 weeks", "as needed"]
LINES = {"first": "First", "later": "Later", "any": "Any", "not stated": "Not stated"}


@st.cache_data(show_spinner=False)
def choices():
    """The pool's ATC 4 classes and dosage forms, for the form's lists (a value not in them can be typed)."""
    t = io.load_tables(names=["analog_features", "candidate_pool"])

    def parts(col):
        return sorted({p.strip() for v in col.dropna().astype(str) for p in v.split(";") if p.strip()})
    return parts(t["analog_features"].class_narrow), parts(t["candidate_pool"].dosage_form)


def options(values, current):
    """A list's options, with the drug's own value added when the list doesn't have it."""
    return values + [current] if current and current not in values else values


def pick(key):
    """Open the drug picked in Your drugs (a callback, so the sidebar's Drug box can follow it)."""
    st.session_state["scenario_name"] = st.session_state[key]
    st.session_state["drug_new"] = False


def start_new():
    st.session_state["drug_new"] = True
    st.session_state["drug_new_n"] = st.session_state.get("drug_new_n", 0) + 1


def stop_deleting():
    st.session_state.pop("drug_delete", None)


@st.dialog("Delete this drug?", width="medium", on_dismiss=stop_deleting)
def confirm_delete(name):
    """What deleting removes, then Delete or Cancel: the profile and its analog decisions, weights and curve."""
    label = state.drug_label(name)
    out = state.scenarios_out(name) / name
    files = [state.scenario_path(name)] + [out / f"{t}.csv" for t in io.OUTPUTS if (out / f"{t}.csv").exists()]
    st.markdown(f"**{label}** and everything the app saved for it:")
    st.markdown("\n".join(f"- `{state.where(f)}`" for f in files))
    if state.mode() == "demo":
        st.caption("Demo data: only the sandbox changes.")
    else:
        st.caption("Team files: the files are deleted from this computer. If the team already committed them, git "
                   "still has them: commit the deletion to remove the drug for everyone, or restore it from git.")
    with st.container(horizontal=True, gap="small"):
        if st.button(f"Delete {label}", type="primary", icon=":material/delete:", key="drug-delete-ok"):
            try:
                state.delete_drug(name)
            except drugs.DrugError as e:
                st.error(str(e), icon=":material/error:")
            else:
                stop_deleting()
                st.session_state["drug_flash"] = f"Deleted {label}"
                st.rerun()
        if st.button("Cancel", key="drug-delete-cancel"):
            stop_deleting()
            st.rerun()


name = state.scenario()
new = bool(st.session_state.get("drug_new"))
spec = {} if new else state.scenario_spec(name)
v = dict(spec.get("target") or {})
in_app = drugs.made_in_app(spec)
editable = not new and state.editable(name)  # saved here, in this data mode's folder: "Save changes" writes there

ui.header("Drug profile",
          "Describe the drug you're forecasting, or pick one you saved. Find analogs ranks past launches by how "
          "alike they are to this profile, and the uptake curve follows from the ones you confirm.")
if "drug_flash" in st.session_state:
    st.toast(st.session_state.pop("drug_flash"), icon=":material/check_circle:")
classes, forms = choices()

side, main = st.columns([1, 2.6], gap="large")

with side:
    st.subheader("Your drugs", anchor=False)
    names = state.scenarios()
    labels, captions = {}, {}
    for n in names:
        try:
            t = state.scenario_spec(n).get("target") or {}
        except (OSError, ValueError):
            t = {}
        labels[n] = state.drug_label(n)
        captions[n] = " · ".join(x for x in [ROUTES.get(t.get("route_group"), ""),
                                             str(t.get("class_narrow") or "").split(" ")[0]] if x)
    key = f"drug-pick-{name}-{new}"
    with st.container(key="picklist-drugs"):
        st.radio("Your drugs", names, index=None if new else names.index(name), key=key,
                 format_func=labels.get, captions=[captions[n] for n in names], label_visibility="collapsed",
                 on_change=pick, args=(key,))
    st.button("New drug", icon=":material/add:", key="drug-new", on_click=start_new, width="stretch",
              type="primary" if new else "secondary")
    if state.mode() == "demo":
        st.caption("Demo data: drugs you add are saved in the sandbox, and Reset demo data clears them.")
    else:
        st.caption("Team files: drugs you add are saved in analog_explorer/scenarios/. Commit them to share; the "
                   "command line runs one with `--scenario <name>`.")

with main:
    if new:
        st.subheader("New drug", anchor=False)
        kp = f"drug-new-{st.session_state.get('drug_new_n', 0)}"
    else:
        st.subheader(state.drug_label(name), anchor=False)
        kp = f"drug-{name}"
        with st.container(horizontal=True, gap="small"):
            if in_app:
                saved = spec["saved_in_app"]
                st.badge(f"Saved in the app by {saved.get('by', 'unknown')} on {str(saved.get('at', ''))[:10]}",
                         icon=":material/edit_note:", color="gray")
            else:
                st.badge("Written by hand", icon=":material/description:", color="gray",
                         help="The team's scenario file, with comments. Your changes are saved as a new drug, so "
                              "the file and its committed outputs stay as they are.")
            st.badge(state.where(state.scenario_path(name)), icon=":material/folder:", color="gray")

    def text(label, field, help=None, placeholder=None, area=False, where=st):
        widget = where.text_area if area else where.text_input
        kwargs = {"height": 90} if area else {}
        return widget(label, str(v.get(field) or ""), key=f"{kp}-{field}", help=help, placeholder=placeholder,
                      **kwargs)

    form = {}
    with st.form(f"form-{kp}", border=True):
        st.html('<div class="af-label">The drug</div>')
        a, b = st.columns([2, 1])
        form["name"] = text("Brand name *", "name", where=a, placeholder="e.g. Torevia")
        form["launch_date"] = text("Expected launch", "launch_date", where=b, placeholder="YYYY-MM")
        form["indication"] = text(
            "Indication, as the label words it *", "indication", area=True,
            placeholder="e.g. TOREVIA is indicated for the treatment of schizophrenia in adults.",
            help="Used in matching: compared with each past launch's indication at approval.")
        form["target_patient_definition"] = text(
            "Patients", "target_patient_definition", area=True,
            help="Who will take it in practice (e.g. switching after a generic). The label basis goes in Line of "
                 "therapy.")

        st.html('<div class="af-label">Class, route and dosing</div>')
        a, b = st.columns([2, 1])
        cls = str(v.get("class_narrow") or "")
        cls_opts = options(classes, cls)
        form["class_narrow"] = a.selectbox(
            "Class (ATC 4) *", cls_opts, index=cls_opts.index(cls) if cls else None, key=f"{kp}-class_narrow",
            accept_new_options=True, placeholder="Pick or type, e.g. N05AX Other antipsychotics",
            help="Used in matching: the same ATC 4 class scores highest, then the same ATC 3 and the same area "
                 "(both derived from this code).")
        form["route_group"] = b.segmented_control(
            "Route *", list(ROUTES), format_func=ROUTES.get, default=v.get("route_group"), key=f"{kp}-route_group",
            help="Only past launches in the same route group are candidates.")
        a, b, c = st.columns([1.4, 1.4, 0.8])
        dform = str(v.get("dosage_form") or "")
        form_opts = options(forms, dform)
        form["dosage_form"] = a.selectbox("Dosage form", form_opts, index=form_opts.index(dform) if dform else None,
                                          key=f"{kp}-dosage_form", accept_new_options=True,
                                          placeholder="e.g. TABLET")
        dose = str(v.get("dosing_frequency") or "")
        dose_opts = options(DOSING, dose)
        form["dosing_frequency"] = b.selectbox(
            "Dosing frequency", dose_opts, index=dose_opts.index(dose) if dose else None,
            key=f"{kp}-dosing_frequency", accept_new_options=True, placeholder="e.g. once daily",
            help="Used in matching: compared as doses per week with each analog's approved label read.")
        form["days_supply"] = c.number_input("Days supply", min_value=1, max_value=365, step=1,
                                             value=int(v["days_supply"]) if v.get("days_supply") else None,
                                             key=f"{kp}-days_supply")

        st.html('<div class="af-label">Market at launch</div>')
        form["line_of_therapy"] = st.segmented_control(
            "Line of therapy (label basis)", list(LINE_CATEGORIES), format_func=LINES.get,
            default=v.get("line_of_therapy") or None, key=f"{kp}-line_of_therapy",
            help="What the label says about prior therapy: first (untreated patients only), later (after prior "
                 "therapy), any (no requirement), not stated. Used in matching against each analog's approved label read.")
        a, b, c = st.columns([1, 1, 1], vertical_alignment="bottom")
        form["n_competitors_at_launch"] = a.number_input(
            "Competitors at launch", min_value=0, step=1, key=f"{kp}-n_competitors_at_launch",
            value=int(v["n_competitors_at_launch"]) if v.get("n_competitors_at_launch") is not None else None,
            help="Branded novel drugs for the same indication and setting with no generic by launch. Order of entry "
                 "is 1 + this. Used in matching against each analog's approved count.")
        form["expected_n_entrants"] = text("Expected eventual entrants", "expected_n_entrants", where=b,
                                           placeholder="e.g. 8-10")
        form["is_estimate"] = c.checkbox("Pre-launch estimates", value=bool(v.get("is_estimate", True)),
                                         key=f"{kp}-is_estimate",
                                         help="Competitors and order of entry are estimates, as for any drug not "
                                              "launched yet.")
        form["first_definition"] = text("What “first” means here", "first_definition",
                                        placeholder="e.g. not first in class, for the indication or at this line")
        form["efficacy_safety_vs_soc"] = text("Efficacy and safety vs. standard of care", "efficacy_safety_vs_soc",
                                              area=True)
        form["dosing_vs_alternatives"] = text("Dosing vs. alternatives", "dosing_vs_alternatives")

        who = state.reviewer()
        with st.container(horizontal=True, gap="small"):
            save = save_new = False
            if new:
                save_new = st.form_submit_button("Save drug", type="primary", icon=":material/save:",
                                                 disabled=not who)
            else:
                if editable:
                    save = st.form_submit_button("Save changes", type="primary", icon=":material/save:",
                                                 disabled=not who)
                save_new = st.form_submit_button("Save as a new drug", icon=":material/library_add:",
                                                 type="secondary" if editable else "primary", disabled=not who)
        if not who:
            st.caption(":material/badge: Type your name in the sidebar to save: it's saved with the drug.")
        elif not new and not in_app:
            st.caption(f"{state.drug_label(name)}'s file is the team's, written by hand: save your changes as a new "
                       "drug with another brand name.")
    if save or save_new:
        try:
            out = drugs.build(form, who, base=None if new else spec)
            if save:  # only offered when editable: the drug is in this data mode's folder
                slug = name
                drugs.save(out, state.drugs_dir(), slug, overwrite=True)
            else:
                slug = drugs.slug(form["name"])
                drugs.save(out, state.drugs_dir(), slug, taken=state.scenarios())
        except drugs.DrugError as e:
            st.error(str(e), icon=":material/error:")
        else:
            st.session_state["scenario_name"] = slug  # the sidebar's Drug box follows it (Home.py)
            st.session_state["drug_new"] = False
            st.session_state["drug_flash"] = f"Saved {out['name']}"
            st.rerun()

    if not new:
        st.space("small")
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            if st.button(f"Find analogs for {state.drug_label(name)}", type="primary",
                         icon=":material/arrow_forward:", key="drug-to-finder"):
                st.switch_page("views/finder.py")
            if state.deletable(name):
                st.button("Delete this drug", type="tertiary", icon=":material/delete:", key="drug-delete",
                          help="Deletes the profile and its analog decisions, weights and curve; asks first.",
                          on_click=st.session_state.__setitem__, args=("drug_delete", name))
        if st.session_state.get("drug_delete") == name and state.deletable(name):
            confirm_delete(name)  # open until Delete, Cancel or closed (a flag, so it holds across reruns)
        if in_app and not editable:
            st.caption("Saved with Team files: switch the data mode to Team files to change or delete it. Here you "
                       "can save your changes as a new drug.")
