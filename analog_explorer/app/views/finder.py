"""Find analogs (step 14): the confirm loop (D3) in the browser, with a summary card per candidate (step 13).

The top k candidates are shown; the forecaster confirms or rejects each, and a rejection brings in the next-ranked
candidate. Decisions are saved to analog_recommendations.csv after each one, so a session resumes where it stopped.
The loop logic is finder/loop.py and the cards finder/summarize.py, unchanged; this page shows them.

Spec: analog_explorer/docs/components/app.md
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_explorer.app import state, ui  # noqa: E402
from analog_explorer.finder import llm_rank, loop  # noqa: E402

name = state.scenario()
fd = state.finder(name)
q = state.queue(fd, name)
t = fd.target
drug = fd.candidates.set_index("analog_id").drug_name.to_dict()
who = state.reviewer()

ui.header("Find analogs",
          f"Past launches ranked by similarity to {ui.esc(t.name)}. Confirm the ones whose uptake you would defend "
          f"as comparable; a rejection brings in the next-ranked candidate. You can stop at {q.min_confirmed} "
          "confirmed.")
with st.container(horizontal=True, gap="small"):
    if state.mode() == "demo":
        st.badge("Demo data", icon=":material/science:", color="orange",
                 help="Decisions go to a sandbox copy; the team's files aren't changed.")
    label, why = state.card_source(fd)
    st.badge(label, icon=":material/description:", color="gray", help=why)
    st.badge(f"{len(fd.candidates)} usable {t.route_group} analogs", icon=":material/filter_alt:", color="gray",
             help="After the hard filters (D1, D2): usable in the checks.md funnel and in the target's route group.")

can_rank, why_not = state.rank_available()
st.toggle("Show second opinion", key="llm_rank_on", disabled=not can_rank, on_change=state.forget_blind,
          **({} if "llm_rank_on" in st.session_state else {"value": state.rank_on(fd)}),
          help=why_not or "An AI ranks the candidates from their drug information alone, without the "
                          "recommender's scores, and its picks are shown next to the recommender's. The "
                          "recommender's ranking is the one you decide on. An early feature: we're still measuring "
                          "how often it helps.")
blind, compared = None, None
if can_rank and st.session_state.get("llm_rank_on"):
    with st.spinner("Asking the AI for its ranking..."):
        blind, rank_problem = state.blind_ranking(fd, name)
    if rank_problem:
        st.warning(rank_problem, icon=":material/smart_toy:")
    else:
        compared = llm_rank.compare(fd.scores, blind, q.top_k)
model_rank = {} if blind is None else {p["analog_id"]: p["model_rank"] for p in blind.picks}

problem = state.summarizer(fd)[1]
if problem:
    st.warning(problem, icon=":material/description:")
if "queue_notice" in st.session_state:
    st.warning(st.session_state.pop("queue_notice"), icon=":material/history:")
if "finder_flash" in st.session_state:
    st.toast(st.session_state.pop("finder_flash"), icon=":material/check_circle:")


def act(fn, message):
    """Run a queue action, save the log and rerun; show the queue's refusal inline instead."""
    try:
        fn()
    except loop.LoopError as e:
        st.error(str(e), icon=":material/error:")
        return
    state.save_queue(q, name)
    st.session_state["finder_flash"] = message
    st.rerun()


def headline(c):
    """The card's headline (the rank, name and similarity are shown above it, not in it)."""
    text = c["headline"]
    return text[:1].upper() + text[1:]


def candidate(analog_id):
    c = state.card(fd, analog_id)
    a = fd.candidates.set_index("analog_id").loc[analog_id]
    with st.container(border=True, key=f"cand-{analog_id}"):
        head, score = st.columns([4, 1], vertical_alignment="top")
        with head:
            meta = [f"#{c['rank']}", f'<span class="af-id">{ui.esc(analog_id)}</span>']
            if fd.launch.get(analog_id):
                meta.append(f"launched {ui.esc(fd.launch[analog_id])}")
            if blind is not None:
                meta.append(f"AI #{model_rank[analog_id]}" if analog_id in model_rank
                            else f"not in the AI's top {blind.top_n}")
            st.html(f'<div class="af-muted" style="font-size:.85rem">{" · ".join(meta)}</div>')
            st.subheader(c["drug_name"], anchor=False)
            st.html(f'<p style="margin:0;line-height:1.45">{ui.esc(headline(c))}</p>')
        score.html(f'<div style="text-align:right"><div style="font-size:1.6rem;font-weight:600;line-height:1.1">'
                   f'{c["similarity"]:.2f}</div><div class="af-muted" style="font-size:.8rem">similarity</div></div>')

        alike, differ = st.columns(2, gap="medium")
        with alike:
            ui.points("Alike", c["similarities"] or ["Nothing scored as alike"])
        with differ:
            ui.points("Different", c["differences"] or ["Nothing scored as different"])

        ui.excerpt(a.indication_text, "Indication at approval · FDA novel drug approvals list", state.NME_LIST,
                   " · ".join(x for x in [a.atc4_name, str(a.dosage_form or "").lower()] if x), list_breaks=True)
        if c["flags"]:
            with st.container(horizontal=True, gap="small"):
                for flag in c["flags"]:
                    st.badge(flag[:1].upper() + flag[1:], color="orange", icon=":material/warning:")
        with st.expander("Characteristics and their data", icon=":material/dataset:"):
            chars = state.characteristics(fd, analog_id, c)
            ui.characteristics(chars, t.name)
            notes = list(dict.fromkeys(r["note"] for r in chars if r.get("note")))
            st.caption("Similarity = Σ score × weight ÷ Σ weight, over the characteristics both drugs have. "
                       + " ".join(notes) + f" {t.name}'s values: its scenario profile.")
            if st.button("Check this analog's label reads", icon=":material/fact_check:", type="tertiary",
                         key=f"reads-{analog_id}"):
                # Plain keys: st.switch_page drops widget values, so the review page applies them itself
                st.session_state["review_preset"] = {"analog": a["drug_name"], "show": "all"}
                st.switch_page("views/review.py")
        if c["generated_by"].startswith("template ("):  # the model's card wasn't used: say why
            st.caption("Template card: " + c["generated_by"].removeprefix("template (").removesuffix(")"))

        if q.state[analog_id] != "shown":
            return
        with st.container(horizontal=True, gap="small"):
            if st.button("Confirm", type="primary", icon=":material/check:", key=f"confirm-{analog_id}",
                         disabled=not who, help=None if who else "Type your name in the sidebar first."):
                act(lambda: q.confirm(analog_id, who), f"Confirmed {a['drug_name']}")
            with st.popover("Reject", icon=":material/close:", disabled=not who):
                reason = st.selectbox("Reason", list(loop.REJECT_REASONS), format_func=loop.REJECT_REASONS.get,
                                      key=f"reason-{analog_id}")
                note = st.text_input("Note", key=f"note-{analog_id}",
                                     placeholder="Required for 'other'" if reason == "other" else "Optional")
                nxt = q.remaining[0] if q.remaining else None
                if st.button(f"Reject and show #{int(q.scores.loc[nxt, 'rank'])}" if nxt else "Reject",
                             type="primary", key=f"reject-{analog_id}"):
                    if reason == "other" and not note.strip():
                        st.error("Say why in the note when the reason is 'other'.")
                    else:
                        act(lambda: q.reject(analog_id, reason, note, who),
                            f"Rejected {a['drug_name']}" + (f"; #{int(q.scores.loc[nxt, 'rank'])} "
                                                             f"{drug[nxt]} is now shown" if nxt else ""))


def blind_panel(table, summary):
    """The AI's second opinion, as an add-on on its own pale violet ground (the toggle already makes it opt-in): the
    agreement in three figures, the two rankings as a slope chart across the panel, and below it where they differ
    with the AI's reasons. On screen the model is "the AI" and the similarity score "the recommender"."""
    with st.container(border=True, key="second-opinion"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.html('<p class="af-so-title">AI second opinion</p>', width="content")
            st.badge("Preview", color="violet", icon=":material/smart_toy:",
                     help="An early feature: we're still measuring how often it helps.")
        st.html(f'<p class="af-so-meta">{ui.esc(blind.model)} picked its top {summary["n"]} of '
                f"{summary['n_candidates']} candidates from the drug information alone (class, route and form, "
                "indication at approval), without the recommender's scores. You decide on the recommender's list "
                "below; under Details you can add one of the AI's own picks to it.</p>" + ui.so_stats(summary))
        st.altair_chart(ui.rank_chart(table, drug, summary["n"]), width="stretch")   # full width, to be readable
        # The figures and the chart say whether they agree; the rest waits behind one disclosure, so To decide stays
        # near the top of the page (2026-12-11)
        with st.expander(ui.so_details_label(table, summary["n"]), icon=":material/list:"):
            adds = table[table.kind == "model only"]
            if len(adds):
                st.html(f'<div class="af-label">The AI would add ({len(adds)})</div>')
                for r in adds.itertuples(index=False):
                    card, action = st.columns([5, 1.4], vertical_alignment="center")
                    card.html(ui.so_card(r, drug))
                    with action:
                        add_button(r.analog_id)
            st.html(ui.second_opinion(table, drug, summary["n"], add_cards=False))
            if blind.problems:
                st.caption("Dropped from the AI's answer: " + "; ".join(blind.problems))


def add_button(analog_id):
    """An AI pick not shown yet can be added to To decide (loop.add; decisions.md 2026-12-11): the forecaster
    decides, and the recommender's ranking and its replacements don't change. Otherwise, where it is now."""
    where = q.state.get(analog_id)
    if where == "pending":
        if st.button("Add to To decide", key=f"so-add-{analog_id}", icon=":material/add:", width="stretch",
                     disabled=not who,
                     help="Type your name in the sidebar first." if not who else
                          "Shows it with the candidates you're deciding on, to confirm or reject like the others. "
                          "The recommender's ranking doesn't change."):
            act(lambda: q.add(analog_id, by=who), f"Added {drug[analog_id]} to To decide")
    else:
        st.caption({"shown": "In To decide", "confirmed": "Confirmed", "rejected": "Rejected: restore it under "
                    "Rejected"}.get(where, "Not a candidate"))


if compared is not None:  # full width, above the columns: in the left one the chart's legend and reasons were cramped
    blind_panel(*compared)

main, side = st.columns([1.9, 1], gap="large")

with main:
    if q.open:
        st.subheader(f"To decide ({len(q.open)})", anchor=False)
        st.caption(state.read_counts_line(fd, q.open))
        if not who:
            st.info("Type your name in the sidebar to confirm or reject: it's saved with each decision.",
                    icon=":material/badge:")
        for analog_id in q.open:
            candidate(analog_id)
    else:
        st.subheader(f"Confirmed analogs ({len(q.confirmed)})", anchor=False)
        if q.can_stop:
            st.html(f'<p class="af-step-body" style="margin-bottom:.5rem">Nothing left to decide. The uptake curve '
                    f"averages these {len(q.confirmed)}, weighted by similarity. Open one to see its card, or "
                    "restore a rejected candidate to reconsider it.</p>")
        else:
            st.warning(f"Only {len(q.confirmed)} confirmed and no candidates left. Restore a rejected one, or start "
                       "over.", icon=":material/warning:")
        if q.confirmed:
            for analog_id in q.confirmed:
                with st.expander(f"#{int(q.scores.loc[analog_id, 'rank'])} {drug[analog_id]}  ·  "
                                 f"{q.scores.loc[analog_id, 'similarity']:.2f}"):
                    candidate(analog_id)

with side, st.container(key="sticky-side"):
    st.subheader("Analog set", anchor=False)
    st.html(f'<p class="af-step-note" style="margin-top:-.25rem">{len(q.confirmed)} confirmed · {len(q.open)} to '
            f"decide · {len(q.rejected)} rejected · {len(q.remaining)} more in reserve</p>")
    st.progress(min(1.0, len(q.confirmed) / q.top_k),
                text=f"{len(q.confirmed)} of {q.top_k}" + (" · enough to build the curve" if q.can_stop else
                                                           f" · {q.min_confirmed} needed for the curve"))
    with st.container(border=True):
        if q.confirmed:
            for analog_id in q.confirmed:
                left, right = st.columns([3, 1])
                left.html(f'<span style="font-weight:600">{ui.esc(drug[analog_id])}</span> '
                          f'<span class="af-muted">#{int(q.scores.loc[analog_id, "rank"])}</span>')
                right.html(f'<div class="af-num">{q.scores.loc[analog_id, "similarity"]:.2f}</div>')
        else:
            st.caption("Confirmed analogs appear here.")
    if q.can_stop:
        st.page_link("views/curve.py", label="Build the uptake curve", icon=":material/show_chart:")

    if q.rejected:
        st.space("small")
        st.subheader("Rejected", anchor=False)
        log = q.to_frame()
        last = log[log.decision == "rejected"].drop_duplicates("analog_id", keep="last").set_index("analog_id")
        for analog_id in q.rejected:
            with st.container(border=True):
                reason = str(last.loc[analog_id, "reason"]) if analog_id in last.index else ""
                key, _, note = reason.partition(": ")
                st.html(f'<div style="font-weight:600">{ui.esc(drug[analog_id])} '
                        f'<span class="af-muted" style="font-weight:400">#{int(q.scores.loc[analog_id, "rank"])}'
                        f"</span></div>"
                        f'<div class="af-step-note">{ui.esc(loop.REJECT_REASONS.get(key, key))}'
                        f"{': ' + ui.esc(note) if note else ''}</div>")
                if st.button("Restore", icon=":material/undo:", key=f"restore-{analog_id}", type="tertiary",
                             disabled=not who):
                    act(lambda: q.restore(analog_id, who), f"Restored {drug[analog_id]}")

    st.space("small")
    with st.popover("Start over", icon=":material/restart_alt:", type="tertiary"):
        st.write(f"Clears every decision for {t.name} and shows the top {q.top_k} again.")
        if st.button("Clear decisions", type="primary", key="start-over"):
            state.start_over(fd, name)
            st.session_state["finder_flash"] = "Decisions cleared"
            st.rerun()
    st.caption("Each decision is saved to analog_recommendations.csv, so the next session resumes here.",
               help=f"`{state.where(state.log_path(name))}`")
