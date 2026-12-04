"""The model's blind ranking: a second opinion shown next to the score's ranking, never instead of it (D4, amended
2026-12-03).

The model gets the target and every candidate as plain drug information (name, class, route and form, indication at
approval; line of therapy, dosing and # competitors only when `use_evidence` is on, as for the score), in analog_id
order, with no similarity, score or rank. It returns its own top n with a short reason for each. Code then
compares the two rankings (compare): which picks both make, how far apart the ranks are, and what each side leaves
out. The confirm loop, weights and curve use the score's ranking only.

Off by default (`llm_rank.enabled` in scoring.yaml); `--llm-rank` in the CLI and a toggle on the app's Find analogs
page turn it on. It needs GEMINI_API_KEY: without one it's an error, never a made-up ranking.

Spec: analog_finder/docs/components/llm_rank.md
"""
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from analog_finder.finder.embed import indication_statement
from analog_finder.finder.summarize import _names

SCHEMA = {
    "title": "blind_ranking", "type": "object", "required": ["ranking"],
    "properties": {"ranking": {"type": "array", "items": {
        "type": "object", "required": ["analog_id", "reason"],
        "properties": {"analog_id": {"type": "string"}, "reason": {"type": "string"}}}}},
}
PROMPT = """You help a pharmaceutical forecaster pick analogs: past US drug launches whose uptake (how fast
prescriptions grew after launch) is a good guide to a new drug's uptake. Below are the new drug and {n_cands} candidate
past launches, listed by ID (the order means nothing).

Pick the {top_n} best analogs, best first. Judge how comparable each launch is from the information given: the
disease and patients, the treatment setting, the drug class, route and form{evidence_note}. Do not use anything you
know about how a candidate's launch went (sales, uptake, market share): that is what the forecast is for.

For each pick give its ID exactly as written and one short reason (at most 25 words).

NEW DRUG:
{target}

CANDIDATES:
{candidates}
"""


class RankError(ValueError):
    """The blind ranking can't run (no API key) or the model's answer can't be used."""


@dataclass
class BlindRanking:
    """The model's top n. picks: [{analog_id, model_rank, reason}] best first. problems: IDs the model gave that
    aren't candidates, or repeated, which were dropped."""
    picks: list
    model: str
    top_n: int
    n_candidates: int
    made_at: str = ""
    problems: list = field(default_factory=list)

    def to_dict(self):
        return dict(self.__dict__)


# --- what the model sees --------------------------------------------------------------------------------------

def _value(v):
    return "" if v is None or v != v or str(v).strip() in ("", "nan") else str(v).strip()


def target_text(target, use_evidence=False):
    lines = [f"Name: {target.name}", f"Indication: {indication_statement(target.indication_text)}",
             f"Class (ATC 4): {target.atc4}", f"Route and form: {target.route_group}, {target.dosage_form.lower()}"]
    if use_evidence:
        for label, v in [("Line of therapy", target.line_of_therapy), ("Dosing", target.dosing_frequency),
                         ("Branded competitors at launch", "" if target.n_competitors is None
                          else f"{target.n_competitors:g}")]:
            if _value(v):
                lines.append(f"{label}: {v}")
    return "\n".join(lines)


def candidate_text(cand, evidence=None, use_evidence=False):
    """One candidate as the model sees it: no score, no rank."""
    c = dict(cand)
    classes = "; ".join(f"{k} {v}" for k, v in _names(c.get("atc4_name")).items()) or _value(c.get("atc4")) or "unknown"
    lines = [f"ID: {c['analog_id']}", f"Name: {c.get('drug_name', '')}", f"Class (ATC 4): {classes}",
             f"Route and form: {c.get('route_group', '')}, {_value(c.get('dosage_form')).lower()}",
             f"Indication at approval: {indication_statement(_value(c.get('indication_text')))}"]
    if use_evidence and evidence is not None and c["analog_id"] in getattr(evidence, "index", []):
        row = evidence.loc[c["analog_id"]]
        for label, f in [("Line of therapy", "line_of_therapy"), ("Dosing", "dosing_frequency"),
                         ("Branded competitors at launch", "n_competitors_at_launch")]:
            if _value(row.get(f)):
                lines.append(f"{label}: {_value(row.get(f))}")
    return "\n".join(lines)


def prompt(target, cands, top_n, evidence=None, use_evidence=False):
    """The full prompt. Candidates go in analog_id order (the candidate table's order), never the score's."""
    rows = cands.sort_values("analog_id").to_dict("records")
    return PROMPT.format(
        n_cands=len(rows), top_n=min(top_n, len(rows)),
        evidence_note=", and line of therapy, dosing and competition where given" if use_evidence else "",
        target=target_text(target, use_evidence),
        candidates="\n\n".join(candidate_text(r, evidence, use_evidence) for r in rows))


def cache_key(text, model):
    return hashlib.sha1("\x1f".join([model, json.dumps(SCHEMA, sort_keys=True), text]).encode()).hexdigest()[:12]


# --- the call ---------------------------------------------------------------------------------------------------

def _clean(answer, ids, top_n):
    """Keep the first mention of each real candidate ID, up to top_n; list what was dropped."""
    picks, problems, seen = [], [], set()
    for item in answer.get("ranking") or []:
        a = str(item.get("analog_id", "")).strip()
        if a not in ids:
            problems.append(f"{a or '(blank)'}: not a candidate")
        elif a in seen:
            problems.append(f"{a}: listed twice")
        elif len(picks) < top_n:
            seen.add(a)
            picks.append({"analog_id": a, "model_rank": len(picks) + 1, "reason": str(item.get("reason", "")).strip()})
    return picks, problems


def rank(target, cands, llm=None, top_n=10, evidence=None, use_evidence=False, cache_dir=None, scenario=""):
    """The model's blind top n (BlindRanking). Cached by model, prompt and candidates, so the same question is never
    asked twice. Raises RankError without an API key, or when the answer names no candidate."""
    if llm is None:
        from analog_finder import llm as llm_module
        llm = llm_module.get_llm()
    name = getattr(llm, "name", "model")
    if name == "fake" and not getattr(llm, "fixtures", None):
        raise RankError("the model's ranking needs GEMINI_API_KEY and GEMINI_MODEL in .env")
    text = prompt(target, cands, top_n, evidence, use_evidence)
    path = None
    if cache_dir and name != "fake":  # FakeLLM answers (tests) never go in the cache
        path = Path(cache_dir) / "llm_rank" / (scenario or "default") / f"{cache_key(text, name)}.json"
        if path.exists():
            return BlindRanking(**json.loads(path.read_text()))
    try:
        answer = llm.generate_json(text, SCHEMA)
    except Exception as e:
        raise RankError(f"the model call failed ({type(e).__name__}: {e})") from e
    picks, problems = _clean(answer, set(cands.analog_id), top_n)
    if not picks:
        raise RankError("the model's answer named no candidate" + (f" ({'; '.join(problems[:3])})" if problems else ""))
    out = BlindRanking(picks, name, top_n, len(cands), datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       problems)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out.to_dict(), ensure_ascii=False, indent=1))
    return out


# --- the comparison (code, not the model) -----------------------------------------------------------------------

MOVE = 3  # in both top lists but this many places apart or more: a difference worth looking at
KINDS = ("moved down", "moved up", "model only", "score only", "agrees")  # the display order of the differences


def kind(where, model_rank, score_rank):
    """How the two rankings differ on one analog: model only / score only (in one top-n list), moved up / moved
    down (in both, the model ranks it >= MOVE places higher / lower than the score), else agrees."""
    if where != "both":
        return where
    d = int(score_rank) - int(model_rank)
    return "moved up" if d >= MOVE else "moved down" if d <= -MOVE else "agrees"


def compare(scores, ranking, top_k=5):
    """The two rankings side by side.

    Returns (table, summary). table: one row per analog the model picked or the score put in its top n, with
    analog_id, score_rank, similarity, model_rank (blank = not in the model's top n), reason, `where`
    (both / model only / score only) and `kind` (see kind()). summary: n (the model's top n), top_k, overlap_top_k
    and overlap_top_n (analogs in both top lists), spearman (the model's picks: model rank vs score rank; blank
    under 3 picks), median_score_rank of the model's picks, and n_differences (rows that don't agree)."""
    s = scores.set_index("analog_id")
    n = ranking.top_n
    model = pd.DataFrame(ranking.picks, columns=["analog_id", "model_rank", "reason"])
    score_top = scores.nsmallest(n, "rank").analog_id.tolist()
    ids = list(dict.fromkeys(model.analog_id.tolist() + score_top))
    table = pd.DataFrame({"analog_id": ids})
    table["score_rank"] = table.analog_id.map(s["rank"]).astype(int)
    table["similarity"] = table.analog_id.map(s.similarity)
    table = table.merge(model, on="analog_id", how="left")
    table["model_rank"] = table.model_rank.astype("Int64")
    table["reason"] = table.reason.fillna("")
    in_model, in_score = table.model_rank.notna(), table.analog_id.isin(score_top)
    table["where"] = [("both" if m and t else "model only" if m else "score only") for m, t in zip(in_model, in_score)]
    table["kind"] = [kind(w, m, s) for w, m, s in zip(table["where"], table.model_rank, table.score_rank)]
    table = table.sort_values(["model_rank", "score_rank"], na_position="last").reset_index(drop=True)

    picks = table[table.model_rank.notna()]
    k = min(top_k, n)
    model_k = set(model.analog_id[model.model_rank <= k])
    spearman = (picks.model_rank.astype(float).corr(picks.score_rank.astype(float), method="spearman")
                if len(picks) >= 3 else float("nan"))
    summary = {"n": n, "top_k": k, "overlap_top_k": len(model_k & set(score_top[:k])),
               "overlap_top_n": int((table["where"] == "both").sum()),
               "spearman": None if spearman != spearman else round(float(spearman), 2),
               "median_score_rank": float(picks.score_rank.median()) if len(picks) else None,
               "n_differences": int((table.kind != "agrees").sum()),
               "model": ranking.model, "n_candidates": ranking.n_candidates}
    return table, summary
