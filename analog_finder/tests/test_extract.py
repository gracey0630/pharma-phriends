"""Step 11: extraction and quote checks. Offline: a fake gate serves saved pages, the model is FakeLLM or a scripted
stand-in, and Drugs@FDA is a small stub."""
import json

import pandas as pd
import pytest

from analog_finder.llm import FakeLLM
from analog_finder.research import __main__ as cli
from analog_finder.research import extract, verify
from analog_finder.research.sources import Fetched, SourceRefused

LABEL_TEXT = """HIGHLIGHTS OF PRESCRIBING INFORMATION
----INDICATIONS AND USAGE----
ZEPRA is an atypical antipsychotic agent indicated for the treatment of patients with sc hizophrenia (1).
----DOSAGE AND ADMINISTRATION----
The recommended starting dose is 40 mg once daily. Initial dose titration is not required (2.1). ZEPRA should be
taken with food (at least 350 calories). Take once-
daily with an antipsy-
chotic-naive start."""

ANALOG = extract.Analog("zepra_oral", "Zepra", "NDA200001", "ZEPRA is indicated for the treatment of schizophrenia.",
                        "2010-10-28", "2011-01-01")


class FakeGate:
    """Serves saved text per URL; anything else is refused, like an unlisted site."""

    def __init__(self, tmp_path, pages):
        self.pages, self.tmp, self.calls = pages, tmp_path, []

    def fetch(self, url, field=None, *, refresh=False, analog_id=None):
        self.calls.append((url, field, analog_id))
        if url not in self.pages:
            raise SourceRefused(f"not on the list: {url}")
        name, body = self.pages[url]
        path = self.tmp / name
        path.write_text(body)
        return Fetched(url, url, path, "", ())


class ScriptedLLM:
    """Returns the answers in order (one list per schema title), recording the prompts."""
    name = "scripted"

    def __init__(self, answers):
        self.answers, self.prompts = {k: list(v) for k, v in answers.items()}, []

    def generate_json(self, prompt, schema, thinking="low"):
        self.prompts.append((schema["title"], prompt))
        return self.answers[schema["title"]].pop(0)


@pytest.fixture
def label_gate(tmp_path, monkeypatch):
    url = "https://www.accessdata.fda.gov/drugsatfda_docs/label/2010/200001s000lbl.pdf"
    monkeypatch.setattr(extract, "orig_label_url", lambda appl: url if appl == "200001" else "")
    return FakeGate(tmp_path, {url: ("label.txt", LABEL_TEXT)}), url


GOOD_LABEL = {"line_of_therapy": "any",
              "line_of_therapy_quote": "indicated for the treatment of patients with schizophrenia",
              "dosing_frequency": "once daily",
              "dosing_frequency_quote": "The recommended starting dose is 40 mg once daily."}


# --- quote check --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("quote, status", [
    ("indicated for the treatment of patients with schizophrenia", "verbatim"),     # PDF split 'sc hizophrenia'
    ("The recommended starting dose is 40 mg once daily.", "verbatim"),
    ("the RECOMMENDED starting dose, is 40 mg once daily", "verbatim"),             # case and punctuation
    ("Take once-daily with an antipsychotic-naive start", "verbatim"),              # hyphens at line breaks
    ("The recommended starting dose is 80 mg once daily.", "partial"),
    ("indicated for bipolar depression", "partial"),
    ("", "partial"),
])
def test_quote_check(quote, status):
    assert verify.quote_check(quote, LABEL_TEXT)[0] == status


def test_quote_check_says_how_far_it_matched():
    assert verify.quote_check("The recommended starting dose is 80 mg", LABEL_TEXT) == \
        ("partial", "first 5 of 7 words match the source")


def test_html_text():
    html = "<html><style>x{}</style><body><p>LATUDA&nbsp;launched in <b>February 2011</b>.</p><div>Next</div></body>"
    assert verify.html_text(html) == "LATUDA launched in February 2011.\nNext"


# --- label fields -------------------------------------------------------------------------------------------

def test_label_read_writes_both_fields_unapproved(label_gate):
    gate, url = label_gate
    res = extract.read_label(ANALOG, gate, FakeLLM({"label_read": GOOD_LABEL}))
    assert [r["field"] for r in res.rows] == ["line_of_therapy", "dosing_frequency"] and not res.skipped
    lot, dose = res.rows
    assert (lot["value"], lot["quote_check"], lot["source_url"], lot["approved"]) == ("any", "verbatim", url, "false")
    assert (dose["value"], dose["quote_check"], dose["notes"]) == ("once daily", "verbatim", "")
    assert lot["extracted_by"] == "agent:fake" and lot["source_type"] == "ORIG label"
    assert gate.calls == [(url, "line_of_therapy", "zepra_oral")]  # fetched through the gate, once


def test_label_read_retries_once_then_keeps_a_partial_quote(label_gate):
    gate, _ = label_gate
    bad = {**GOOD_LABEL, "dosing_frequency_quote": "Take 40 mg every day."}
    llm = ScriptedLLM({"label_read": [bad, bad]})
    res = extract.read_label(ANALOG, gate, llm)
    assert len(llm.prompts) == 2 and "not found word for word" in llm.prompts[1][1]
    dose = res.rows[1]
    assert dose["quote_check"] == "partial" and "words match the source" in dose["notes"]


def test_label_read_retry_can_fix_the_quote(label_gate):
    gate, _ = label_gate
    llm = ScriptedLLM({"label_read": [{**GOOD_LABEL, "dosing_frequency_quote": "40 mg a day"}, GOOD_LABEL]})
    assert all(r["quote_check"] == "verbatim" for r in extract.read_label(ANALOG, gate, llm).rows)


def test_label_read_notes_the_checks(label_gate):
    gate, _ = label_gate
    odd = {**GOOD_LABEL, "line_of_therapy": "first", "line_of_therapy_quote": "Initial dose titration is not required",
           "dosing_frequency": "as directed"}
    lot, dose = extract.read_label(ANALOG, gate, FakeLLM({"label_read": odd})).rows
    assert lot["notes"] == "" or "read as" not in lot["notes"]  # "initial" reads as first: agrees
    assert dose["notes"] == "frequency not machine-readable"
    later = {**GOOD_LABEL, "line_of_therapy": "first",
             "line_of_therapy_quote": "ZEPRA should be taken with food (at least 350 calories). Take once-"}
    assert extract.read_label(ANALOG, gate, FakeLLM({"label_read": later})).rows[0]["notes"] == ""
    disagree = {**GOOD_LABEL, "line_of_therapy": "later", "line_of_therapy_quote": "Initial dose titration"}
    assert extract.read_label(ANALOG, gate, FakeLLM({"label_read": disagree})).rows[0]["notes"] == \
        "keywords in the quote read as first"


def test_label_read_only_the_fields_asked(label_gate):
    gate, _ = label_gate
    res = extract.read_label(ANALOG, gate, FakeLLM({"label_read": GOOD_LABEL}), fields=["dosing_frequency"])
    assert [r["field"] for r in res.rows] == ["dosing_frequency"]


def test_no_orig_label_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "orig_label_url", lambda appl: "")
    llm = FakeLLM()
    res = extract.read_label(ANALOG, FakeGate(tmp_path, {}), llm)
    assert res.rows == [] and {s[1] for s in res.skipped} == {"no ORIG label in Drugs@FDA"} and llm.calls == []


def test_refused_label_url_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "orig_label_url", lambda appl: "https://www.drugs.com/pro/zepra.html")
    res = extract.read_label(ANALOG, FakeGate(tmp_path, {}), FakeLLM())
    assert res.rows == [] and res.skipped[0][1] == "label not fetched"


# --- launch date --------------------------------------------------------------------------------------------

FILING = "https://www.sec.gov/Archives/edgar/data/1/000000000011000001/ex991.htm"
FILING_HTML = "<html><body><p>Zepra was launched in the US in February 2011 and is now promoted by our sales force." \
              "</p></body></html>"
FORECAST_HTML = "<p>We expect Zepra to be commercially available in the first quarter of 2011.</p>"


def _search_json():
    return json.dumps({"hits": {"hits": [
        {"_id": "0000000000-11-000001:ex991.htm", "_source": {"ciks": ["0000000001"], "file_date": "2011-03-01"}}]}})


def test_edgar_urls_from_the_search(tmp_path):
    search = (f"{extract.EDGAR_SEARCH}?q=%22Zepra%22&forms=8-K,10-Q,10-K&dateRange=custom"
              f"&startdt=2010-10-28&enddt=2012-01-28")
    gate = FakeGate(tmp_path, {search: ("search.json", _search_json())})
    assert extract.edgar_urls(ANALOG, gate) == [FILING]


def test_launch_date_written_with_its_quote(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "edgar_urls", lambda a, g: [FILING])
    gate = FakeGate(tmp_path, {FILING: ("f.html", FILING_HTML)})
    llm = FakeLLM({"launch_date": {"status": "launched", "date": "2011-02", "passage": 1,
                                   "quote": "Zepra was launched in the US in February 2011"}})
    (row,) = extract.read_launch_date(ANALOG, gate, llm).rows
    assert (row["value"], row["quote_check"], row["source_url"], row["source_type"]) == \
        ("2011-02", "verbatim", FILING, "SEC filing")
    assert "Zepra was launched" in llm.calls[0][1]  # the passage was sent


def test_forecast_is_never_a_launch_date(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "edgar_urls", lambda a, g: [FILING])
    gate = FakeGate(tmp_path, {FILING: ("f.html", FORECAST_HTML)})
    llm = FakeLLM({"launch_date": {"status": "forecast", "date": "2011-01", "passage": 1,
                                   "quote": "We expect Zepra to be commercially available"}})
    res = extract.read_launch_date(ANALOG, gate, llm)
    assert res.rows == [] and res.skipped[0][1] == "only a forecast found (not written)"


def test_launch_date_from_a_named_page(tmp_path):
    page = "https://news.example.com/press/zepra"
    gate = FakeGate(tmp_path, {page: ("p.html", FILING_HTML)})
    llm = FakeLLM({"launch_date": {"status": "launched", "date": "2011-02", "passage": 1,
                                   "quote": "Zepra was launched in the US in February 2011"}})
    (row,) = extract.read_launch_date(ANALOG, gate, llm, source_url=page).rows
    assert row["source_type"] == "company release" and gate.calls[0] == (page, "launch_date", "zepra_oral")


def test_launch_date_bad_answers_write_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "edgar_urls", lambda a, g: [FILING])
    gate = FakeGate(tmp_path, {FILING: ("f.html", FILING_HTML)})
    for answer in [{"status": "launched", "date": "early 2011", "passage": 1, "quote": "x"},   # not a date
                   {"status": "launched", "date": "2011-02", "passage": 9, "quote": "x"},      # no such passage
                   {"status": "none", "date": "", "passage": 0, "quote": ""}]:
        assert extract.read_launch_date(ANALOG, gate, FakeLLM({"launch_date": answer})).rows == []
    no_mention = FakeGate(tmp_path, {FILING: ("g.html", "<p>Quarterly results.</p>")})
    res = extract.read_launch_date(ANALOG, no_mention, FakeLLM())
    assert res.skipped[0][1] == "no passage mentions a launch"


# --- competitors --------------------------------------------------------------------------------------------

class StubFDA:
    APPROVALS = {"OLDBRAND": ("000100", "1999-01-01", "OLDINE"), "MIDBRAND": ("000200", "2008-05-01", "MIDINE"),
                 "NEWBRAND": ("000300", "2012-06-01", "NEWINE"), "ZEPRA": ("200001", "2010-10-28", "ZEPRINE")}
    ANDAS = {"OLDINE": "2005-01-01"}

    def brand_approval(self, brand):
        b = brand.upper()
        if b not in self.APPROVALS:
            return None
        appl, d, ingr = self.APPROVALS[b]
        return verify.Approval(b, appl, "NDA", ingr, d)

    def first_anda(self, ingredient):
        return self.ANDAS.get(ingredient)


def test_check_competitors():
    proposed = [{"brand": b} for b in ["Oldbrand", "Midbrand", "midbrand", "Newbrand", "Madeup"]]
    kept, dropped = verify.check_competitors(proposed, "2011-01-01", StubFDA())
    assert [k.brand for k in kept] == ["MIDBRAND"]
    assert dict(dropped) == {"Oldbrand": "generic entry 2005-01-01 (first ANDA approval (proxy)), before the launch",
                             "Newbrand": "approved 2012-06-01, not before the launch (2011-01-01)",
                             "Madeup": "not found as an NDA / BLA brand in Drugs@FDA"}


def test_generic_entry_prefers_sdud_for_pool_brands():
    analogs = pd.DataFrame({"brand name": ["Midbrand", "Oldbrand"], "generic / exclusivity date": ["", "2012Q3"]})
    ge = verify.GenericEntry(analogs, StubFDA())
    old, mid = StubFDA().brand_approval("Oldbrand"), StubFDA().brand_approval("Midbrand")
    assert ge(old) == ("2012-07-01", "first generic dispensed (SDUD)")   # not the 2005 ANDA
    assert ge(mid) == (None, "no generic dispensed (SDUD)")
    kept, _ = verify.check_competitors([{"brand": "Oldbrand"}], "2011-01-01", StubFDA(), ge)
    assert [k.brand for k in kept] == ["OLDBRAND"]  # generic dispensed only from 2012


def test_competitor_row_counts_what_code_confirmed():
    llm = FakeLLM({"competitors": {"competitors": [
        {"brand": b, "active_ingredient": "", "approval_year": 2000, "reason": "same disease"}
        for b in ["Midbrand", "Oldbrand", "Zepra", "Madeup"]]}})
    (row,) = extract.read_competitors(ANALOG, llm, StubFDA()).rows
    assert row["field"] == "n_competitors_at_launch" and row["value"] == "1"  # Midbrand; Zepra itself left out
    assert row["quote"] == ("[derived, verify each date] approved for the same indication before launch: "
                            "Midbrand (2008-05-01)")
    assert row["quote_check"] == "not_checked" and "dropped Madeup" in row["notes"] and "dropped Oldbrand" in row["notes"]
    assert row["source_url"].endswith("ApplNo=200001")
    assert "first indication: ZEPRA is indicated" in llm.calls[0][1] and "2011-01-01" in llm.calls[0][1]


class StubMedicaid:
    def __init__(self, first, listed=()):
        self.first, self.listed = first, set(listed) | set(first)

    def first_quarter(self, applications):
        q = [self.first[a] for a in applications if a in self.first]
        return min(q, default=None), any(a in self.listed for a in applications)


class GenericFDA:
    def __init__(self, anda="2016-11-28"):
        self.anda = anda

    def andas(self, ingredient):
        return ["A1"] if self.anda else []

    def first_anda(self, ingredient):
        return self.anda


NO_POOL = pd.DataFrame({"brand name": [], "generic / exclusivity date": []})
FANAPT = verify.Approval("FANAPT", "022192", "NDA", "ILOPERIDONE", "2009-05-06", ("TYPE 1",), ("TABLET;ORAL",))


@pytest.mark.parametrize("anda, first, listed, want", [
    ("2016-11-28", {"NDA022192": "2010Q1"}, ["ANDAA1"], (None, "ANDA approved 2016-11-28, no generic dispensed (SDUD)")),
    ("2016-11-28", {"ANDAA1": "2018Q2"}, [], ("2018-04-01", "first generic dispensed (SDUD)")),
    ("2016-11-28", {"ANDAA1": "2016Q4"}, [], ("2016-11-28", "first generic dispensed (SDUD)")),
    ("2016-11-28", {"ANDAA1": "2010Q1"}, [], ("2016-11-28", "first generic dispensed (SDUD)")),  # NDC mismatch (Gleevec)
    ("2016-11-28", {"NDA022192": "2010Q1"}, [], ("2016-11-28", "first ANDA approval (proxy; no generic NDC listed)")),
    ("2016-11-28", {}, ["ANDAA1"], ("2016-11-28", "first ANDA approval (proxy; brand not dispensed in SDUD)")),
    ("2005-01-01", {"ANDAA1": "2010Q1"}, [], ("2005-01-01", "first ANDA approval (proxy; before SDUD starts)")),
    (None, {}, [], (None, "no ANDA approved")),
])
def test_generic_entry_of_older_brands(anda, first, listed, want):
    assert verify.GenericEntry(NO_POOL, GenericFDA(anda), StubMedicaid(first, listed))(FANAPT) == want


def test_medicaid_generics_first_quarter(monkeypatch):
    ndc = pd.DataFrame({"PRODUCTNDC": ["0378-0630", "0378-0631"], "APPLICATIONNUMBER": ["ANDA1", "ANDA2"]})
    nat = pd.DataFrame({"ndc9": ["003780630"] * 2, "year": ["2019", "2018"], "quarter": ["1", "3"]})
    monkeypatch.setattr(verify.fda_tables, "load_tables", lambda: {"ndc": ndc})
    monkeypatch.setattr(verify.sdud, "load_national", lambda: nat)
    m = verify.MedicaidGenerics()
    assert m.first_quarter(["ANDA1", "ANDA2"]) == ("2018Q3", True)
    assert m.first_quarter(["ANDA2"]) == (None, True) and m.first_quarter(["ANDA9"]) == (None, False)


def test_medicaid_generics_without_sdud_files(monkeypatch, tmp_path):
    """No SDUD download on this machine: a clear message, not pandas' 'No objects to concatenate'."""
    monkeypatch.setattr(verify.fda_tables, "load_tables", lambda: {"ndc": pd.DataFrame(
        {"PRODUCTNDC": ["0378-0630"], "APPLICATIONNUMBER": ["ANDA1"]})})
    monkeypatch.setattr(verify.sdud, "SDUD", tmp_path)
    monkeypatch.setattr(verify.sdud, "load_national", lambda: pd.concat([]))
    with pytest.raises(FileNotFoundError, match="pipeline.build"):
        verify.MedicaidGenerics().first_quarter(["ANDA1"])


@pytest.mark.parametrize("classes, want", [
    (("TYPE 1",), True), (("TYPE 1/4",), True), (("EFFICACY", "TYPE 1"), True), (("TYPE 10",), False),
    (("TYPE 3",), False), (("TYPE 5",), False), (("TYPE 2/4",), False), ((), None), (("UNKNOWN",), None), (("",), None)])
def test_is_novel(classes, want):
    assert verify.is_novel(classes) is want


ER_IM = "SUSPENSION, EXTENDED RELEASE;INTRAMUSCULAR"


def test_is_long_acting():
    assert verify.is_long_acting([ER_IM]) and verify.is_long_acting(["SOLUTION, EXTENDED RELEASE;SUBCUTANEOUS"])
    for forms in ([], ["TABLET, EXTENDED RELEASE;ORAL"], ["SOLUTION;SUBCUTANEOUS"], ["TABLET;ORAL", ER_IM]):
        assert not verify.is_long_acting(forms)


def test_competitors_must_be_novel_and_in_the_same_setting():
    made = {"NOVEL": (("TYPE 1/4",), ("TABLET;ORAL",)), "REFORM": (("TYPE 3",), ("TABLET;ORAL",)),
            "DEPOT": (("TYPE 1",), (ER_IM,)), "OLD": (("UNKNOWN",), ("TABLET;ORAL",))}

    class FDA(GenericFDA):
        def brand_approval(self, brand):
            b = brand.upper()
            return verify.Approval(b, "1", "NDA", "X", "2009-01-01", *made[b])

    proposed = [{"brand": b} for b in made]
    none = lambda a: (None, "ANDA approved 2010-05-05, no generic dispensed (SDUD)")  # noqa: E731
    kept, dropped = verify.check_competitors(proposed, "2012-01-01", FDA(), none, oral=True)
    assert [k.brand for k in kept] == ["NOVEL", "OLD"]
    assert dict(dropped) == {"REFORM": "not a novel drug (Drugs@FDA TYPE 3)",
                             "DEPOT": "long-acting injectable; the analog is oral"}
    assert kept[0].note == "ANDA approved 2010-05-05, no generic dispensed (SDUD)"
    assert kept[1].note.startswith("submission class unknown")
    kept, _ = verify.check_competitors(proposed, "2012-01-01", FDA(), none)  # a self-injected analog
    assert [k.brand for k in kept] == ["DEPOT", "NOVEL", "OLD"]
    llm = FakeLLM({"competitors": {"competitors": proposed}})
    (row,) = extract.read_competitors(ANALOG, llm, FDA(), none).rows
    assert row["value"] == "2" and "check Old: submission class unknown" in row["notes"] and "dropped DEPOT" in row["notes"]


@pytest.mark.parametrize("value, rows", [("2010-09", 0), ("2010-10-27", 0), ("2010-10", 1), ("2010-10-28", 1)])
def test_launch_date_before_approval_is_not_written(tmp_path, monkeypatch, value, rows):
    monkeypatch.setattr(extract, "edgar_urls", lambda a, g: [FILING])
    gate = FakeGate(tmp_path, {FILING: ("f.html", FILING_HTML)})
    llm = FakeLLM({"launch_date": {"status": "launched", "date": value, "passage": 1,
                                   "quote": "Zepra was launched in the US in February 2011"}})
    res = extract.read_launch_date(ANALOG, gate, llm)
    assert len(res.rows) == rows and (rows or "before the FDA approval" in res.skipped[0][1])
    if rows:  # the year isn't in the quote: noted for the reviewer, not blocked
        assert "doesn't state the year" in res.rows[0]["notes"]


# --- writing ------------------------------------------------------------------------------------------------

OLD = ("analog_id,field,value,quote,source_url,source_type,extracted_by,extracted_at,approved,approved_by\r\n"
       "a_oral,line_of_therapy,any,\"x, y\",https://u,ORIG label,seed,2026-10-21,true,Gabrielle\r\n"
       "b_oral,launch_date,2015-08,q,https://v,SEC filing,seed,2026-10-21,false,\r\n")


def test_append_rows_leaves_existing_lines_untouched(tmp_path):
    path = tmp_path / "analog_evidence.csv"
    path.write_bytes(OLD.encode())
    row = extract._row("c_oral", "dosing_frequency", "once daily", "q, with comma", "https://w", "ORIG label",
                       FakeLLM(), "verbatim", "n")
    assert extract.append_rows([row], path) == 1
    lines = path.read_bytes().decode().split("\r\n")
    assert lines[0].endswith(",approved_by,quote_check,approved_at,notes")
    assert "\r\n".join(lines[1:3]) + "\r\n" == OLD.split("\r\n", 1)[1]   # old rows byte for byte
    ev = pd.read_csv(path, dtype=str, keep_default_na=False)
    assert len(ev) == 3 and ev.loc[2, "quote"] == "q, with comma" and ev.loc[2, "approved"] == "false"
    extract.append_rows([row], path)  # a second append doesn't touch the header again
    assert path.read_bytes().decode().count("quote_check") == 1


def test_loaders_read_short_older_rows(tmp_path):
    from analog_finder import io
    path = tmp_path / "analog_evidence.csv"
    path.write_bytes(OLD.encode())
    extract.append_rows([extract._row("c_oral", "line_of_therapy", "later", "q", "u", "ORIG label", FakeLLM(),
                                      "verbatim")], path)
    wide = io.load_approved_evidence(tmp_path)
    assert wide.loc["a_oral", "line_of_therapy"] == "any" and "c_oral" not in wide.index  # unapproved


# --- CLI ----------------------------------------------------------------------------------------------------

def _own_evidence(tmp_path, monkeypatch):
    """Point the scenario's reference folder at tmp_path, so the queue, the duplicate check and the approved
    evidence read the test's file, not the team's data/reference/analog_evidence.csv (whose rows change with
    every agent run and review)."""
    from analog_finder import io
    real = io.load_config

    def load_config(*args, **kwargs):
        cfg = real(*args, **kwargs)
        return {**cfg, "paths": {**cfg["paths"], "reference": tmp_path}}
    monkeypatch.setattr(io, "load_config", load_config)
    path = tmp_path / "analog_evidence.csv"
    path.write_bytes(OLD.encode())
    return path


def test_cli_with_fake_model_writes_nothing(tmp_path, monkeypatch):
    path = _own_evidence(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, "write_report", lambda report, out_dir=None: tmp_path / "report.csv")
    monkeypatch.setattr(extract, "orig_label_url", lambda appl: "")
    import io as _io
    out = _io.StringIO()
    cli.main(["--analogs", "latuda_oral", "--fields", "line_of_therapy"], out=out, gate=FakeGate(tmp_path, {}),
             llm=FakeLLM(), evidence_path=path)
    assert "Nothing written (no GEMINI_API_KEY" in out.getvalue() and path.read_bytes() == OLD.encode()


def test_cli_appends_rows(tmp_path, monkeypatch):
    path = _own_evidence(tmp_path, monkeypatch)
    url = "https://www.accessdata.fda.gov/drugsatfda_docs/label/2010/200603s000lbl.pdf"
    monkeypatch.setattr(extract, "orig_label_url", lambda appl: url)
    monkeypatch.setattr(cli, "write_report", lambda report, out_dir=None: tmp_path / "report.csv")
    gate = FakeGate(tmp_path, {url: ("latuda.txt", LABEL_TEXT)})
    llm = ScriptedLLM({"label_read": [GOOD_LABEL]})
    import io as _io
    rows, report = cli.main(["--analogs", "latuda_oral", "--fields", "line_of_therapy", "dosing_frequency"],
                            out=_io.StringIO(), gate=gate, llm=llm, evidence_path=path)
    ev = pd.read_csv(path, dtype=str, keep_default_na=False)
    assert len(ev) == 4 and set(ev.analog_id[2:]) == {"latuda_oral"} and (ev.approved[2:] == "false").all()
    assert [r[2] for r in report] == ["written", "written"]


def test_source_url_needs_one_analog():
    with pytest.raises(SystemExit):
        cli.main(["--source-url", "https://x"], gate=None, llm=FakeLLM())


# --- cost cap (--max-cost) ----------------------------------------------------------------------------------

def _labels_run(tmp_path, monkeypatch, argv, llm):
    path = _own_evidence(tmp_path, monkeypatch)
    url = "https://www.accessdata.fda.gov/drugsatfda_docs/label/2010/label.pdf"
    monkeypatch.setattr(extract, "orig_label_url", lambda appl: url)
    monkeypatch.setattr(cli, "write_report", lambda report, out_dir=None: tmp_path / "report.csv")
    import io as _io
    out = _io.StringIO()
    rows, report = cli.main(argv, out=out, gate=FakeGate(tmp_path, {url: ("label.txt", LABEL_TEXT)}), llm=llm,
                            evidence_path=path)
    return report, out.getvalue()


def test_max_cost_stops_before_the_next_analog(tmp_path, monkeypatch):
    llm = FakeLLM({"label_read": GOOD_LABEL}, cost_per_call=0.30)
    report, out = _labels_run(tmp_path, monkeypatch, ["--analogs", "latuda_oral", "rexulti_oral", "vraylar_oral",
                                                      "--fields", "dosing_frequency", "--max-cost", "0.5"], llm)
    read = [r[0] for r in report if r[2] == "not written (dry run)"]
    stopped = [r for r in report if r[2] == "not read"]
    assert len(read) == 2 and len(stopped) == 1 and stopped[0][3] == "--max-cost reached"  # 0.30, 0.60 >= 0.5, stop
    assert len(llm.calls) == 2
    costs = {r[0]: r[3] for r in report if r[2] == "cost"}
    assert costs[read[0]] == "0.3000 USD" and costs["(run)"] == "0.6000 USD" and stopped[0][0] not in costs
    assert "Run cost: 0.6000 USD (cap 0.50 USD)" in out


def test_run_cost_printed_without_a_cap(tmp_path, monkeypatch):
    report, out = _labels_run(tmp_path, monkeypatch, ["--analogs", "latuda_oral", "--fields", "dosing_frequency"],
                              FakeLLM({"label_read": GOOD_LABEL}))
    assert "Run cost: 0.0000 USD" in out and report[-1][:3] == ["(run)", "", "cost"]


def test_max_cost_needs_a_priced_model(tmp_path, monkeypatch):
    class Unpriced(FakeLLM):
        name = "gemini:unknown-model"
    with pytest.raises(SystemExit):
        _labels_run(tmp_path, monkeypatch, ["--analogs", "latuda_oral", "--max-cost", "1"], Unpriced())
    with pytest.raises(SystemExit):
        cli.main(["--analogs", "latuda_oral", "--max-cost", "0"], llm=FakeLLM())


def test_readers_set_thinking_levels(label_gate):
    gate, _ = label_gate
    llm = FakeLLM({"label_read": GOOD_LABEL})
    extract.read_label(ANALOG, gate, llm)
    assert llm.thinking == ["low"]
