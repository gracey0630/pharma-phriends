"""Checks on what the Label Research Agent extracts: is a quote really on its source page, and are proposed
competitors real, approved before the analog's launch, and still without generics.

Spec: analog_finder/docs/components/extract.md
"""
import csv
import re
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

from pipeline import fda as fda_tables, sdud
from pipeline.common import RAW
from pipeline.labels import pdf_text

DRUGSFDA = RAW / "drugsfda" / "unzipped"
SDUD_START = f"{sdud.FIRST_YEAR}-01-01"


# --- quotes -------------------------------------------------------------------------------------------------

def _words(text):
    """Lowercase words only (PR #6's rule): punctuation, line breaks and spacing don't affect a match."""
    return re.sub(r"[^a-z0-9]+", " ", str(text).lower()).strip()


def _dehyphenate(text):
    """Join a word a PDF split with a hyphen at a line break: 'antipsy-\\nchotic' -> 'antipsychotic'."""
    return re.sub(r"(\w)-[ \t]*\r?\n[ \t]*(\w)", r"\1\2", str(text))


def _matched(quote_words, text_words):
    """How many of the quote's words, from the start, appear in order as one run in the text."""
    padded = f" {text_words} "
    n = 0
    while n < len(quote_words) and f" {' '.join(quote_words[:n + 1])} " in padded:
        n += 1
    return n


def quote_check(quote, text):
    """('verbatim', '') if every word of the quote appears in order in the text, else
    ('partial', 'first n of m words match').

    The text is tried as is and with line-break hyphens joined, since a hyphen at a line break can be part of the
    word ('once-daily') or only a break ('antipsy-chotic'). Last, letters and digits are compared with every space
    removed, because PDF text extraction can split a word ('sc hizophrenia' in Latuda's label): same characters in
    the same order, so still verbatim."""
    q = _words(quote).split()
    if not q:
        return "partial", "empty quote"
    best = max(_matched(q, _words(t)) for t in (text, _dehyphenate(text)))
    if best == len(q):
        return "verbatim", ""
    if "".join(q) in _words(_dehyphenate(text)).replace(" ", "") or "".join(q) in _words(text).replace(" ", ""):
        return "verbatim", ""
    return "partial", f"first {best} of {len(q)} words match the source"


# --- page text ----------------------------------------------------------------------------------------------

class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "td"}
    SKIP = {"script", "style"}

    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_text(html):
    p = _Text()
    p.feed(html)
    text = "".join(p.parts).replace("\xa0", " ")
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", text)).strip()


def page_text(path):
    """Plain text of a fetched file: PDF (text cached next to it), HTML or plain text."""
    path = Path(path)
    if path.suffix == ".pdf":
        return pdf_text(path)
    raw = path.read_bytes().decode("utf-8", errors="replace")
    if path.suffix in (".html", ".htm", ".xml") or raw.lstrip()[:1] == "<":
        return html_text(raw)
    return raw


# --- Drugs@FDA ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Approval:
    brand: str
    appl_no: str
    appl_type: str        # NDA / BLA
    ingredient: str
    approval_date: str    # YYYY-MM-DD of the ORIG approval
    classes: tuple = ()   # submission classes of its ORIG approvals, e.g. ("TYPE 1",)
    forms: tuple = ()     # Drugs@FDA dosage form;route of its products
    note: str = ""        # what the reviewer should check (check_competitors)


def _rows(name):
    # csv, not pandas: a few Drugs@FDA rows have stray tabs (pipeline/labels.py)
    with (DRUGSFDA / name).open(encoding="latin-1", newline="") as f:
        r = csv.reader(f, delimiter="\t")
        header = next(r)
        for row in r:
            yield dict(zip(header, row))


class DrugsFDA:
    """Lookups in the pipeline's Drugs@FDA files (data/raw/drugsfda/unzipped)."""

    def __init__(self):
        self.appl_type = {r["ApplNo"]: r["ApplType"].strip() for r in _rows("Applications.txt")}
        codes = {r["SubmissionClassCodeID"]: r["SubmissionClassCode"].strip() for r in _rows("SubmissionClass_Lookup.txt")}
        self.orig_ap, self.classes, self.forms = {}, {}, {}
        for r in _rows("Submissions.txt"):
            if r["SubmissionType"].strip() == "ORIG" and r["SubmissionStatus"].strip() == "AP":
                d = r["SubmissionStatusDate"][:10]
                self.classes.setdefault(r["ApplNo"], set()).add(codes.get(r["SubmissionClassCodeID"], ""))
                if r["ApplNo"] not in self.orig_ap or d < self.orig_ap[r["ApplNo"]]:
                    self.orig_ap[r["ApplNo"]] = d
        self.by_brand, self.by_ingredient = {}, {}
        for r in _rows("Products.txt"):
            appl, brand, ingr = r["ApplNo"], r["DrugName"].strip().upper(), r["ActiveIngredient"].strip().upper()
            self.by_brand.setdefault(brand, set()).add(appl)
            self.forms.setdefault(appl, set()).add(r["Form"].strip())
            self.by_ingredient.setdefault(ingr, set()).add(appl)
        self._labels = None  # ApplicationDocs, loaded on first use (labels())
        self._ingredient_of = {}
        for ingr, appls in self.by_ingredient.items():
            for a in appls:
                self._ingredient_of.setdefault(a, ingr)

    def applications(self, brand):
        """The NDA / BLA applications sold under this brand name with an ORIG approval, oldest first."""
        appls = [a for a in self.by_brand.get(brand.strip().upper(), ())
                 if self.appl_type.get(a) in ("NDA", "BLA") and a in self.orig_ap]
        return sorted(appls, key=lambda a: (self.orig_ap[a], a))

    def labels(self, appl):
        """[(approval date, label URL)] of an application, oldest first: ApplicationDocs type 2 (Label) joined to
        its approved submission in Submissions (`ApplicationDocs.SubmissionType` has trailing spaces). The date is
        the submission's approval, when the label came into force; the document's own date where no approved
        submission matches. One entry per URL (a label can serve several supplements), at its earliest date."""
        if self._labels is None:
            approved = {(r["ApplNo"], r["SubmissionType"].strip(), r["SubmissionNo"].strip()): r["SubmissionStatusDate"][:10]
                        for r in _rows("Submissions.txt") if r["SubmissionStatus"].strip() == "AP"}
            self._labels = {}
            for r in _rows("ApplicationDocs.txt"):
                if r["ApplicationDocsTypeID"].strip() != "2" or not r["ApplicationDocsURL"].strip():
                    continue
                key = (r["ApplNo"], r["SubmissionType"].strip(), r["SubmissionNo"].strip())
                d = approved.get(key) or r["ApplicationDocsDate"][:10]
                urls = self._labels.setdefault(r["ApplNo"], {})
                url = r["ApplicationDocsURL"].strip()
                urls[url] = min(d, urls.get(url, d))
        return sorted(((d, u) for u, d in self._labels.get(appl, {}).items()))

    def labels_before(self, appl, launch):
        """[(approval date, URL)] of this application's labels approved before `launch`, newest first: the first is
        the one in force at launch, the rest are what to step back to when it can't be read."""
        return [x for x in reversed(self.labels(appl)) if x[0] < launch]

    def label_before(self, appl, launch):
        """(approval date, URL) of the newest label of this application in force before `launch`, or None."""
        before = self.labels_before(appl, launch)
        return before[0] if before else None

    def brand_approval(self, brand):
        """The earliest ORIG approval among the NDA / BLA applications sold under this brand name, or None."""
        found = [Approval(brand.upper(), a, self.appl_type.get(a, ""), self._ingredient_of.get(a, ""),
                          self.orig_ap[a], tuple(sorted(self.classes[a])), tuple(sorted(self.forms[a])))
                 for a in self.by_brand.get(brand.strip().upper(), ())
                 if self.appl_type.get(a) in ("NDA", "BLA") and a in self.orig_ap]
        return min(found, key=lambda x: x.approval_date) if found else None

    def andas(self, ingredient):
        """Approved ANDAs for this active ingredient (exact Drugs@FDA spelling)."""
        return sorted(a for a in self.by_ingredient.get(ingredient.strip().upper(), ())
                      if self.appl_type.get(a) == "ANDA" and a in self.orig_ap)

    def first_anda(self, ingredient):
        """Date of the earliest approved ANDA for this active ingredient (exact Drugs@FDA spelling), or None."""
        return min((self.orig_ap[a] for a in self.andas(ingredient)), default=None)


class MedicaidGenerics:
    """Medicaid (SDUD) dispensing of a brand's generics, for brands outside our pool. Files load on first use."""

    def __init__(self):
        self._listed = self._first = None

    def _load(self):
        if self._first is None:
            ndc = fda_tables.load_tables()["ndc"]
            self._listed = ndc.PRODUCTNDC.map(fda_tables.ndc9).groupby(ndc.APPLICATIONNUMBER).agg(set).to_dict()
            try:
                national = sdud.load_national()
            except ValueError as e:  # pd.concat of no files: SDUD isn't downloaded on this machine
                if not any(sdud.SDUD.glob("national_*.csv")):
                    raise FileNotFoundError(f"no Medicaid (SDUD) files in {sdud.SDUD}: run `python -m pipeline.build` "
                                            "first (about 600 MB; needed to check generic entry for competitors)") from e
                raise
            self._first = (national.year + "Q" + national.quarter).groupby(national.ndc9).min().to_dict()

    def first_quarter(self, applications):
        """(first quarter any NDC of these applications was dispensed or None, whether any NDC is listed)."""
        self._load()
        ndcs = set().union(*(self._listed.get(a, set()) for a in applications))
        quarters = [self._first[n] for n in ndcs if n in self._first]
        return min(quarters, default=None), bool(ndcs)


class GenericEntry:
    """When a brand's generic entered the market: the first SDUD quarter a generic was dispensed, not its approval
    (a settlement or patent can delay the launch for years: Latuda, ANDA 2019, generic dispensed 2023; and some
    approved generics are never sold: Fanapt).

    For a brand in our pool it's analogs.csv `generic / exclusivity date` (blank = none yet). For other brands it's
    looked up in SDUD (decisions.md 2026-11-30), never earlier than the first ANDA approval: an NDC dispensed before
    it is a mismatch (Gleevec). The first ANDA approval stays the proxy where Medicaid can't tell: ANDAs approved
    before SDUD starts (2010), no generic NDC listed, or the brand itself isn't dispensed in Medicaid (hospital
    drugs). Generics here are ANDAs; biosimilars aren't generic entry for brands outside the pool."""

    def __init__(self, analogs, fda, medicaid=None):
        self.fda, self.medicaid = fda, medicaid
        self.sdud = {}
        for brand, q in zip(analogs["brand name"], analogs["generic / exclusivity date"]):
            self.sdud.setdefault(str(brand).strip().upper(), "" if pd.isna(q) else str(q).strip())

    def __call__(self, approval):
        """(YYYY-MM-DD or None, source) for an Approval."""
        if approval.brand in self.sdud:
            q = self.sdud[approval.brand]
            if len(q) == 6 and q[4] == "Q":
                return _quarter_start(q), "first generic dispensed (SDUD)"
            return None, "no generic dispensed (SDUD)"
        anda = self.fda.first_anda(approval.ingredient)
        if anda is None:
            return None, "no ANDA approved"
        if self.medicaid is None:
            return anda, "first ANDA approval (proxy)"
        if anda < SDUD_START:
            return anda, "first ANDA approval (proxy; before SDUD starts)"
        q, listed = self.medicaid.first_quarter([f"ANDA{a}" for a in self.fda.andas(approval.ingredient)])
        if q:
            return max(_quarter_start(q), anda), "first generic dispensed (SDUD)"
        if not listed:
            return anda, "first ANDA approval (proxy; no generic NDC listed)"
        if not self.medicaid.first_quarter([f"{approval.appl_type}{approval.appl_no}"])[0]:
            return anda, "first ANDA approval (proxy; brand not dispensed in SDUD)"
        return None, f"ANDA approved {anda}, no generic dispensed (SDUD)"


def _quarter_start(q):
    return f"{q[:4]}-{(int(q[-1]) - 1) * 3 + 1:02d}-01"


def is_novel(classes):
    """True for a new molecular entity / new biologic (Type 1, or a combination with it such as 1/4), False for any
    other submission class, None if Drugs@FDA doesn't give one (older applications)."""
    known = [c for c in classes if c and c != "UNKNOWN"]
    if not known:
        return None
    return any(re.match(r"TYPE 1(/|$)", c) for c in known)


def is_long_acting(forms):
    """Every product is an extended-release injection (Aristada, Cabenuva)."""
    forms = [f.upper() for f in forms]
    return bool(forms) and all("EXTENDED RELEASE" in f and re.search(r";(INTRAMUSCULAR|SUBCUTANEOUS)", f)
                               for f in forms)


def check_competitors(proposed, launch_date, fda, generic_entry=None, oral=False):
    """Split the model's proposed competitors into (kept, dropped).

    proposed: dicts with at least `brand`. launch_date: 'YYYY-MM-DD' (or 'YYYY-MM', read as the 1st).
    kept: Approval for each novel (NME / new BLA) brand found in Drugs@FDA, approved before the launch, with no
    generic entry before it (generic_entry: a GenericEntry; default the first ANDA approval). An unknown submission
    class or a generic that's approved but undispensed is kept, with a `note` for the reviewer. oral: the analog is
    oral, so long-acting injectables are another treatment setting (decisions.md 2026-11-30).
    dropped: (brand, reason). A brand proposed twice counts once."""
    generic_entry = generic_entry or (lambda a: (fda.first_anda(a.ingredient), "first ANDA approval (proxy)"))
    launch = launch_date if len(launch_date) == 10 else f"{launch_date[:7]}-01"
    kept, dropped, seen = [], [], set()
    for p in proposed:
        brand = str(p.get("brand", "")).strip()
        if not brand or brand.upper() in seen:
            continue
        seen.add(brand.upper())
        a = fda.brand_approval(brand)
        if a is None:
            dropped.append((brand, "not found as an NDA / BLA brand in Drugs@FDA"))
        elif a.approval_date >= launch:
            dropped.append((brand, f"approved {a.approval_date}, not before the launch ({launch})"))
        elif is_novel(a.classes) is False:
            dropped.append((brand, f"not a novel drug (Drugs@FDA {', '.join(a.classes)})"))
        elif oral and is_long_acting(a.forms):
            dropped.append((brand, "long-acting injectable; the analog is oral"))
        elif (g := generic_entry(a))[0] and g[0] < launch:
            dropped.append((brand, f"generic entry {g[0]} ({g[1]}), before the launch"))
        else:
            notes = ["submission class unknown, check it's novel"] if is_novel(a.classes) is None else []
            notes += [g[1]] if not g[0] and g[1].startswith("ANDA approved") else []
            kept.append(replace(a, note="; ".join(notes)))
    return sorted(kept, key=lambda a: (a.approval_date, a.brand)), dropped
