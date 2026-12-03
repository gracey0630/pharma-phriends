"""Find analogs (step 14): the confirm loop (D3) in the browser, with a summary card per candidate (step 13).

The top k candidates are shown; the forecaster confirms or rejects each, and a rejection brings in the next-ranked
candidate. Decisions are saved to analog_recommendations.csv after each one, so a session resumes where it stopped.
The loop logic is finder/loop.py and the cards finder/summarize.py, unchanged; this page shows them.

Spec: analog_finder/docs/components/app.md
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:  # streamlit puts only the app folder on the path
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from analog_finder.app import state, ui  # noqa: E402
from analog_finder.finder import llm_rank, loop, summarize  # noqa: E402
from analog_finder.research import review  # noqa: E402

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
        st.badge("Demo data", icon=":material/science:", color="violet",
                 help="Decisions go to a sandbox copy; the team's files aren't changed.")
    label, why = state.card_source(fd)
    st.badge(label, icon=":material/description:", color="gray", help=why)
    st.badge(f"{len(fd.candidates)} usable {t.route_group} analogs", icon=":material/filter_alt:", color="gray",
             help="After the hard filters (D1, D2): usable in the checks.md funnel and in the target's route group.")

can_rank, why_not = state.rank_available()
st.toggle("Show the model's blind ranking", key="llm_rank_on", disabled=not can_rank, on_change=state.forget_blind,
          **({} if "llm_rank_on" in st.session_state else {"value": state.rank_on(fd)}),
          help=why_not or "A second opinion: the model ranks the candidates from their drug information alone, "
                          "without the scores, and its picks are shown next to the score's. The score's ranking is "
                          "the one you decide on.")
blind, compared = None, None
if can_rank and st.session_state.get("llm_rank_on"):
    with st.spinner("Asking the model for its ranking..."):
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
    """The card's headline without the rank, name and similarity the card already shows above it."""
    text = c["headline"].removeprefix(f"#{c['rank']} {c['drug_name']}, similarity {c['similarity']:.2f}: ")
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
                meta.append(f"model #{model_rank[analog_id]}" if analog_id in model_rank
                            else f"not in the model's top {blind.top_n}")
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

        ui.excerpt(a.indication_text, "Indication at approval", None,
                   " · ".join(x for x in [a.atc4_name, str(a.dosage_form or "").lower()] if x), list_breaks=True)
        if c["flags"]:
            with st.container(horizontal=True, gap="small"):
                for flag in c["flags"]:
                    st.badge(flag[:1].upper() + flag[1:], color="orange", icon=":material/warning:")
        with st.expander("Score breakdown", icon=":material/tune:"):
            ui.score_bars(c["score_breakdown"], summarize.FEATURE_LABELS,
                          [f for f, w in fd.config["weights"].items() if w and f not in c["score_breakdown"]])
            st.caption("Similarity = Σ weight × score ÷ Σ weight, over the features both drugs have. Label reads "
                       "count only when `use_evidence` is on (off for now).")
            for s in c["sources"]:
                value = fd.evidence.loc[analog_id, s["field"]] if analog_id in fd.evidence.index else ""
                ui.excerpt(s["quote"], f"{review.FIELD_LABELS.get(s['field'], s['field'])}: {value}", s["url"])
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
    """The model's blind top n next to the score's ranks, with how far they agree (computed by code)."""
    rho = "n/a" if summary["spearman"] is None else f"{summary['spearman']:+.2f}"
    with st.expander(f"Model's blind ranking: {summary['overlap_top_k']} of the top {summary['top_k']} agree",
                     icon=":material/smart_toy:", expanded=True):
        st.caption(f"{blind.model} saw each candidate's drug information (class, route and form, indication at "
                   "approval) and not the scores, and picked its top "
                   f"{summary['n']} of {summary['n_candidates']}. It's a second opinion: the list you decide on "
                   "below is the score's.")
        a, b, c = st.columns(3)
        a.metric(f"In both top {summary['top_k']}", f"{summary['overlap_top_k']} of {summary['top_k']}")
        b.metric(f"In both top {summary['n']}", f"{summary['overlap_top_n']} of {summary['n']}")
        c.metric("Rank correlation", rho, help="Spearman, over the model's picks: its rank vs. the score's rank. "
                 "+1 = same order, 0 = unrelated.")
        view = table.assign(drug=table.analog_id.map(drug))[
            ["model_rank", "score_rank", "drug", "similarity", "where", "reason"]]
        st.dataframe(view, hide_index=True, width="stretch", column_config={
            "model_rank": st.column_config.NumberColumn("Model", format="#%d"),
            "score_rank": st.column_config.NumberColumn("Score", format="#%d"),
            "drug": "Analog", "similarity": st.column_config.NumberColumn("Similarity", format="%.2f"),
            "where": "In top lists", "reason": st.column_config.TextColumn("Model's reason", width="large")})
        if blind.problems:
            st.caption("Dropped from the model's answer: " + "; ".join(blind.problems))


main, side = st.columns([1.9, 1], gap="large")

with main:
    if compared is not None:
        blind_panel(*compared)
    if q.open:
        st.subheader(f"To decide ({len(q.open)})", anchor=False)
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
