"""The Label Research Agent's readers: one per evidence field, each returning evidence rows (approved=false) for a
person to review, or a reason it wrote nothing.

  label fields (line_of_therapy, dosing_frequency)  ORIG label PDF, one model call per label
  launch_date                                       SEC EDGAR full-text search, or a page a person names
  n_competitors_at_launch                           2 searches + the model propose, Drugs@FDA and labels confirm

Every fetch goes through the approved-source gate (sources.py). Rows are only ever appended (append_rows).

Spec: analog_explorer/docs/components/extract.md
"""
import csv
import hashlib
import json
import io as _io
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote as urlquote

import pandas as pd

from analog_explorer.finder.score import doses_per_week, line_cross_check
from analog_explorer.finder.target import LINE_CATEGORIES
from analog_explorer.llm import LLMError, QuotaExhausted, SearchResult
from analog_explorer.research import verify
from pipeline.build import EVIDENCE_COLS
from pipeline.labels import orig_label_url

NEW_COLS = ["quote_check", "approved_at", "notes"]  # Shared contracts (evidence row); blank for older rows
LABEL_CHARS = 40_000  # Highlights, Indications, Dosage and Administration sit at the start of a label
LAUNCH_WORDS = re.compile(r"launch|commercial(?:ly)? availab|now available|commenc|introduc|began (?:selling|shipping)|"
                          r"first (?:prescriptions?|sales)|promotion", re.I)
FORECAST_MARK = "forecast"
EDGAR_SEARCH = "https://efts.sec.gov/LATEST/search-index"
DAF_OVERVIEW = "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={}"


@dataclass
class Analog:
    """What the readers need to know about one analog."""
    analog_id: str
    brand: str
    orig_application: str       # e.g. NDA200603
    indication: str
    approval_date: str          # YYYY-MM-DD
    launch_point: str           # YYYY-MM-DD: approved launch date, else the first day of the launch quarter


@dataclass
class Result:
    rows: list = field(default_factory=list)       # evidence rows (dicts) to append
    skipped: list = field(default_factory=list)    # (field, reason, detail) for the run report
    log: list = field(default_factory=list)        # competitors: one dict per name proposed (COMPETITOR_LOG_COLS)
    searches: list = field(default_factory=list)   # competitors: search queries and links, never fetched


def _row(analog_id, fld, value, quote, url, source_type, llm, quote_check, notes=""):
    return {"analog_id": analog_id, "field": fld, "value": str(value), "quote": quote, "source_url": url,
            "source_type": source_type, "extracted_by": f"agent:{llm.name}", "extracted_at": date.today().isoformat(),
            "approved": "false", "approved_by": "", "quote_check": quote_check, "approved_at": "", "notes": notes}


def _appl_digits(appl):
    """The first application's number: 'NDA207103; NDA212436' -> '207103' (not the two run together)."""
    m = re.search(r"\d+", str(appl))
    return m.group(0) if m else ""


# --- label fields ---------------------------------------------------------------------------------------------

LABEL_SCHEMA = {
    "title": "label_read", "type": "object",
    "required": ["line_of_therapy", "line_of_therapy_quote", "dosing_frequency", "dosing_frequency_quote"],
    "properties": {
        "line_of_therapy": {"type": "string", "enum": list(LINE_CATEGORIES)},
        "line_of_therapy_quote": {"type": "string"},
        "dosing_frequency": {"type": "string"},
        "dosing_frequency_quote": {"type": "string"},
    },
}

LABEL_PROMPT = """You are reading the ORIGINAL FDA approval label of {brand}. Fill two fields from the label text below.

1. line_of_therapy, from section 1 (INDICATIONS AND USAGE), about the first indication only. One of:
   - "first": the label limits use to patients not previously treated (e.g. "initial therapy", "previously untreated")
   - "later": the label requires prior therapy (e.g. "after failure of", "who have received at least one prior")
   - "any": the label sets no requirement about prior therapy (e.g. "treatment of schizophrenia in adults")
   - "not stated": you can't tell from the label
   Being a "candidate for systemic therapy" is not a prior-therapy requirement.
2. dosing_frequency, from section 2 (DOSAGE AND ADMINISTRATION): how often the maintenance dose is taken, short, in
   this style: "once daily", "twice daily (after 5-day titration)", "every 4 weeks (loading doses at weeks 0 and 2)".

For each field also give the quote it rests on: one sentence or clause copied EXACTLY, word for word, from the label
text below. Don't paraphrase, shorten or fix it.
{retry}
LABEL TEXT:
{text}"""


def read_label(analog, gate, llm, fields=("line_of_therapy", "dosing_frequency")):
    """Rows for the label fields asked for, from the analog's ORIG label."""
    res = Result()
    url = orig_label_url(_appl_digits(analog.orig_application))
    if not url:
        res.skipped += [(f, "no ORIG label in Drugs@FDA", analog.orig_application) for f in fields]
        return res
    try:
        page = gate.fetch(url, "line_of_therapy", analog_id=analog.analog_id)
    except Exception as e:  # refused by the gate, or a network error: report and move on
        res.skipped += [(f, "label not fetched", str(e)) for f in fields]
        return res
    text = verify.page_text(page.path)

    answer, retry = None, ""
    for _attempt in range(2):
        answer = llm.generate_json(LABEL_PROMPT.format(brand=analog.brand, retry=retry, text=text[:LABEL_CHARS]),
                                   LABEL_SCHEMA, thinking="low")
        checks = {f: verify.quote_check(answer[f"{f}_quote"], text) for f in fields}
        bad = [f for f in fields if checks[f][0] != "verbatim"]
        if not bad:
            break
        retry = ("\nYour previous quotes for " + ", ".join(bad) + " were not found word for word in the label. "
                 "Copy each quote exactly as it appears.\n")

    for f in fields:
        value, quote = str(answer[f]).strip(), str(answer[f"{f}_quote"]).strip()
        if not value:
            res.skipped.append((f, "model gave no value", ""))
            continue
        status, note = checks[f]
        notes = [note] if note else []
        if f == "line_of_therapy":
            if value not in LINE_CATEGORIES:
                res.skipped.append((f, f"not a category: {value!r}", ""))
                continue
            other = line_cross_check(value, quote)
            if other:
                notes.append(f"keywords in the quote read as {other}")
        if f == "dosing_frequency" and doses_per_week(value) is None:
            notes.append("frequency not machine-readable")
        res.rows.append(_row(analog.analog_id, f, value, quote, url, "ORIG label", llm, status, "; ".join(notes)))
    return res


# --- launch date ----------------------------------------------------------------------------------------------

LAUNCH_SCHEMA = {
    "title": "launch_date", "type": "object", "required": ["status", "date", "quote", "passage"],
    "properties": {
        "status": {"type": "string", "enum": ["launched", "forecast", "none"]},
        "date": {"type": "string"},
        "quote": {"type": "string"},
        "passage": {"type": "integer"},
    },
}

LAUNCH_PROMPT = """When did {brand} first become commercially available in the US (its launch, not its FDA approval
on {approval})? Below are numbered passages from company filings and releases.

Answer with:
- status: "launched" if a passage states the launch happened (e.g. "launched in February 2011", "commercially
  available since"), "forecast" if passages only say it is expected / planned / will be available, else "none"
- date: YYYY-MM-DD if the passage gives the day, YYYY-MM if only the month; "" otherwise. Never invent a day.
- quote: the sentence that states it, copied EXACTLY from the passage
- passage: the number of that passage (0 if none)

PASSAGES:
{passages}"""


def _passages(text, brand, width=400):
    """Stretches of text around each mention of the brand that also use a launch word."""
    out = []
    for m in re.finditer(re.escape(brand), text, re.I):
        chunk = text[max(0, m.start() - width): m.end() + width]
        if LAUNCH_WORDS.search(chunk) and chunk not in out:
            out.append(" ".join(chunk.split()))
    return out


def edgar_urls(analog, gate, months=15, limit=12):
    """Filing documents on www.sec.gov mentioning the brand, from approval to approval + `months`, oldest first."""
    start = date.fromisoformat(analog.approval_date)
    end = start + timedelta(days=int(months * 30.5))
    url = (f"{EDGAR_SEARCH}?q=%22{urlquote(analog.brand)}%22&forms=8-K,10-Q,10-K&dateRange=custom"
           f"&startdt={start}&enddt={end}")
    page = gate.fetch(url, "launch_date", analog_id=analog.analog_id)
    hits = json.loads(page.path.read_text()).get("hits", {}).get("hits", [])
    docs = []
    for h in sorted(hits, key=lambda h: h.get("_source", {}).get("file_date", "")):
        src = h.get("_source", {})
        adsh, _, filename = h.get("_id", "").partition(":")
        cik = (src.get("ciks") or [""])[0].lstrip("0")
        if adsh and filename and cik:
            docs.append(f"https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace('-', '')}/{filename}")
    return list(dict.fromkeys(docs))[:limit]


def read_launch_date(analog, gate, llm, source_url=None):
    """A launch_date row from SEC filings (or from `source_url`, a page a person found on an approved source)."""
    res = Result()
    try:
        urls = [source_url] if source_url else edgar_urls(analog, gate)
    except Exception as e:
        res.skipped.append(("launch_date", "search failed", str(e)))
        return res
    passages, texts = [], {}
    for u in urls:
        try:
            page = gate.fetch(u, "launch_date", analog_id=analog.analog_id)
        except Exception as e:
            res.skipped.append(("launch_date", "page not fetched", f"{u}: {e}"))
            continue
        texts[u] = verify.page_text(page.path)
        passages += [(u, p) for p in _passages(texts[u], analog.brand)]
    if not passages:
        res.skipped.append(("launch_date", "no passage mentions a launch", f"{len(urls)} documents read"))
        return res
    passages = passages[:40]
    listing = "\n\n".join(f"[{i}] {p}" for i, (_, p) in enumerate(passages, 1))
    a = llm.generate_json(LAUNCH_PROMPT.format(brand=analog.brand, approval=analog.approval_date, passages=listing),
                          LAUNCH_SCHEMA, thinking="medium")
    n = int(a.get("passage") or 0)
    url = passages[n - 1][0] if 1 <= n <= len(passages) else ""
    if a["status"] == FORECAST_MARK:
        res.skipped.append(("launch_date", "only a forecast found (not written)", f"{url}: {a['quote']}"))
        return res
    if a["status"] != "launched" or not re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", str(a["date"])) or not url:
        res.skipped.append(("launch_date", "no launch statement found", f"{len(passages)} passages"))
        return res
    if a["date"] < analog.approval_date[:len(a["date"])]:
        res.skipped.append(("launch_date", "date is before the FDA approval (not written)",
                            f"{a['date']} vs {analog.approval_date}; {url}: {a['quote']}"))
        return res
    status, note = verify.quote_check(a["quote"], texts[url])
    if a["date"][:4] not in a["quote"]:
        note = "; ".join(x for x in (note, "the quote doesn't state the year, check the source") if x)
    source_type = "SEC filing" if "sec.gov" in url else "company release"
    res.rows.append(_row(analog.analog_id, "launch_date", a["date"], a["quote"].strip(), url, source_type, llm,
                         status, note))
    return res


# --- competitors ----------------------------------------------------------------------------------------------

COMPETITOR_LOG_COLS = ["analog_id", "name", "suggested_by", "status", "reason", "approval_date", "label_date",
                       "label_url", "quote", "quote_check"]
SEARCH_LOG_COLS = ["analog_id", "search", "query", "title", "uri", "note"]
MAX_LABEL_CHECKS = 30      # paid label checks per analog (decisions.md 2026-12-01; cached ones are free and don't
                           # count); names past it are logged `not checked`
INDICATION_CHARS = 6_000   # text kept after each "Indications and Usage" heading of a competitor's label
LABEL_CHECK_VERSION = "3"  # in the label-check cache key: change it when LABEL_CHECK_PROMPT changes
                           # (2: prior therapy only differs when the label requires it; 3: a narrower patient group
                           # overlaps, e.g. severe within moderate to severe; decisions.md 2026-12-07)
COMPETITOR_FIELD = "n_competitors_at_launch"

SEARCH_PROMPTS = (
    ("competitor_search_approvals",
     """Which branded drugs had the US FDA approved before {launch} for this disease and treatment setting?

{indication}

List every new molecular entity or new biologic approved for it before {launch}, including drugs first approved for
another disease that gained this indication later (a supplemental approval), with the year each was approved for
this indication. Give US brand names. Leave out generics, biosimilars and new formulations of older drugs."""),
    ("competitor_search_landscape",
     """Which branded drugs could a US prescriber choose for this disease and treatment setting as of {launch}?

{indication}

Name the branded drugs in use at that time, from treatment guidelines, reviews and news from around then, with each
drug's US brand name. Include every drug class and route."""),
)

COMPETITOR_SCHEMA = {
    "title": "competitors", "type": "object", "required": ["competitors"],
    "properties": {"competitors": {"type": "array", "items": {
        "type": "object", "required": ["brand", "active_ingredient", "approval_year", "reason"],
        "properties": {"brand": {"type": "string"}, "active_ingredient": {"type": "string"},
                       "approval_year": {"type": "integer"}, "reason": {"type": "string"}}}}},
}

COMPETITOR_PROMPT = """List the US competitors {brand} had when it launched ({launch}).

A competitor is a BRANDED NOVEL drug (a new molecular entity NDA or a new biologic BLA; any class, any route) that
FDA approved for the SAME disease and treatment setting as {brand}'s first indication, before {launch}. The approval
for this disease may have come after the drug's first approval (a later indication counts). Same setting means e.g.
acute vs preventive migraine are different. Leave out biosimilars, withdrawn drugs and drugs whose generic was
available by {launch}. Don't use drug class to decide: drugs of other classes for the same disease count, drugs of
the same class for other diseases don't. Long-acting injectables and daily oral drugs are different settings, so
leave out long-acting injectables if {brand} is oral.

{brand}'s first indication: {indication}

Two web searches returned the text below. List every drug they name that fits, and add every other competitor you
know from memory. For each give the US brand name exactly as FDA lists it, the active ingredient, the approval year
and a short reason it treats the same disease and setting. Each one is checked afterwards against FDA records and
labels, so include a drug when unsure.

SEARCH 1:
{search_1}

SEARCH 2:
{search_2}"""

LABEL_CHECK_SCHEMA = {
    "title": "competitor_label", "type": "object", "required": ["same", "quote", "reason"],
    "properties": {"same": {"type": "string", "enum": ["yes", "no"]}, "quote": {"type": "string"},
                   "reason": {"type": "string"}},
}

LABEL_CHECK_PROMPT = """Below is the INDICATIONS AND USAGE text of the US label of {competitor}, approved {label_date}.

Is {competitor} indicated, in this label, for patients of the same disease AND treatment setting as this indication
of {brand}, so that a prescriber could choose either for at least some of the same patients?

{indication}

Same setting means the same place in treatment: acute vs preventive treatment differ; adults vs children only
differ. The patient groups need to overlap, not match: a broader indication counts (e.g. "adults with moderate to
severe plaque psoriasis" for psoriasis in adults who are candidates for systemic therapy), and so does a narrower
group within the same disease and setting (e.g. "severe plaque psoriasis" for moderate to severe plaque psoriasis;
one subtype of the disease).

Prior therapy: an indication that REQUIRES an earlier treatment first (after failure of, failed to respond to or
lost response to, inadequate response to, previously treated with, refractory to) is a later setting: it doesn't
count for an indication without that requirement, though its patients overlap. Wording that only describes or
cautions, without requiring an earlier treatment (candidates for systemic therapy, when other therapies are medically
less appropriate), is NOT a requirement, and doesn't make the setting different. An indication without a prior-therapy requirement covers any
line.

Answer:
- same: "yes" if one of the label's indications is for the same disease and setting, with overlapping patients,
  else "no"
- quote: the indication sentence that shows it, copied EXACTLY, word for word, from the text below ("" if "no")
- reason: one short sentence
{retry}
LABEL TEXT:
{text}"""


INDICATIONS_HEADING = re.compile(r"INDICATIONS?\s+(?:AND|&)\s+USAGE", re.I)


class NotALabel(Exception):
    """The file has no "Indications and Usage" heading: a scanned PDF with no text layer, or a document filed as
    the label that isn't one (e.g. an Instructions for Use). The model is never asked about it."""


def has_indications(text):
    """Whether a label's text has an "Indications and Usage" heading (every FDA label has one, old and new format)."""
    return bool(INDICATIONS_HEADING.search(text))


def indications_text(text, limit=INDICATION_CHARS):
    """The text after each "Indications and Usage" heading (Highlights, contents, section 1; older labels have one),
    `limit` characters each; the label's start if there is no such heading."""
    chunks = []
    for m in INDICATIONS_HEADING.finditer(text):
        chunk = text[m.start(): m.start() + limit]
        if not any(chunk[:300] in c for c in chunks):
            chunks.append(chunk)
    return "\n[...]\n".join(chunks[:4]) if chunks else text[:limit]


def _cache_key(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:20]


def label_cache_path(competitor, url, analog, llm, cache_dir):
    """Where a label check is cached: per competitor x disease (the analog's indication) x label, and model and
    prompt version. None without a cache_dir."""
    if not cache_dir:
        return None
    key = _cache_key(LABEL_CHECK_VERSION, getattr(llm, "name", ""), competitor.upper(), analog.indication, url)
    return Path(cache_dir) / f"{key}.json"


def check_label(competitor, label_date, url, analog, gate, llm, cache_dir=None):
    """Does this label of `competitor` show the analog's disease and setting? {same, quote, quote_check, note,
    reason, cached}. One retry when the quote isn't found word for word. Answers are cached (label_cache_path).
    Raises NotALabel, before any model call, when the text has no Indications heading."""
    path = label_cache_path(competitor, url, analog, llm, cache_dir)
    if path is not None and path.exists():
        return {**json.loads(path.read_text()), "cached": True}
    page = gate.fetch(url, COMPETITOR_FIELD, analog_id=analog.analog_id)
    text = verify.page_text(page.path)
    if not has_indications(text):
        raise NotALabel(f"no Indications section in {url} ({len(text.strip())} characters of text)")
    retry, check = "", ("", "")
    for _attempt in range(2):
        a = llm.generate_json(LABEL_CHECK_PROMPT.format(competitor=competitor, label_date=label_date,
                                                        brand=analog.brand, indication=analog.indication,
                                                        retry=retry, text=indications_text(text)),
                              LABEL_CHECK_SCHEMA, thinking="medium")
        if a["same"] != "yes":
            check = ("", "")
            break
        check = verify.quote_check(a["quote"], text)
        if check[0] == "verbatim":
            break
        retry = "\nYour previous quote was not found word for word in the label. Copy the sentence exactly.\n"
    out = {"same": a["same"], "quote": str(a["quote"]).strip(), "quote_check": check[0], "note": check[1],
           "reason": str(a["reason"]).strip()}
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, indent=1))
    return {**out, "cached": False}


def search(llm, prompt, title, cache_dir=None):
    """llm.search with thinking `high`, saved to `cache_dir` (keyed by model, search and the whole prompt, so a
    changed prompt, disease or launch date searches again). (SearchResult, cached?)."""
    path = None
    if cache_dir:
        path = Path(cache_dir) / f"{_cache_key(getattr(llm, 'name', ''), title, 'high', prompt)}.json"
        if path.exists():
            d = json.loads(path.read_text())
            return SearchResult(d["text"], tuple(tuple(x) for x in d["links"]), tuple(d["queries"])), True
    s = llm.search(prompt, title, thinking="high")
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": getattr(llm, "name", ""), "search": title, "prompt": prompt,
                                    "text": s.text, "links": list(s.links), "queries": list(s.queries)}, indent=1))
    return s, False


def _in_text(name, text):
    return bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", text, re.I))


def read_competitors(analog, gate, llm, fda, generic_entry=None, cache_dir=None, max_label_checks=MAX_LABEL_CHECKS,
                     search_cache_dir=None, progress=None):
    """The n_competitors_at_launch row (extract.md, How the agent works, step 5):
    2 searches suggest names -> one listing call (their names + the model's memory) -> free checks in local files
    (verify.check_competitors) -> label check on each name that passes (newest label of each NDA / BLA in force
    before the launch; an older one if it has no Indications section) -> value = number kept. Every name is logged
    in `res.log`; search queries and links (never fetched) in `res.searches`. cache_dir: label checks;
    search_cache_dir: search answers. progress: called with a line of text after each step (searches, listing, free
    checks, each name's label check), so a long run shows where it is."""
    res = Result()
    started = time.monotonic()

    def say(msg):
        if progress:
            spent = getattr(llm, "cost", None)
            cost = f"  [{spent:.2f} USD so far]" if isinstance(spent, (int, float)) and spent else ""
            progress(f"[{analog.analog_id}] {msg}{cost}")

    launch = analog.launch_point if len(analog.launch_point) == 10 else f"{analog.launch_point[:7]}-01"
    oral = analog.analog_id.endswith("_oral")
    base = {"analog_id": analog.analog_id}

    texts = []
    for i, (title, prompt) in enumerate(SEARCH_PROMPTS, 1):
        t0 = time.monotonic()
        try:
            s, cached = search(llm, prompt.format(launch=launch, indication=analog.indication), title,
                               search_cache_dir)
        except QuotaExhausted:  # out of searches: stop the run, don't count from memory alone
            raise
        except Exception as e:  # a failed search leaves the model's memory and the other search
            res.searches.append({**base, "search": title, "query": "", "title": "", "uri": "",
                                 "note": f"search failed: {e}"})
            texts.append("(search failed)")
            say(f"search {i}/{len(SEARCH_PROMPTS)}: failed ({e})")
            continue
        texts.append(s.text or "(no answer)")
        say(f"search {i}/{len(SEARCH_PROMPTS)}: " + ("saved, not run again" if cached else
                                                     f"done ({len(s.queries)} queries, {time.monotonic() - t0:.0f} s)"))
        saved = "; saved search" if cached else ""
        res.searches += [{**base, "search": title, "query": q, "title": "", "uri": "", "note": saved.lstrip("; ")}
                         for q in s.queries]
        res.searches += [{**base, "search": title, "query": "", "title": t, "uri": u,
                          "note": "logged, not fetched" + saved} for t, u in s.links]
    searched = "\n".join(texts)
    listing = llm.generate_json(COMPETITOR_PROMPT.format(brand=analog.brand, launch=launch,
                                                         indication=analog.indication, search_1=texts[0],
                                                         search_2=texts[1]), COMPETITOR_SCHEMA, thinking="high")

    def log(name, status, reason="", **more):
        res.log.append({**base, "name": name, "suggested_by": "search" if _in_text(name, searched) else "memory",
                        "status": status, "reason": reason, "approval_date": "", "label_date": "", "label_url": "",
                        "quote": "", "quote_check": "", **more})

    own = analog.brand.strip().upper()
    proposed, seen = [], set()
    for p in listing["competitors"]:
        name = str(p.get("brand", "")).strip()
        if not name or name.upper() in seen:
            continue
        seen.add(name.upper())
        if name.upper() == own:
            log(name, "dropped", "the analog itself")
        else:
            proposed.append(p)
    say(f"listing: {len(proposed)} names")
    passed, dropped = verify.check_competitors(proposed, launch, fda, generic_entry, oral=oral)
    for name, why in dropped:
        log(name, "dropped", why)
    say(f"free checks: {len(passed)} pass, {len(proposed) - len(passed)} dropped")

    kept, checks, names = [], 0, {str(p["brand"]).strip().upper(): str(p["brand"]).strip() for p in proposed}
    for n, comp in enumerate(passed, 1):
        name = names.get(comp.brand, comp.brand.title())
        # per application, its labels before launch, newest first (an older one only when a newer one isn't a label)
        labels = [lbs for a in fda.applications(comp.brand) if (lbs := fda.labels_before(a, launch))]
        info = {"approval_date": comp.approval_date}
        if not labels:
            log(name, "dropped", "no label before launch, check by hand", **info)
            say(f"label {n}/{len(passed)} {name}: dropped (no label before launch)")
            continue
        found, failed, unquoted, said_no, unreadable, capped = None, [], [], [], [], False
        for appl_labels in labels:
            not_labels = []  # this application's files that weren't labels; noted only if none of them was
            for label_date, url in appl_labels:
                path = label_cache_path(name, url, analog, llm, cache_dir)
                if not (path is not None and path.exists()) and checks >= max_label_checks:
                    capped = True  # the cap is on paid checks; cached ones are free
                    break
                try:
                    c = check_label(name, label_date, url, analog, gate, llm, cache_dir)
                except NotALabel as e:  # no model call; step back to this application's next older label
                    not_labels.append(str(e))
                    continue
                except QuotaExhausted:
                    raise
                except Exception as e:  # refused by the gate, a network error or an unusable answer
                    checks += isinstance(e, LLMError)
                    failed.append(f"{url}: {e}")
                    break
                checks += not c["cached"]
                where = {"label_date": label_date, "label_url": url, "quote": c["quote"],
                         "quote_check": c["quote_check"]}
                if c["same"] == "yes" and c["quote_check"] == "verbatim":
                    found = where
                else:
                    (unquoted if c["same"] == "yes" else said_no).append((where, c))
                break  # the newest readable label decides for this application
            else:  # every label of this application before launch was something else
                unreadable += not_labels
            if found or capped:
                break
        if found:
            kept.append(comp)
            log(name, "kept", comp.note, **info, **found)
        elif capped and not (failed or unquoted or unreadable):
            log(name, "not checked", f"more than {max_label_checks} paid label checks for this analog", **info)
        elif failed:
            log(name, "dropped", f"label not read ({failed[0]}), check by hand", **info)
        elif unquoted:
            where, c = unquoted[0]
            log(name, "dropped", f"label quote not found word for word ({c['note']}), check by hand", **info, **where)
        elif unreadable:  # an application none of whose labels before launch could be read: a person looks
            log(name, "dropped", f"label not read (no Indications section in any label before launch: "
                                 f"{unreadable[0]}), check by hand", **info)
        else:
            where, c = said_no[-1]
            log(name, "dropped", f"label doesn't show the same disease and setting: {c['reason']}", **info, **where)
        e = res.log[-1]
        say(f"label {n}/{len(passed)} {name}" + (f" ({e['label_date']})" if e["label_date"] else "") + f": {e['status']}"
            + ("" if e["status"] == "kept" else f" ({e['reason'][:90]})"))

    say(f"done: {len(kept)} kept, {checks} paid label checks, {time.monotonic() - started:.0f} s")
    listed = ", ".join(f"{names.get(k.brand, k.brand.title())} ({k.approval_date})" for k in kept) or "none"
    quote = f"[derived, verify each date] approved for the same indication before launch: {listed}"
    notes = [f"suggested by 2 searches and the model, checked in Drugs@FDA and on each label in force before the "
             f"launch point {launch}; {checks} paid label checks"]
    notes += [f"check {e['name']}: {e['reason']}" for e in res.log if e["status"] == "kept" and e["reason"]]
    notes += [f"dropped {e['name']}: {e['reason']}" for e in res.log if e["status"] == "dropped"]
    notes += [f"not checked {e['name']}" for e in res.log if e["status"] == "not checked"]
    url = DAF_OVERVIEW.format(_appl_digits(analog.orig_application))
    res.rows.append(_row(analog.analog_id, COMPETITOR_FIELD, len(kept), quote, url,
                         "derived from FDA approval history and labels", llm, "not_checked", "; ".join(notes)))
    return res


# --- writing --------------------------------------------------------------------------------------------------

def append_rows(rows, path):
    """Append evidence rows to analog_evidence.csv without touching any existing line.

    The header gains NEW_COLS if missing (older rows stay as they are, read as blank there). Afterwards the
    existing rows are read back and compared; any difference restores the file and raises."""
    path = Path(path)
    before = path.read_bytes() if path.exists() else b""
    text = before.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline) if text else []
    header = next(csv.reader([lines[0]])) if lines else list(EVIDENCE_COLS)
    header += [c for c in NEW_COLS if c not in header]
    old = pd.read_csv(path, dtype=str, keep_default_na=False) if before else pd.DataFrame(columns=header)

    buf = _io.StringIO()
    w = csv.writer(buf, lineterminator=newline)
    for r in rows:
        w.writerow([r.get(c, "") for c in header])
    body = newline.join(lines[1:]) if lines else ""
    if body and not body.endswith(newline):
        body += newline
    head = _io.StringIO()
    csv.writer(head, lineterminator=newline).writerow(header)
    path.write_text(head.getvalue() + body + buf.getvalue(), encoding="utf-8", newline="")

    after = pd.read_csv(path, dtype=str, keep_default_na=False)
    same = len(after) == len(old) + len(rows) and after.iloc[:len(old)][list(old.columns)].reset_index(drop=True) \
        .equals(old.reset_index(drop=True))
    if not same:
        path.write_bytes(before)
        raise RuntimeError(f"{path}: existing rows changed while appending; file restored")
    return len(rows)
