"""Review label reads (step 12): approve, edit or reject each label read waiting in analog_evidence.csv.

A queue on the left, the selected read on the right: its value, the quote it rests on (with the source) and the
agent's checks, then the decision. After a decision the next read in the queue opens.

The logic is in analog_finder/research/review.py; this page only shows rows and passes decisions on.
Spec: analog_finder/docs/components/review.md (decisions) and app.md (screen)
"""
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from analog_finder import io  # noqa: E402
from analog_finder.app import state, ui  # noqa: E402
from analog_finder.finder.target import LINE_CATEGORIES  # noqa: E402
from analog_finder.research import review  # noqa: E402

SHOW = {"waiting": "Waiting", "approved": "Approved", "rejected": "Rejected", "all": "All"}
SHORT = {"line_of_therapy": "Line of therapy", "n_competitors_at_launch": "Competitors", "launch_date": "Launch date",
         "dosing_frequency": "Dosing"}  # the table's narrow column; the panel uses review.FIELD_LABELS


@st.cache_data(show_spinner="Ordering by the scenario's work queue...")
def queue_order(scenario):
    """analog_id -> queue priority for the scenario (rows then sort by priority, analog, field)."""
    from analog_finder.research import queue
    q = queue.for_scenario(scenario)
    return q.groupby("analog_id").priority.min().to_dict()


@st.cache_data(show_spinner=False)
def brand_names():
    pool = io.load_tables(names=["candidate_pool"])["candidate_pool"]
    return pool.set_index("analog_id").brand_name.astype(str).to_dict()


def reset_quote(n):
    """Back to the agent's quote for row n: its box gets a new key, so it starts again from the file's quote."""
    resets = st.session_state.setdefault("quote_resets", {})
    resets[n] = resets.get(n, 0) + 1


def host(url):
    return urlparse(str(url)).netloc.removeprefix("www.") if url else ""


name = state.scenario()
target_name = io.load_scenario(name).get("name", name.title())
path = state.evidence_path()
ev = review.load(path)
counts = review.counts(ev)
brands = brand_names()
ev["drug"] = [brands.get(a, a) for a in ev.analog_id]

ui.header("Review label reads",
          "A value the agent read is used only after a person approves it here. Check each value against its "
          "quote; for launch dates and competitor counts, open the source.")
if state.mode() == "demo":
    st.badge("Demo data", icon=":material/science:", color="orange",
             help="Sample agent reads in a sandbox copy; the team's files aren't changed.")
if "review_flash" in st.session_state:  # set by the last decision; shown before any st.stop() below
    st.toast(st.session_state.pop("review_flash"), icon=":material/check_circle:")

# --- filters ----------------------------------------------------------------------------------------------------
bar = st.columns([2.1, 1.7, 1.3], vertical_alignment="bottom")
st.session_state.setdefault("show", "waiting")  # a default here, not in the widget: Find analogs may set "all"
show = bar[0].segmented_control(
    "Show", list(SHOW), key="show", required=True,
    format_func=lambda s: f"{SHOW[s]} {len(ev) if s == 'all' else counts[s]}")
fields = bar[1].multiselect("Fields", list(review.FIELD_LABELS), format_func=review.FIELD_LABELS.get, key="fields",
                            placeholder="All fields")
analog = bar[2].text_input("Analog", key="analog", placeholder="Search, e.g. latuda")
if state.role() == "reviewer":  # a label reviewer isn't told which drug is being forecast
    first = st.toggle("Priority reads first", key="scenario_first", disabled=show != "waiting",
                      help="The agent's work queue order: the most needed analogs first. Off: analog A to Z.")
else:
    first = st.toggle(f"{target_name}'s analogs first", key="scenario_first", disabled=show != "waiting",
                      help=f"Puts {target_name}'s expected analogs first, then its therapeutic area, then the rest "
                           "(the agent's work queue order). Off: analog A to Z.")

if show == "waiting":
    order = {}
    if first:
        try:
            order = queue_order(name)
        except Exception as e:  # a scenario that can't build a queue shouldn't hide the rows
            st.warning(f"Couldn't order by the work queue: {e}")
    rows = review.to_review(ev, order)
else:
    rows = ev if show == "all" else ev[ev.status == show]
if fields:
    rows = rows[rows.field.isin(fields)]
if analog.strip():
    s = analog.strip().lower()
    rows = rows[rows.analog_id.str.lower().str.contains(s, regex=False)
                | rows.drug.str.lower().str.contains(s, regex=False)]

if rows.empty:
    st.space("small")
    if show == "waiting" and not counts["waiting"]:
        st.info("Every label read is decided. New reads arrive here when the Label Research Agent runs, e.g. "
                "`python -m analog_finder.research --analogs latuda_oral`.", icon=":material/task_alt:")
    else:
        st.info("No reads match these filters. Clear the field or analog filter to see more.",
                icon=":material/filter_alt_off:")
    st.stop()

# --- queue (left) and the selected read (right) ------------------------------------------------------------------
ids = list(rows.row)
version = st.session_state.setdefault("review_version", 0)
table_key = f"review-table-{version}-{show}-{','.join(fields)}-{analog.strip()}-{first}"
picked = (st.session_state.get(table_key) or {}).get("selection", {}).get("rows", [])
current = st.session_state.get("review_current")
if picked and picked[0] < len(ids):
    current = ids[picked[0]]
if current not in ids:
    current = ids[0]
st.session_state["review_current"] = current

left, right = st.columns([1.15, 1.2], gap="large")
with left:
    table = pd.DataFrame({
        "Analog": rows.drug.values,
        "Field": rows.field.map(lambda f: SHORT.get(f, f)).values,
        "Value": rows.value.values,
        "Quote": rows.quote_check.replace("", "not_checked").str.replace("_", " ").values,
        "Status": rows.status.str.capitalize().values,
    })
    st.dataframe(table, key=table_key, on_select="rerun", selection_mode="single-row", hide_index=True,
                 selection_default={"selection": {"rows": [ids.index(current)], "columns": []}},
                 height=min(38 + 35 * len(table), 38 + 35 * 14),
                 column_order=["Analog", "Field", "Value", "Status" if show == "all" else "Quote"],
                 column_config={"Value": st.column_config.TextColumn(width=140),
                                "Quote": st.column_config.TextColumn("Quote check")})
    st.caption(f"{len(rows)} {'read' if len(rows) == 1 else 'reads'} · select a row to open it")

r = rows[rows.row == current].iloc[0].to_dict()
n = r["row"]
with right, st.container(border=True):
    st.html(f'<div class="af-muted" style="font-size:.85rem">{ui.esc(review.FIELD_LABELS.get(r["field"], r["field"]))}'
            f' · <span class="af-id">{ui.esc(r["analog_id"])}</span></div>')
    st.subheader(r["drug"], anchor=False)
    st.html(f'<div class="af-value">{ui.esc(r["value"]) or "<span class=af-muted>no value</span>"}</div>')
    with st.container(horizontal=True, gap="small"):
        ui.badge(ui.REVIEW_STATUS, r["status"])
        ui.badge(ui.QUOTE_CHECK, r["quote_check"])
        if r["source_type"]:
            st.badge(r["source_type"], color="gray", icon=":material/description:")
    # Where the value came from and who read it, above the quote: opening the source is the reviewer's main step
    url = review.link(r["source_url"])
    source = " · ".join(x for x in [r["source_type"] or "Source", host(r["source_url"])] if x)
    with st.container(horizontal=True, gap="small", vertical_alignment="center", key=f"source-{n}"):
        if url:
            st.link_button("Open source", url, icon=":material/open_in_new:", width="content",
                           type="primary" if r["field"] in review.SOURCE_CHECK_FIELDS else "secondary",
                           help=r["source_url"])
        else:
            st.badge("No usable source link", icon=":material/link_off:", color="red",
                     help=f"Not an http(s) link: {r['source_url']}" if r["source_url"] else "The row has no link.")
        ui.provenance(host(r["source_url"]) or source, r["extracted_by"], r["extracted_at"])
    ui.excerpt(r["quote"], source, r["source_url"] or None)
    if r["notes"]:
        ui.points("Notes", [x.strip() for x in str(r["notes"]).split(";") if x.strip()])

    if r["status"] != "waiting":
        st.caption(f"{r['status'].capitalize()} by {r['approved_by'] or 'unknown'}"
                   + (f" at {r['approved_at']}" if r["approved_at"] else "")
                   + ". Decided rows are read-only; a correction is a newer approved row.")
        st.stop()

    need = review.needs_source_check(r["field"], r["quote_check"])
    if r["field"] in review.SOURCE_CHECK_FIELDS:
        st.caption(":material/open_in_new: Not a label quote: open the source and check the value yourself.")
    elif need:
        st.caption(":material/rule: The quote isn't verbatim on its source: check the value against the source.")
    if review.is_forecast(r["field"], r["quote"]):
        st.warning("This quote reads like a forecast (e.g. \"expected\", \"plans to\", \"will be available\" or "
                   "[excerpt, verify]), not a launch. Approve only if the source confirms the drug actually launched; "
                   f"otherwise reject with \"{review.FORECAST_REASON}\".", icon=":material/event_busy:")

    with st.form(key=f"form-{n}", border=False):
        if r["field"] == "line_of_therapy":
            cats = list(LINE_CATEGORIES)
            cur = r["value"].strip().lower()
            value = st.segmented_control("Value", cats, default=cur if cur in cats else cats[0], required=True,
                                         key=f"value-{n}", help="first: untreated patients only · later: after "
                                         "prior therapy · any: no prior-therapy requirement")
        else:
            value = st.text_input("Value", r["value"], key=f"value-{n}")
        resets = st.session_state.setdefault("quote_resets", {})
        with st.expander("Edit the quote", icon=":material/edit:", expanded=bool(resets.get(n))):
            # The key gains a counter on each reset, so the box comes back with the agent's quote (a widget's value
            # can't be set back from inside its own form)
            quote = st.text_area("Quote", r["quote"], key=f"quote-{n}-{resets.get(n, 0)}",
                                 label_visibility="collapsed",
                                 help="Only if the value rests on different words; an edited quote is checked "
                                      "again by `python -m pipeline.labels --check`.")
            st.form_submit_button("Reset to the original quote", icon=":material/undo:", key=f"reset-quote-{n}",
                                  on_click=reset_quote, args=(n,),
                                  help="Discards your edits to the quote; nothing is saved until you approve.")
        checked = st.checkbox(review.CHECK_LABEL, key=f"checked-{n}") if need else False
        note = st.text_input("Note", key=f"note-{n}", placeholder="Optional; saved in notes")
        act = st.columns([1, 1.6, 0.9], vertical_alignment="bottom")
        approve = act[0].form_submit_button("Approve", type="primary", icon=":material/check:", key=f"approve-{n}",
                                            width="stretch", disabled=not state.reviewer())
        reason = act[1].selectbox("Reason to reject", review.REJECT_REASONS, index=None, key=f"reason-{n}",
                                  placeholder="Reason to reject", label_visibility="collapsed")
        reject = act[2].form_submit_button("Reject", icon=":material/close:", key=f"reject-{n}", width="stretch",
                                           disabled=not state.reviewer())
    if not state.reviewer():
        st.caption(":material/badge: Type your name in the sidebar to decide: it's saved as approved_by.")
    if approve or reject:
        try:
            review.decide(path, n, r["fingerprint"], "approve" if approve else "reject", state.reviewer(),
                          value=value, quote=quote, checked=checked, reason=reason or "", note=note)
        except review.ReviewError as e:
            st.error(str(e), icon=":material/error:")
        else:
            nxt = [i for i in ids if i != n]
            after = [i for i in ids[ids.index(n) + 1:] if i != n]
            st.session_state["review_current"] = (after or nxt or [None])[0]
            st.session_state["review_version"] = version + 1
            verb = "Approved" if approve else "Rejected"
            st.session_state["review_flash"] = (f"{verb}: {r['analog_id']} "
                                                f"{review.FIELD_LABELS.get(r['field'], r['field'])}")
            st.rerun()

if state.mode() == "live":
    st.caption("One reviewer per batch: when you're done, run `python -m pipeline.labels --check` and commit "
               f"`{state.where(path)}`.")
