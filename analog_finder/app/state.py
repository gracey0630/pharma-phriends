"""What the app reads and writes, and the finder session it keeps between reruns.

Data mode (sidebar): "demo" works on a sandbox (the real evidence plus sample agent reads, and the finder's
decisions, under data/cache/app_demo/) and never writes the team's files; "live" reads and writes them as the CLI
does. Default: demo while there's no GEMINI_API_KEY, live once there is (demo.py).

Tests point a page at temp files by setting `evidence_path` and `scenario_out` in session state.

Spec: analog_finder/docs/components/app.md
"""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import streamlit as st

from analog_finder import io
from analog_finder.app import demo
from analog_finder.finder import curve, embed, filters, loop, rerank, score, summarize
from analog_finder.finder.target import load_target
from analog_finder.research import review
from pipeline.common import env

MODES = {"demo": "Demo data", "live": "Team files"}


# --- data mode and paths ------------------------------------------------------------------------------------------

def default_mode():
    return "live" if env("GEMINI_API_KEY") else "demo"


def mode():
    m = st.session_state.get("data_mode") or default_mode()
    return m if m in MODES else "demo"


def scenarios():
    return sorted(p.stem for p in io.SCENARIOS_DIR.glob("*.yaml"))


def scenario():
    names = scenarios()
    chosen = st.session_state.get("scenario_name")
    return chosen if chosen in names else ("torevia" if "torevia" in names else names[0])


def reviewer():
    return str(st.session_state.get("reviewer") or "").strip()


def evidence_path():
    if st.session_state.get("evidence_path"):
        return Path(st.session_state["evidence_path"])
    real = review.evidence_path()
    return demo.evidence_copy(real) if mode() == "demo" else real


def scenarios_out(name):
    """The folder holding <scenario>/analog_recommendations.csv etc. for this data mode."""
    if st.session_state.get("scenario_out"):
        return Path(st.session_state["scenario_out"])
    committed = io.load_config(name)["paths"]["scenarios_out"]
    return demo.scenarios_dir(committed, name) if mode() == "demo" else committed


def where(path):
    """A path as the team would say it: relative to the repo root when it's inside it."""
    from pipeline.common import ROOT
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


# --- the finder, through scoring (cached) -----------------------------------------------------------------------

@dataclass
class Finder:
    config: dict
    target: object
    tables: dict
    candidates: pd.DataFrame
    evidence: pd.DataFrame
    scores: pd.DataFrame
    launch: dict        # analog_id -> launch quarter (first Medicaid quarter, or the approved launch date)
    class_names: dict   # ATC code -> name, to name the target's classes on the cards


@st.cache_resource(show_spinner="Scoring the candidates...", max_entries=8)
def _finder(name, evidence_dir, stamp):
    cfg = io.load_config(name)
    target = load_target(name)
    tables = io.load_tables(cfg["paths"]["processed"])
    cands = filters.candidates(tables, target, cfg["filters"], top_k=cfg["top_k"])
    evidence = io.load_approved_evidence(evidence_dir)
    emb = embed.embed(cands, evidence, target, tables["analog_features"],
                      embed.get_embedder(cfg["embedder"], cfg), embed.EmbeddingCache(cfg["paths"]["cache"]),
                      use_evidence=cfg["use_evidence"])
    scores = rerank.rerank(score.score(cands, emb, evidence, target, cfg["weights"],
                                       use_evidence=cfg["use_evidence"]), target, cands)
    launch = tables["analog_features"].set_index("analog_id").launch_quarter.dropna().astype(str).to_dict()
    return Finder(cfg, target, tables, cands, evidence, scores, launch, embed.class_names(tables["analog_features"]))


def finder(name=None):
    """The scored candidates for the scenario, rebuilt when the evidence file changes (an approval)."""
    name = name or scenario()
    ev = evidence_path()
    stamp = ev.stat().st_mtime_ns if ev.exists() else 0
    return _finder(name, str(ev.parent), stamp)


# --- summary cards ------------------------------------------------------------------------------------------------

@st.cache_resource(show_spinner=False)
def _summarizer(setting, cache_dir, name):
    """(Summarizer, problem): step 13's card maker with the config's `summaries` setting, as the CLI uses it. A
    setting that can't run (gemini without a key) falls back to template cards, with the reason as the problem."""
    try:
        return summarize.Summarizer(setting, cache_dir=cache_dir, scenario=name), ""
    except summarize.SummaryError as e:
        return summarize.Summarizer("template"), f"{e}. Showing template cards."


def summarizer(fd):
    return _summarizer(fd.config.get("summaries", "template"), str(fd.config["paths"]["cache"]), scenario())


def card(fd, analog_id):
    """The candidate's summary card (finder/summarize.py), made once per session for the same facts: a changed
    score or approved value makes a new one, and a model is never asked twice for the same card."""
    maker, _ = summarizer(fd)
    row = {"analog_id": analog_id, **fd.scores.set_index("analog_id").loc[analog_id].to_dict()}
    cand = {"analog_id": analog_id, **fd.candidates.set_index("analog_id").loc[analog_id].to_dict()}
    args = (row, cand, fd.target, fd.config["weights"], fd.evidence, fd.config["use_evidence"], fd.class_names)
    key = summarize.cache_key(summarize.facts(*args), maker.generator)
    cards = st.session_state.setdefault("cards", {})
    if key not in cards:
        cards[key] = maker.card(*args)
    return cards[key]


def card_source(fd):
    """(badge label, help) saying who writes the cards."""
    maker, problem = summarizer(fd)
    setting = f"summaries: {fd.config.get('summaries', 'template')} in scoring.yaml"
    if maker.generator == "template":
        return "Template cards", problem or f"Built from the scores and facts alone ({setting})."
    return (f"Cards by {maker.generator}",
            f"Fact-checked against the scores and facts; the template card if a check fails ({setting}).")


# --- the confirm loop (D3) ----------------------------------------------------------------------------------------

def _queue_key(name):
    return f"queue|{mode()}|{name}|{scenarios_out(name)}"


def log_path(name):
    return scenarios_out(name) / name / "analog_recommendations.csv"


def queue(fd, name=None):
    """The scenario's CandidateQueue, kept in session state; on first use resumed from the saved decision log (as
    the CLI's --resume), or started fresh when there is none or it names analogs that aren't candidates now."""
    name = name or scenario()
    key = _queue_key(name)
    held = st.session_state.get(key)
    if held is not None and held[1] is fd.scores:
        return held[0]
    path, q = log_path(name), None
    if path.exists():
        saved = pd.read_csv(path, dtype={"reason": str, "decided_by": str, "decided_at": str})
        try:
            q = loop.CandidateQueue.from_log(fd.scores, name, saved, top_k=fd.config["top_k"])
        except (loop.LoopError, KeyError) as e:
            st.session_state["queue_notice"] = f"The saved decisions couldn't be replayed ({e}); started again."
    if q is None:
        q = loop.CandidateQueue(fd.scores, name, top_k=fd.config["top_k"])
    st.session_state[key] = (q, fd.scores)
    return q


def save_queue(q, name=None):
    name = name or scenario()
    io.write_scenario_outputs(name, {"analog_recommendations": q.to_frame()}, scenarios_out(name))


def start_over(fd, name=None):
    """Drop every decision for the scenario: a fresh queue with the top k shown, saved over the old log."""
    name = name or scenario()
    q = loop.CandidateQueue(fd.scores, name, top_k=fd.config["top_k"])
    st.session_state[_queue_key(name)] = (q, fd.scores)
    st.session_state.pop(f"overrides|{mode()}|{name}", None)
    save_queue(q, name)
    return q


# --- weights and the curve (D5) -----------------------------------------------------------------------------------

def overrides(name, confirmed):
    """The forecaster's weight overrides {analog_id: {weight, reason}}: kept in session state; on first use read
    from the saved analog_weights.csv when it covers the same analogs, else from the scenario file."""
    key = f"overrides|{mode()}|{name}"
    if key not in st.session_state:
        found = {}
        path = scenarios_out(name) / name / "analog_weights.csv"
        if path.exists():
            w = pd.read_csv(path, dtype={"override_reason": str}, keep_default_na=False)
            if sorted(w.analog_id) == sorted(confirmed):
                for r in w.itertuples(index=False):
                    if str(r.override_weight).strip() != "":
                        found[r.analog_id] = {"weight": float(r.override_weight), "reason": r.override_reason}
        else:
            found = dict(io.load_scenario(name).get("weight_overrides") or {})
        st.session_state[key] = found
    return st.session_state[key]


def set_overrides(name, value):
    st.session_state[f"overrides|{mode()}|{name}"] = value


def build_curve(fd, confirmed, overrides_):
    """(weights, uptake curve, Bass table, analogs whose peak isn't confirmed). Raises curve.CurveError."""
    w = curve.weights(confirmed, fd.scores, {a: o for a, o in overrides_.items() if a in confirmed})
    upper = set(fd.candidates.analog_id[fd.candidates.peak_not_confirmed])
    u = curve.uptake_curve(w, fd.tables["launch_curves"], upper)
    b = curve.bass_table(w, fd.tables["bass_fits"], fd.candidates)
    return w, u, b, upper


def save_curve(name, w, u):
    """Write analog_weights.csv and uptake_curve.csv, only when they changed (so a page view doesn't touch files)."""
    folder = scenarios_out(name) / name
    changed = {}
    for key, df in (("analog_weights", w), ("uptake_curve", u)):
        path = folder / f"{key}.csv"
        if not path.exists() or path.read_text() != df.to_csv(index=False):
            changed[key] = df
    if changed:
        io.write_scenario_outputs(name, changed, scenarios_out(name))
    return folder
