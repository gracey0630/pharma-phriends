"""Review label reads (step 12): approve, edit or reject each label read waiting in analog_evidence.csv.

A queue on the left, the selected read on the right: its value, the quote it rests on (with the source) and the
agent's checks, then the decision. After a decision the next read in the queue opens. The queue is a pick list
(ui.py): click anywhere on a read to open it, or move with the arrow keys.

The logic is in analog_explorer/research/review.py; this page only shows rows and passes decisions on.
Spec: analog_explorer/docs/components/review.md (decisions) and app.md (screen)
"""
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_explorer import io  # noqa: E402
from analog_explorer.app import state, ui  # noqa: E402
from analog_explorer.finder.target import LINE_CATEGORIES  # noqa: E402
from analog_explorer.research import review  # noqa: E402

SHOW = {"waiting": "Waiting", "approved": "Approved", "rejected": "Rejected", "all": "All"}
SHORT = {"line_of_therapy": "Line of therapy", "n_competitors_at_launch": "Competitors", "launch_date": "Launch date",
         "dosing_frequency": "Dosing"}  # the table's narrow column; the panel uses review.FIELD_LABELS
ROUTES = {"oral": "oral", "sc": "self-injected"}  # the analog_id's route group, in words
SOURCE_NAMES = {"ORIG label": "Original FDA label"}  # source_type as shown; the file keeps its own words


def source_name(source_type):
    return SOURCE_NAMES.get(source_type, source_type)


@st.cache_data(show_spinner="Ordering by the scenario's work queue...")
def queue_order(scenario, scenarios_dir, stamp):
    """analog_id -> queue priority for the scenario (rows then sort by priority, analog, field). stamp: the scenario
    file's time, so an edited drug profile orders again."""
    from analog_explorer.research import queue
    q = queue.for_scenario(scenario, scenarios_dir=scenarios_dir)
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
target_name = state.drug_label(name)
path = state.evidence_path()
ev = review.load(path)
counts = review.counts(ev)
brands = brand_names()
ev["drug"] = [brands.get(a, a) for a in ev.analog_id]

ui.header("Review label reads",
          "A value the agent read is used only after a person approves it here. Check each value against its "
          "quote; for launch dates and competitor counts, open the source.")
if state.mode() == "demo":
    st.badge("Demo data", icon=":material/science:", color="orange", help=ui.DEMO_HELP)
if "review_flash" in st.session_state:  # set by the last decision; shown before any st.stop() below
    st.toast(st.session_state.pop("review_flash"), icon=":material/check_circle:")

# --- run the Label Research Agent (Team files only) ---------------------------------------------------------------
last_run = st.session_state.get("agent_run")
with st.expander("Run the Label Research Agent", icon=":material/smart_toy:", expanded=bool(last_run)):
    can_run, why_not = state.agent_available()
    st.caption("Reads the next analogs on the agent's work queue from their approved sources and adds each read "
               "here, waiting for review. Nothing in the file changes: an approved item isn't read again, an item "
               "waiting for review is skipped, and an item whose reads were all rejected is read again.")
    readable = state.agent_fields()
    with st.form("agent-run", border=False):
        opts = st.columns([1, 2.2, 1.2], vertical_alignment="bottom")
        lo, hi, default = state.AGENT_LIMITS["analogs"]
        n_analogs = opts[0].number_input("Analogs", lo, hi, default, step=1,
                                         help="How many analogs to read, from the top of the work queue.")
        agent_fields = opts[1].multiselect("Fields", readable, format_func=review.FIELD_LABELS.get,
                                           placeholder="All fields")
        lo, hi, default = state.AGENT_LIMITS["max_cost"]
        max_cost = opts[2].number_input("Cost cap (USD)", lo, hi, default, step=0.5, format="%.2f",
                                        help="The run stops before the next analog once it has cost this much (one "
                                             "analog can go past it).")
        go = st.form_submit_button("Run the agent", icon=":material/play_arrow:", type="primary", disabled=not can_run)
    if not can_run:
        st.caption(f":material/block: {why_not}")
    elif "launch_date" not in readable:
        st.caption(":material/info: Launch dates aren't set up on this computer, so this run leaves them out.")
    if go and can_run:
        shown = st.empty()  # the log, line by line, while the run goes (an expander can't hold st.status)
        log = state.LiveLog(lambda text: shown.code(text, language=None))
        with st.spinner("The agent is reading. Keep this page open; each analog is saved as soon as it's read."):
            try:
                written, _ = state.run_agent(name, n_analogs, agent_fields or readable, max_cost, log)
                problem = None
            except (state.AgentBusy, ValueError) as e:
                written, problem = [], str(e)
            except Exception as e:  # what the agent read before this is already in the file
                written, problem = [], f"The run stopped: {e}"
        st.session_state["agent_run"] = {"log": log.text, "written": len(written), "problem": problem}
        st.session_state["review_version"] = st.session_state.get("review_version", 0) + 1
        st.rerun()  # the counts and the queue above read the file again
    if last_run:
        if last_run["problem"]:
            st.error(last_run["problem"], icon=":material/error:")
        else:
            n_new = last_run["written"]
            st.success(f"{n_new} new read{'s' if n_new != 1 else ''} waiting for review." if n_new else
                       "No new reads: see the log for each item.", icon=":material/task_alt:")
        st.code(last_run["log"] or "(no output)", language=None)

# --- filters ----------------------------------------------------------------------------------------------------
st.session_state.update(st.session_state.pop("review_preset", None) or {})  # "Check this analog's label reads"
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
            profile = state.scenario_path(name)
            order = queue_order(name, str(profile.parent), profile.stat().st_mtime_ns if profile.exists() else 0)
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
        st.info("Every label read is decided. New reads arrive here when the Label Research Agent runs: \"Run the "
                "Label Research Agent\" above (Team files).",
                icon=":material/task_alt:")
    else:
        st.info("No reads match these filters. Clear the field or analog filter to see more.",
                icon=":material/filter_alt_off:")
    st.stop()

# --- queue (left) and the selected read (right) ------------------------------------------------------------------
ids = list(rows.row)
version = st.session_state.setdefault("review_version", 0)
# A new list (so it opens on review_current) when the filters change or after a decision
list_key = f"review-list-{version}-{show}-{','.join(fields)}-{analog.strip()}-{first}"
current = st.session_state.get(list_key, st.session_state.get("review_current"))
if current not in ids:
    current = ids[0]
st.session_state["review_current"] = current

left, right = st.columns([1, 1.35], gap="large")
with left:
    label, caption = {}, {}
    for x in rows.itertuples(index=False):
        label[x.row] = f"**{x.drug}** · {SHORT.get(x.field, x.field)}"
        check = "quote " + (x.quote_check or "not_checked").replace("_", " ")
        caption[x.row] = " · ".join([str(x.value) or "no value", x.status if show == "all" else check])
    with st.container(key="picklist-review", height=min(8 + 62 * len(ids), 600)):
        st.radio("Reads", ids, index=ids.index(current), key=list_key, format_func=label.get,
                 captions=[caption[i] for i in ids], label_visibility="collapsed")
    st.caption(f"{len(rows)} {'read' if len(rows) == 1 else 'reads'} · click a read to open it; "
               "↑ ↓ move between them")

r = rows[rows.row == current].iloc[0].to_dict()
n = r["row"]
with right, st.container(border=True):
    route = r["analog_id"].rsplit("_", 1)[-1]
    st.html(f'<div class="af-muted" style="font-size:.85rem">{ui.esc(review.FIELD_LABELS.get(r["field"], r["field"]))}'
            f' · {ui.esc(ROUTES.get(route, route))}</div>')
    st.subheader(r["drug"], anchor=False)
    st.html(f'<div class="af-value">{ui.esc(r["value"]) or "<span class=af-muted>no value</span>"}</div>')
    tags, quote_text = review.split_tags(r["quote"])  # "[derived, verify each date] ..." -> badges + the words
    with st.container(horizontal=True, gap="small"):
        ui.badge(ui.REVIEW_STATUS, r["status"])
        ui.badge(ui.QUOTE_CHECK, r["quote_check"])
        if r["source_type"]:
            shown_type = source_name(r["source_type"])
            st.badge(shown_type[:1].upper() + shown_type[1:], color="gray", icon=":material/description:")
        for tag in tags:
            ui.tag_badge(tag, r["source_type"])
    # Where the value came from and who read it, above the quote: opening the source is the reviewer's main step
    url = review.link(r["source_url"])
    source = " · ".join(x for x in [source_name(r["source_type"]) or "Source", host(r["source_url"])] if x)
    with st.container(horizontal=True, gap="small", vertical_alignment="center", key=f"source-{n}"):
        if url:
            st.link_button("Open source", url, icon=":material/open_in_new:", width="content",
                           type="primary" if r["field"] in review.SOURCE_CHECK_FIELDS else "secondary",
                           help=r["source_url"])
        else:
            st.badge("No usable source link", icon=":material/link_off:", color="red",
                     help=f"Not an http(s) link: {r['source_url']}" if r["source_url"] else "The row has no link.")
        ui.provenance(host(r["source_url"]) or source, r["extracted_by"], r["extracted_at"])
    ui.excerpt(quote_text, source, r["source_url"] or None)
    ui.points("Notes", review.reviewer_notes(r["notes"]))

    if r["status"] != "waiting":
        st.caption(f"{r['status'].capitalize()} by {r['approved_by'] or 'unknown'}"
                   + (f" at {r['approved_at']}" if r["approved_at"] else "")
                   + ". Decided reads are read-only; a correction is a newer approved read.")
        st.stop()

    need = review.needs_source_check(r["field"], r["quote_check"])
    if r["field"] in review.SOURCE_CHECK_FIELDS:
        st.caption(":material/open_in_new: Not a label quote: open the source and check the value yourself.")
    elif need:
        st.caption(":material/rule: The quote isn't verbatim on its source: check the value against the source.")
    if review.is_forecast(r["field"], r["quote"]):
        cues = ", ".join(review.forecast_cues(r["quote"]))
        st.warning(f"This quote reads like a forecast ({cues}), not a launch. Approve only if the source confirms the "
                   f"drug actually launched; otherwise reject with \"{review.FORECAST_REASON}\".",
                   icon=":material/event_busy:")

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
                                      "again against the source.")
            # An edited quote needs the source tick (review.decide). A form doesn't redraw until it's submitted, so
            # for a quote that didn't need it the tick sits here, beside the box being edited.
            edited_checked = False if need else st.checkbox(
                review.CHECK_LABEL, key=f"checked-edit-{n}",
                help="Needed to approve an edited quote: the edit is no longer the agent's checked quote.")
            st.form_submit_button("Reset to the original quote", icon=":material/undo:", key=f"reset-quote-{n}",
                                  on_click=reset_quote, args=(n,),
                                  help="Discards your edits to the quote; nothing is saved until you approve.")
        checked = st.checkbox(review.CHECK_LABEL, key=f"checked-{n}") if need else edited_checked
        note = st.text_input("Note", key=f"note-{n}", placeholder="Optional")
        act = st.columns([1, 1.6, 0.9], vertical_alignment="bottom")
        approve = act[0].form_submit_button("Approve", type="primary", icon=":material/check:", key=f"approve-{n}",
                                            width="stretch", disabled=not state.reviewer())
        reason = act[1].selectbox("Reason to reject", review.REJECT_REASONS, index=None, key=f"reason-{n}",
                                  placeholder="Reason to reject", label_visibility="collapsed")
        reject = act[2].form_submit_button("Reject", icon=":material/close:", key=f"reject-{n}", width="stretch",
                                           disabled=not state.reviewer())
    if not state.reviewer():
        st.caption(":material/badge: Type your name in the sidebar to decide: it's saved with your decision.")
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
    st.caption("One reviewer per batch: when you're done, commit the label reads file so the team sees your "
               "decisions.")
