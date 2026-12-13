"""What the app reads and writes, and the finder session it keeps between reruns.

Data mode (sidebar): "demo" works on a sandbox (demo_evidence.csv, real reads with 5 left waiting, and the
finder's decisions, under data/cache/app_demo/) and never writes the team's files; "live" reads and writes them as
the CLI does. Default: demo while there's no GEMINI_API_KEY, live once there is (demo.py).

Tests point a page at temp files by setting `evidence_path` and `scenario_out` in session state.

Spec: analog_explorer/docs/components/app.md
"""
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

from analog_explorer import io
from analog_explorer.app import demo, drugs
from analog_explorer.finder import curve, embed, filters, loop, rerank, score, summarize
from analog_explorer.finder.target import load_target
from analog_explorer.research import review
from pipeline.common import env

MODES = {"demo": "Demo data", "live": "Team files"}
ROLES = {"forecaster": "Forecaster", "reviewer": "Label reviewer"}


# --- role ---------------------------------------------------------------------------------------------------------

def fixed_role():
    """The role fixed where the app is launched (ANALOG_EXPLORER_ROLE in the environment or .env), or None when it's
    blank: then each user chooses on the sign-in screen. An unknown value falls to `reviewer`, the smaller view.
    ANALOG_FINDER_ROLE, the name before the rename (2026-12-13), is still read when the new one is blank."""
    value = str(env("ANALOG_EXPLORER_ROLE", "") or env("ANALOG_FINDER_ROLE", "") or "").strip().lower()
    if not value:
        return None
    return value if value in ROLES else "reviewer"


def role():
    """Who is using the app (decisions.md 2026-12-09, amends 2026-12-08): the fixed role if one is set, else the one
    chosen on the sign-in screen (views/sign_in.py), else None (not signed in yet). `forecaster` sees every page;
    `reviewer` sees only Review label reads, without the drug being forecast (a label reviewer needs no forecasting
    context). Not access control: the demo asks no password; a login, where who you are decides the role, is the
    real version."""
    return fixed_role() or (st.session_state.get("role") if st.session_state.get("role") in ROLES else None)


# --- data mode and paths ------------------------------------------------------------------------------------------

def default_mode():
    return "live" if env("GEMINI_API_KEY") else "demo"


def mode():
    m = st.session_state.get("data_mode") or default_mode()
    return m if m in MODES else "demo"


# --- drugs: the scenario files (analog_explorer/scenarios/, plus the ones the Drug profile page saved) -------------

def drugs_dir():
    """Where the Drug profile page saves a drug: the demo sandbox (demo.drugs_dir), or analog_explorer/scenarios/ with
    Team files, where the CLI runs it and the team commits it. Tests point it at a temp folder (`drugs_dir`)."""
    if st.session_state.get("drugs_dir"):
        return Path(st.session_state["drugs_dir"])
    return demo.drugs_dir() if mode() == "demo" else io.SCENARIOS_DIR


def _dirs():
    """The folders holding drugs: the team's scenarios first, then drugs_dir() when it's another folder."""
    out, saved = [io.SCENARIOS_DIR], drugs_dir()
    if saved.resolve() != io.SCENARIOS_DIR.resolve():
        out.append(saved)
    return out


def scenarios():
    """Every drug this data mode can open: Torevia and the team's other scenario files, and the drugs saved here."""
    return sorted({p.stem for d in _dirs() if d.is_dir() for p in d.glob("*.yaml")})


def scenario_dir(name):
    """The folder holding <name>.yaml (the team's scenarios win a clash, which drugs.save refuses anyway)."""
    for d in _dirs():
        if (d / f"{name}.yaml").exists():
            return d
    return io.SCENARIOS_DIR


def scenario_path(name):
    return scenario_dir(name) / f"{name}.yaml"


def scenario_spec(name=None):
    """The drug's scenario file as a dict (io.load_scenario, from the folder that holds it)."""
    name = name or scenario()
    return io.load_scenario(name, scenario_dir(name))


def editable(name):
    """True when the page may change or delete the drug in place: the app saved it, in this data mode's folder (so
    Demo data never rewrites or deletes a Team-files drug, and the team's hand-written files are never touched)."""
    try:
        return scenario_dir(name).resolve() == drugs_dir().resolve() and drugs.made_in_app(scenario_spec(name))
    except (OSError, ValueError, yaml.YAMLError):
        return False


deletable = editable  # the same rule: what may be saved over may be deleted


def delete_drug(name):
    """Delete a drug the app saved, with its outputs for this data mode (drugs.delete), and forget its session
    state (decisions, overrides, the AI's ranking), so a drug saved later under the same name starts clean."""
    gone = drugs.delete(drugs_dir(), name, scenarios_out(name))
    for k in [k for k in st.session_state if name in str(k).split("|")]:
        del st.session_state[k]
    if st.session_state.get("scenario_name") == name:
        st.session_state.pop("scenario_name")
    return gone


def drug_label(name):
    """The drug's name for lists (its `name:`), or the file name if the file can't be read."""
    try:
        return str(scenario_spec(name).get("name") or name.title())
    except (OSError, ValueError, yaml.YAMLError):
        return name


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
    return demo.evidence_copy() if mode() == "demo" else real


def scenarios_out(name):
    """The folder holding <scenario>/analog_recommendations.csv etc. for this data mode."""
    if st.session_state.get("scenario_out"):
        return Path(st.session_state["scenario_out"])
    committed = io.load_config(name, scenarios_dir=scenario_dir(name))["paths"]["scenarios_out"]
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
def _finder(name, scenarios_dir, profile_stamp, evidence_dir, stamp):
    cfg = io.load_config(name, scenarios_dir=scenarios_dir)
    target = load_target(name, scenarios_dir)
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
    """The scored candidates for the scenario, rebuilt when the evidence file changes (an approval) or the drug's
    profile does (saved on the Drug profile page)."""
    name = name or scenario()
    ev, profile = evidence_path(), scenario_path(name)
    stamp = ev.stat().st_mtime_ns if ev.exists() else 0
    return _finder(name, str(profile.parent), profile.stat().st_mtime_ns if profile.exists() else 0,
                   str(ev.parent), stamp)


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


# --- the data behind each similarity characteristic (app.md, "Characteristics and their data") ------------------

NME_LIST = ("https://www.fda.gov/drugs/drug-approvals-and-databases/"
            "compilation-cder-new-molecular-entity-nme-drug-and-new-biologic-approvals")
RXCLASS = "https://mor.nlm.nih.gov/RxClass/"
# similarity feature -> (where the analog's value comes from, link); label-read features come from analog_evidence
DATA_SOURCES = {"text": ("FDA's novel drug approvals list (indication at approval)", NME_LIST),
                "atc4": ("NLM RxClass, WHO ATC level 4", RXCLASS),
                "atc3": ("NLM RxClass, WHO ATC level 3", RXCLASS),
                "area": ("NLM RxClass, WHO ATC level 1", RXCLASS)}
READ_FIELDS = {"line_of_therapy": ("line_of_therapy", "line_of_therapy"),          # feature -> (evidence field,
               "dosing_frequency": ("dosing_frequency", "dosing_frequency"),       #   Target attribute)
               "n_competitors": ("n_competitors_at_launch", "n_competitors")}
READ_SOURCE = {"line_of_therapy": "original FDA label", "dosing_frequency": "original FDA label",
               "n_competitors_at_launch": "Drugs@FDA and competitors' labels"}


@st.cache_data(show_spinner=False, max_entries=4)
def _evidence_rows(path, stamp):
    return review.load(path)


def evidence_rows():
    """Every row of the evidence file for this data mode, with its review status (review.load)."""
    path = evidence_path()
    return _evidence_rows(str(path), path.stat().st_mtime_ns if path.exists() else 0) if path.exists() else None


def _read(rows, analog_id, field):
    """What the label reads say about one analog's field: (value, status, detail, quote, url)."""
    if rows is None:
        return "", "none", "not read yet", "", ""
    mine = rows[(rows.analog_id == analog_id) & (rows.field == field)]
    approved = mine[mine.status == "approved"]
    if len(approved):
        from pipeline.common import latest_approved
        r = latest_approved(approved.assign(approved="true")).iloc[-1]
        when = str(r.get("approved_at") or "")[:10]
        detail = f"approved by {r.approved_by or 'unknown'}" + (f" on {when}" if when else "")
        return str(r.value), "approved", detail, str(r.quote or ""), str(r.source_url or "")
    waiting = mine[mine.status == "waiting"]
    if len(waiting):
        r = waiting.iloc[-1]
        return str(r.value), "waiting", "waiting for review", str(r.quote or ""), str(r.source_url or "")
    if len(mine):
        return "", "rejected", "read rejected; not read again yet", "", ""
    return "", "none", "not read yet", "", ""


def characteristics(fd, analog_id, card):
    """One row per weighted similarity characteristic: what the target and this analog have, how it scored, and
    where the analog's value comes from, so the forecaster sees the data while reading the match."""
    t = fd.target
    a = fd.candidates.set_index("analog_id").loc[analog_id]
    rows, out = evidence_rows(), []
    names = {k: summarize._names(v).get(k, k) for k, v in (fd.class_names or {}).items()}
    for f, w in fd.config["weights"].items():
        if not w or f == "order_of_entry":  # order of entry has weight 0 until analogs have it (score.md)
            continue
        scored = card["score_breakdown"].get(f)
        row = {"feature": f, "label": summarize.FEATURE_LABELS.get(f, f), "weight": float(w),
               "score": None if scored is None else scored["score"], "status": "", "quote": "", "url": ""}
        if f in DATA_SOURCES:
            row["source"], row["url"] = DATA_SOURCES[f]
            if f == "text":
                row["target"], row["analog"] = "indication wording", "indication wording (below)"
            else:
                code = getattr(t, f, "")
                row["target"] = names.get(code, code) or "none"
                row["analog"] = "; ".join(summarize._names(a.get(f"{f}_name")).values()) or str(a.get(f) or "none")
            row["detail"] = "pulled by the pipeline: " + ("analogs.csv" if f == "text" else "analog_features.csv")
        else:
            field, attr = READ_FIELDS[f]
            value, status, detail, quote, url = _read(rows, analog_id, field)
            tv = getattr(t, attr, None)
            tv = f"{tv:g}" if isinstance(tv, (int, float)) and tv == tv else ("" if tv is None else str(tv))
            row.update(target=tv, analog=value or "none",
                       status=status, quote=quote, url=url,
                       source=f"Label read from the {READ_SOURCE[field]}", detail=detail)
            if not fd.config["use_evidence"]:
                row["note"] = ("Not counted yet: label reads join the score once an evaluation shows they help "
                               "(use_evidence off).")
            elif status != "approved":
                row["note"] = "Not counted: only approved reads are scored."
        out.append(row)
    return out


def read_counts(analog_ids):
    """How the label reads behind the scored characteristics (line of therapy, dosing, # competitors) stand for
    these analogs: {approved, waiting, rejected, none}, one per analog and field, as the cards show them (`_read`)."""
    rows, out = evidence_rows(), {"approved": 0, "waiting": 0, "rejected": 0, "none": 0}
    for analog_id in analog_ids:
        for field, _ in READ_FIELDS.values():
            out[_read(rows, analog_id, field)[1]] += 1
    return out


def read_counts_line(fd, analog_ids):
    """The sentence above the cards: only approved reads are scored (decisions.md 2026-12-11)."""
    c, n = read_counts(analog_ids), len(analog_ids)
    total = 3 * n
    parts = [f"{c['approved']} of {total} approved"]
    parts += [f"{c[k]} {label}" for k, label in (("waiting", "waiting"), ("rejected", "rejected"), ("none", "not read"))
              if c[k]]
    tail = ("Only approved reads are scored." if fd.config["use_evidence"]
            else "None are scored yet (use_evidence off).")
    return (f"Label reads behind these {n} analog{'s' if n != 1 else ''} (line of therapy, dosing, # competitors): "
            + ", ".join(parts) + f". {tail}")


def card_source(fd):
    """(badge label, help) saying who writes the cards."""
    maker, problem = summarizer(fd)
    setting = f"summaries: {fd.config.get('summaries', 'template')} in scoring.yaml"
    if maker.generator == "template":
        return "Template cards", problem or f"Built from the scores and facts alone ({setting})."
    return (f"Cards by {maker.generator}",
            f"Fact-checked against the scores and facts; the template card if a check fails ({setting}).")


# --- the model's blind ranking (llm_rank.md) -----------------------------------------------------------------------

def rank_llm():
    """The model for the blind ranking: Gemini with a key. Tests put FakeLLM fixtures in `rank_llm_fixtures`."""
    from analog_explorer import llm as llm_module
    fixtures = st.session_state.get("rank_llm_fixtures")
    return llm_module.FakeLLM(fixtures) if fixtures else llm_module.get_llm()


def rank_available():
    """(can run, why not): the ranking needs a real model, never FakeLLM's made-up answer."""
    if st.session_state.get("rank_llm_fixtures") or env("GEMINI_API_KEY"):
        return True, ""
    return False, "Needs GEMINI_API_KEY and GEMINI_MODEL in .env."


# --- the Label Research Agent, run from the review page ------------------------------------------------------------

AGENT_LOCK = threading.Lock()  # one run at a time in this app process: two would read (and pay for) the same items
AGENT_LIMITS = {"analogs": (1, 20, 3), "max_cost": (0.10, 20.0, 1.00)}  # (min, max, default) for the page's inputs


class AgentBusy(RuntimeError):
    """Another session of this app is running the agent."""


def agent_available():
    """(can run, why not). The agent appends to the team's evidence file, so Team files only; it needs a real model
    (never FakeLLM, whose run writes nothing) and the user's name, as a decision does (the log names who started it)."""
    if mode() != "live":
        return False, ("Team files only: the agent adds its reads to the team's evidence file. Demo data shows a "
                       "fixed queue.")
    if not (st.session_state.get("agent_llm") or env("GEMINI_API_KEY")):
        return False, "Needs GEMINI_API_KEY and GEMINI_MODEL in .env."
    if not reviewer():
        return False, "Enter your name in the sidebar first."
    return True, ""


class LiveLog:
    """A file-like `out` for run_agent: each line printed is shown at once through `show(text so far)`."""

    def __init__(self, show):
        self.text, self.show = "", show

    def write(self, s):
        self.text += s
        if s.strip():
            self.show(self.text)
        return len(s)

    def flush(self):
        pass


def agent_fields():
    """The fields the agent can read here: launch dates search SEC filings, which need SEC_USER_AGENT."""
    from analog_explorer.research import queue
    return [f for f in queue.FIELDS if f != "launch_date" or env("SEC_USER_AGENT")]


def agent_argv(scenario, analogs, fields, max_cost):
    """The command line the run is: the same as `python -m analog_explorer.research` with these options."""
    return (["--scenario", scenario, "--limit", str(int(analogs)), "--max-cost", f"{float(max_cost):.2f}"]
            + (["--fields", *fields] if fields else []))


def run_agent(scenario, analogs, fields, max_cost, out):
    """Run the Label Research Agent as the CLI does (research.__main__.main), on the next `analogs` analogs of the
    scenario's work queue, printing its progress to `out` and appending its reads (waiting) to this mode's evidence
    file. Returns (rows, report). Raises AgentBusy if a run is going; a problem the CLI reports with SystemExit
    (an option it refuses, a model with no price for the cap) comes back as ValueError."""
    from analog_explorer import llm as llm_module
    from analog_explorer.research import __main__ as cli
    if not AGENT_LOCK.acquire(blocking=False):
        raise AgentBusy("The agent is already running in another window. Try again when it's done.")
    try:
        llm = st.session_state.get("agent_llm") or llm_module.get_llm()
        if getattr(llm, "name", "") != "fake" and not getattr(llm, "priced", True):
            raise ValueError(f"No price for {llm.name} in analog_explorer/config/llm_prices.yaml, so the cost cap "
                             "can't be kept. Add it there first.")
        print(f"Started by {reviewer()} at {datetime.now():%Y-%m-%d %H:%M}: python -m analog_explorer.research "
              + " ".join(agent_argv(scenario, analogs, fields, max_cost)), file=out)
        try:
            return cli.main(agent_argv(scenario, analogs, fields, max_cost), out=out, llm=llm,
                            evidence_path=evidence_path())
        except SystemExit as e:
            raise ValueError(f"The agent refused these options (exit {e.code}).") from e
    finally:
        AGENT_LOCK.release()


def rank_on(fd):
    """The page toggle's value: llm_rank.enabled in scoring.yaml until the forecaster flips it."""
    return st.session_state.get("llm_rank_on", bool((fd.config.get("llm_rank") or {}).get("enabled", False)))


def blind_ranking(fd, name=None):
    """(BlindRanking or None, problem). Asked once per scored candidate set in a session; the file cache in
    data/cache/llm_rank/ keeps the model from being asked the same question again in a later session."""
    from analog_explorer.finder import llm_rank
    name = name or scenario()
    key = f"blind|{name}|{id(fd.scores)}"
    held = st.session_state.get(key)
    if held is not None:
        return held
    cfg = fd.config.get("llm_rank") or {}
    try:
        out = (llm_rank.rank(fd.target, fd.candidates, rank_llm(), top_n=cfg.get("top_n", 10), evidence=fd.evidence,
                             use_evidence=fd.config["use_evidence"], cache_dir=fd.config["paths"]["cache"],
                             scenario=name), "")
    except llm_rank.RankError as e:
        out = (None, f"The AI's ranking isn't available: {e}.")
    st.session_state[key] = out
    return out


def forget_blind():
    """Drop the session's blind rankings (the toggle turned off), so turning it on again asks afresh (the file
    cache still answers a question already asked)."""
    for k in [k for k in st.session_state if str(k).startswith("blind|")]:
        del st.session_state[k]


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
            found = dict(scenario_spec(name).get("weight_overrides") or {})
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


# --- typical-drug curve and the memo ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def _typical(processed_dir, route_group, stamp):
    return curve.typical_curve(io.load_tables(processed_dir, ["analog_features", "launch_curves"]), route_group)


def typical(fd):
    """The typical-drug curve for the target's route group (finder/curve.py typical_curve)."""
    processed = Path(fd.config["paths"]["processed"])
    lc = processed / "launch_curves.csv"
    return _typical(str(processed), fd.target.route_group, lc.stat().st_mtime_ns if lc.exists() else 0)


def memo_inputs(fd, q, w, u, upper):
    """Everything memo.build_pdf needs, from the finder session and the built curve."""
    from datetime import date

    from analog_explorer import memo
    t = fd.target
    c = fd.candidates.set_index("analog_id")
    s = fd.scores.set_index("analog_id")
    cls = fd.class_names.get(t.atc4, "")
    comp = "" if t.n_competitors is None else (f"{int(t.n_competitors)}" + (" (estimate)" if t.is_estimate else ""))
    profile = [("Indication", t.indication_text), ("Patients", t.extra.get("target_patient_definition", "")),
               ("Class (ATC 4)", cls if str(cls).startswith(t.atc4) else f"{t.atc4} {cls}".strip()), ("Route, form", f"{t.route_group}, {t.dosage_form.lower()}"),
               ("Line of therapy", t.line_of_therapy), ("Dosing", t.dosing_frequency),
               ("Competitors at launch", comp), ("Order of entry", t.order_of_entry or ""),
               ("Launch", t.extra.get("launch_date", ""))]
    conf = pd.DataFrame([{"drug_name": c.drug_name[a], "rank": int(s["rank"][a]), "similarity": float(s.similarity[a]),
                          "weight": float(w.set_index("analog_id").weight[a]), "launch": fd.launch.get(a, ""),
                          "alike": card(fd, a).get("similarities", [])} for a in q.confirmed])
    log = q.to_frame()
    last = log[log.decision == "rejected"].drop_duplicates("analog_id", keep="last").set_index("analog_id")
    rej = []
    for a in q.rejected:
        key, _, note = str(last.reason.get(a, "")).partition(": ")
        rej.append({"drug_name": c.drug_name[a], "rank": int(s["rank"][a]),
                    "reason": loop.REJECT_REASONS.get(key, key) + (f": {note}" if note else "")})
    ev = []
    for a in q.confirmed:
        if a not in fd.evidence.index:
            continue
        for f, label in review.FIELD_LABELS.items():
            v = fd.evidence.loc[a].get(f)
            if pd.notna(v) and str(v) != "":
                ev.append((c.drug_name[a], label, str(v), str(fd.evidence.loc[a].get(f"{f}_quote") or ""),
                           review.link(fd.evidence.loc[a].get(f"{f}_url")) or ""))
    lc = fd.tables["launch_curves"]
    lines = lc[lc.analog_id.isin(q.confirmed) & ~lc.provisional.astype(bool) & lc.q_since_launch.between(0, 20)
               & lc.share_of_peak.notna()].assign(drug_name=lambda d: d.analog_id.map(c.drug_name))
    return memo.MemoInputs(
        drug=t.name, scenario=scenario(), profile=[(k, str(v)) for k, v in profile], confirmed=conf,
        rejected=pd.DataFrame(rej, columns=["drug_name", "rank", "reason"]), curve=u, typical=typical(fd),
        lines=lines[["drug_name", "q_since_launch", "share_of_peak"]], evidence=ev, caveats=curve.caveats(bool(fd.config["use_evidence"])),
        prepared_by=reviewer(), prepared_on=date.today().isoformat(), data_label=MODES[mode()],
        use_evidence=bool(fd.config["use_evidence"]),
        upper_bound=[c.drug_name[a] for a in q.confirmed if a in upper])
