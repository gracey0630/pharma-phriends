"""Review (step 12): decisions written to a copy of the evidence file, and the app pages run headless. Offline."""
from datetime import datetime

import pandas as pd
import pytest

from analog_explorer import io
from analog_explorer.research import queue, review

NOW = datetime(2026, 11, 20, 14, 5, 9)
LABEL = "https://www.accessdata.fda.gov/drugsatfda_docs/label/2010/200603s000lbl.pdf"

# An older file: the 10 original columns, then a step-11 row that widened the header. Older rows stay short.
OLD_FILE = (
    "analog_id,field,value,quote,source_url,source_type,extracted_by,extracted_at,approved,approved_by\n"
    'otezla_oral,line_of_therapy,no prior therapy required,"OTEZLA, an inhibitor of PDE4, is indicated for the '
    'treatment of adult patients with active psoriatic arthritis",https://x.gov/otezla.pdf,ORIG label,'
    "claude (Claude Code),2026-10-21,true,Gabrielle\n"
    'taltz_sc,launch_date,2016-03,"[excerpt, verify] Taltz is expected to be available\nin the coming weeks",'
    "https://www.sec.gov/a.htm,SEC filing,claude (Claude Code),2026-10-21,false,\n"
)
AGENT = ["latuda_oral,line_of_therapy,any,LATUDA is indicated for the treatment of patients with schizophrenia,"
         f"{LABEL},ORIG label,agent:gemini,2026-11-20,false,,verbatim,,",
         f"latuda_oral,dosing_frequency,once daily,The recommended starting dose is 40 mg once daily,{LABEL},"
         "ORIG label,agent:gemini,2026-11-20,false,,partial,,first 7 of 9 words match the source",
         "latuda_oral,n_competitors_at_launch,3,\"[derived, verify each date] approved for the same indication "
         "before launch: Abilify (2002-11-15), Invega (2006-12-19), Fanapt (2009-05-06)\",https://www.accessdata.fda"
         ".gov/x,derived from FDA approval history,agent:gemini,2026-11-20,false,,not_checked,,dropped Zyprexa: "
         "generic entry 2011-10-24"]


@pytest.fixture
def evfile(tmp_path):
    p = tmp_path / "analog_evidence.csv"
    header = "analog_id,field,value,quote,source_url,source_type,extracted_by,extracted_at,approved,approved_by," \
             "quote_check,approved_at,notes"
    body = OLD_FILE.split("\n", 1)[1]
    p.write_text(header + "\n" + body + "\n".join(AGENT) + "\n", encoding="utf-8")
    return p


def rec(path, analog_id, field):
    ev = review.load(path)
    return ev[(ev.analog_id == analog_id) & (ev.field == field)].iloc[0].to_dict()


def decide(path, analog_id, field, decision, **kw):
    r = rec(path, analog_id, field)
    kw.setdefault("now", NOW)
    return review.decide(path, r["row"], r["fingerprint"], decision, kw.pop("reviewer", "Joshua"), **kw)


def lines(path):
    return path.read_bytes().split(b"\n")


# --- loading and order -------------------------------------------------------------------------------------------

def test_load_reads_status_and_short_rows(evfile):
    ev = review.load(evfile)
    assert list(ev.status) == ["approved", "waiting", "waiting", "waiting", "waiting"]
    assert ev.loc[0, "quote_check"] == "" and ev.loc[0, "notes"] == ""          # short row: blank new columns
    assert "\n" in ev.loc[1, "quote"]                                             # a quoted line break survives
    assert review.counts(ev) == {"waiting": 4, "approved": 1, "rejected": 0}
    assert review.status(" TRUE ") == "approved" and review.status("Rejected") == "rejected"
    assert review.status("false") == review.status("") == "waiting"


def test_review_order_follows_queue_priority_then_field(evfile):
    ev = review.load(evfile)
    got = review.to_review(ev, {"latuda_oral": 1, "taltz_sc": 3})
    assert list(zip(got.analog_id, got.field)) == [
        ("latuda_oral", "line_of_therapy"), ("latuda_oral", "n_competitors_at_launch"),
        ("latuda_oral", "dosing_frequency"), ("taltz_sc", "launch_date")]
    assert list(review.to_review(ev).analog_id) == ["latuda_oral"] * 3 + ["taltz_sc"]  # no order: by analog


def test_needs_source_check():
    assert not review.needs_source_check("line_of_therapy", "verbatim")
    assert review.needs_source_check("dosing_frequency", "partial")
    assert review.needs_source_check("line_of_therapy", "")                       # older rows: never checked
    assert review.needs_source_check("launch_date", "verbatim")                   # not a label quote
    assert review.needs_source_check("n_competitors_at_launch", "not_checked")


# --- approving ---------------------------------------------------------------------------------------------------

def test_approve_saves_it_and_keeps_every_other_line(evfile):
    before = lines(evfile)
    out = decide(evfile, "latuda_oral", "line_of_therapy", "approve")
    after = lines(evfile)
    assert len(after) == len(before)
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    assert changed == [4]                                                         # header + 2 old lines (one spans 2)
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    assert (r["approved"], r["approved_by"], r["approved_at"]) == ("true", "Joshua", "2026-11-20T14:05:09")
    assert r["notes"] == "" and out["value"] == "any"
    assert io.load_approved_evidence(evfile.parent).loc["latuda_oral", "line_of_therapy"] == "any"


def test_editing_a_value_records_what_it_was(evfile):
    decide(evfile, "latuda_oral", "line_of_therapy", "approve", value="Later", note="label says after one drug")
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    assert r["value"] == "later" and r["quote_check"] == "verbatim"
    assert r["notes"] == "edited by Joshua: value was 'any'; Joshua: label says after one drug"


def test_line_of_therapy_must_be_a_category(evfile):
    before = evfile.read_bytes()
    with pytest.raises(review.ReviewError, match="must be one of"):
        decide(evfile, "latuda_oral", "line_of_therapy", "approve", value="second line")
    assert evfile.read_bytes() == before


def test_partial_quote_needs_the_tick_and_records_it(evfile):
    with pytest.raises(review.ReviewError, match="isn't verbatim"):
        decide(evfile, "latuda_oral", "dosing_frequency", "approve")
    decide(evfile, "latuda_oral", "dosing_frequency", "approve", checked=True)
    r = rec(evfile, "latuda_oral", "dosing_frequency")
    assert r["approved"] == "true"
    assert r["notes"] == "first 7 of 9 words match the source; source checked by Joshua"


def test_competitor_count_needs_the_tick(evfile):
    with pytest.raises(review.ReviewError, match="aren't label quotes"):
        decide(evfile, "latuda_oral", "n_competitors_at_launch", "approve")
    decide(evfile, "latuda_oral", "n_competitors_at_launch", "approve", value="2", checked=True)
    r = rec(evfile, "latuda_oral", "n_competitors_at_launch")
    assert r["value"] == "2" and r["notes"].startswith("dropped Zyprexa")
    assert "edited by Joshua: value was '3'" in r["notes"] and "source checked by Joshua" in r["notes"]


def test_edited_quote_is_unchecked_and_then_needs_the_tick(evfile):
    with pytest.raises(review.ReviewError):
        decide(evfile, "latuda_oral", "line_of_therapy", "approve", quote="LATUDA is indicated for schizophrenia")
    decide(evfile, "latuda_oral", "line_of_therapy", "approve", quote="LATUDA is indicated for schizophrenia",
           checked=True)
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    assert r["quote_check"] == "not_checked" and "quote edited by Joshua" in r["notes"]


def test_unreadable_dosing_is_noted(evfile):
    decide(evfile, "latuda_oral", "dosing_frequency", "approve", value="as directed", checked=True)
    assert "frequency not machine-readable" in rec(evfile, "latuda_oral", "dosing_frequency")["notes"]


def test_old_short_file_gains_the_new_columns(tmp_path):
    p = tmp_path / "analog_evidence.csv"
    p.write_text(OLD_FILE, encoding="utf-8")
    before = lines(p)
    decide(p, "taltz_sc", "launch_date", "approve", checked=True)
    after = lines(p)
    assert after[0] == before[0] + b",quote_check,approved_at,notes"
    assert after[1] == before[1]                                                  # the approved row: untouched
    assert len(after) == len(before)                                              # the quoted line break stays
    r = rec(p, "taltz_sc", "launch_date")
    assert "\n" in r["quote"] and r["approved"] == "true"


# --- rejecting ---------------------------------------------------------------------------------------------------

def test_reject_needs_a_reason_and_is_recorded(evfile):
    with pytest.raises(review.ReviewError, match="reason"):
        decide(evfile, "taltz_sc", "launch_date", "reject")
    with pytest.raises(review.ReviewError, match="note"):
        decide(evfile, "taltz_sc", "launch_date", "reject", reason="other")
    decide(evfile, "taltz_sc", "launch_date", "reject", reason="a forecast, not a launch", note="says expected")
    r = rec(evfile, "taltz_sc", "launch_date")
    assert (r["approved"], r["status"], r["approved_by"]) == ("rejected", "rejected", "Joshua")
    assert r["notes"] == "rejected by Joshua: a forecast, not a launch (says expected)"
    assert r["value"] == "2016-03"                                                # the agent's reading is kept


def test_rejected_item_goes_back_to_todo_and_is_never_used(evfile, finder_tables):
    decide(evfile, "latuda_oral", "line_of_therapy", "reject", reason="value doesn't match the quote")
    ev = io.load_evidence(evfile.parent)
    assert "latuda_oral" not in io.load_approved_evidence(evfile.parent).index or pd.isna(
        io.load_approved_evidence(evfile.parent).loc["latuda_oral", "line_of_therapy"])
    rows = ev[ev.analog_id == "latuda_oral"].copy()
    rows["analog_id"] = "o01_oral"                                                # a usable analog of the fixtures
    tables = dict(finder_tables)
    tables["candidate_pool"] = tables["candidate_pool"].assign(application_number="NDA200000")  # as in test_queue
    q = queue.build_queue(tables, rows, analogs=["o01_oral"], sources=[])
    st = q.set_index("field").status
    assert st["line_of_therapy"] == "todo"                                        # rejected: read again
    assert st["dosing_frequency"] == "pending_review"                             # still waiting


# --- refusals ----------------------------------------------------------------------------------------------------

def test_decided_rows_are_read_only(evfile):
    r = rec(evfile, "otezla_oral", "line_of_therapy")
    with pytest.raises(review.ReviewError, match="already decided"):
        review.decide(evfile, r["row"], r["fingerprint"], "reject", "Joshua", reason="other", note="x")


def test_stale_page_is_refused(evfile):
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    decide(evfile, "latuda_oral", "dosing_frequency", "approve", checked=True)   # another row: fingerprint holds
    review.decide(evfile, r["row"], r["fingerprint"], "approve", "Joshua", now=NOW)
    r2 = rec(evfile, "latuda_oral", "n_competitors_at_launch")
    text = evfile.read_text().replace(",3,\"[derived", ",4,\"[derived")              # someone else edits that row
    evfile.write_text(text)
    before = evfile.read_bytes()
    with pytest.raises(review.ReviewError, match="changed since"):
        review.decide(evfile, r2["row"], r2["fingerprint"], "approve", "Joshua", checked=True)
    assert evfile.read_bytes() == before


def test_name_is_required(evfile):
    with pytest.raises(review.ReviewError, match="name"):
        decide(evfile, "latuda_oral", "line_of_therapy", "approve", reviewer="  ")


def test_crlf_file_keeps_its_line_endings(tmp_path):
    p = tmp_path / "analog_evidence.csv"
    p.write_bytes(OLD_FILE.replace("\n", "\r\n").encode())
    decide(p, "taltz_sc", "launch_date", "reject", reason="a forecast, not a launch")
    raw = p.read_bytes()
    assert raw.count(b"\r\n") == OLD_FILE.count("\n") and b"\n" not in raw.replace(b"\r\n", b"")


def test_spreadsheet_approval_still_counts(evfile):
    text = evfile.read_text().replace(f"agent:gemini,2026-11-20,false,,verbatim", "agent:gemini,2026-11-20,true,Grace,verbatim", 1)
    evfile.write_text(text)
    assert rec(evfile, "latuda_oral", "line_of_therapy")["status"] == "approved"
    assert io.load_approved_evidence(evfile.parent).loc["latuda_oral", "line_of_therapy"] == "any"


# --- the review page, headless (other pages: test_app.py) ------------------------------------------------------

def open_row(run_app, evfile, analog, field, **session):
    """The review page filtered down to one waiting row, so its form is the one shown."""
    at = run_app("views/review.py", evfile, **session)
    at.text_input(key="analog").set_value(analog)
    at.multiselect(key="fields").set_value([field])
    return at.run()


def test_review_page_lists_the_waiting_rows(run_app, evfile):
    at = run_app("views/review.py", evfile)
    assert not at.exception
    assert len(at.radio[0].options) == 4                                           # the 4 waiting rows
    assert len(read_forms(at)) == 1                                                # one row open at a time


def test_review_page_approves_a_row(run_app, evfile):
    at = open_row(run_app, evfile, "latuda", "line_of_therapy", reviewer="Joshua")
    row = rec(evfile, "latuda_oral", "line_of_therapy")["row"]
    at.button(key=f"approve-{row}").click().run()
    assert not at.exception and not at.error
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    assert (r["status"], r["approved_by"], r["value"]) == ("approved", "Joshua", "any")
    assert "Approved: latuda_oral" in at.toast[0].value
    assert "No reads match" in at.info[0].value                                    # the filter has nothing left


def test_review_page_rejects_with_a_reason(run_app, evfile):
    at = open_row(run_app, evfile, "taltz", "launch_date", reviewer="Joshua")
    row = rec(evfile, "taltz_sc", "launch_date")["row"]
    at.selectbox(key=f"reason-{row}").set_value("a forecast, not a launch")
    at.button(key=f"reject-{row}").click().run()
    assert not at.exception and not at.error
    assert rec(evfile, "taltz_sc", "launch_date")["status"] == "rejected"


def test_review_page_decisions_need_a_name(run_app, evfile):
    at = open_row(run_app, evfile, "taltz", "launch_date")
    row = rec(evfile, "taltz_sc", "launch_date")["row"]
    assert at.button(key=f"approve-{row}").disabled and at.button(key=f"reject-{row}").disabled
    assert rec(evfile, "taltz_sc", "launch_date")["status"] == "waiting"


# --- PR #16 review follow-ups ------------------------------------------------------------------------------------

@pytest.mark.parametrize("field, quote, forecast", [
    ("launch_date", "[excerpt, verify] Celgene planned to launch the drug in March 2014", True),
    ("launch_date", "SKYRIZI is expected to be commercially available in the U.S. in early May", True),
    ("launch_date", "BMS plans to launch Sotyktu later this month", True),
    ("launch_date", "In addition, we recently launched Taltz in the U.S.", False),
    ("launch_date", "[excerpt, verify] Taltz launched in the U.S. in March 2016", False),    # the tag isn't a cue
    ("launch_date", "IBRANCE is available to order immediately through select specialty pharmacies", False),
    ("launch_date", "the company's explanation of the planet", False),               # whole words only
    ("launch_date", "SOTYKTU will be available in the U.S. by the end of September", True),
    ("launch_date", "The company anticipates launching the drug in the first quarter", True),
    ("launch_date", "Launch is anticipated in early 2019", True),
    ("launch_date", "The product is scheduled to launch in April", True),
    ("launch_date", "Lilly intends to make Taltz available within weeks", True),
    ("launch_date", "We intend to launch in the second quarter", True),
    ("launch_date", "The company is planning to launch next month", True),
    ("launch_date", "Taltz launched as planned in April 2016", False),              # "plan" only in its future sense
    ("launch_date", "The drug is now available in pharmacies nationwide", False),
    ("dosing_frequency", "patients are expected to take one tablet daily", False),  # launch dates only
])
def test_is_forecast(field, quote, forecast):
    assert review.is_forecast(field, quote) is forecast


@pytest.mark.parametrize("url, out", [
    ("https://www.sec.gov/a.htm", "https://www.sec.gov/a.htm"),
    ("https://example.com/release (2017).htm", "https://example.com/release%20%282017%29.htm"),
    ("https://example.com/a[1]/b).htm", "https://example.com/a%5B1%5D/b%29.htm"),
    ("javascript:alert(1)", ""),
    ("", ""),
])
def test_link_is_safe_in_markdown(url, out):
    assert review.link(url) == out


def test_review_page_warns_on_a_forecast_launch_date(run_app, evfile):
    at = open_row(run_app, evfile, "taltz", "launch_date", reviewer="Joshua")
    forecasts = [w.value for w in at.warning if "reads like a forecast" in w.value]
    assert len(forecasts) == 1 and review.FORECAST_REASON in forecasts[0]   # taltz_sc's "[excerpt, verify] ... expected"
    assert '("expected")' in forecasts[0] and "excerpt" not in forecasts[0].lower()   # the words, not the reader's tag
    at = open_row(run_app, evfile, "latuda", "line_of_therapy", reviewer="Joshua")
    assert not [w for w in at.warning if "reads like a forecast" in w.value]


def read_forms(at):
    """The open read's decision form (not the agent box's run form)."""
    return [f for f in at.get("form") if "agent-run" not in f.proto.form.form_id]


def html(at):
    return [e.proto.body for e in at.get("html")]


def test_review_page_link_with_parentheses(run_app, evfile):
    text = evfile.read_text().replace("https://www.sec.gov/a.htm", "https://www.sec.gov/a (1).htm")
    evfile.write_text(text)
    at = open_row(run_app, evfile, "taltz", "launch_date")
    assert any('href="https://www.sec.gov/a%20%281%29.htm"' in h for h in html(at))
    evfile.write_text(text.replace("https://www.sec.gov/a (1).htm", "javascript:alert(1)"))
    at = open_row(run_app, evfile, "taltz", "launch_date")
    assert not any("javascript:" in h for h in html(at))                            # shown as text, not a link


def test_review_page_opens_the_first_row_when_a_filter_hides_the_open_one(run_app, evfile):
    """The PR #18 fix for the old paged list (a page number past the end), on the new list: the open read moves to
    the first read the filter leaves."""
    at = open_row(run_app, evfile, "latuda", "dosing_frequency", reviewer="Joshua")
    dosing = rec(evfile, "latuda_oral", "dosing_frequency")["row"]
    assert at.session_state["review_current"] == dosing
    at.multiselect(key="fields").set_value(["line_of_therapy"]).run()
    assert not at.exception
    assert at.session_state["review_current"] == rec(evfile, "latuda_oral", "line_of_therapy")["row"]
    assert len(read_forms(at)) == 1


def test_analogs_csv_takes_approved_values_only(evfile):
    from pipeline.build import approved_label_reads
    ev = review.load(evfile)
    assert approved_label_reads(ev).loc["otezla_oral", "line_of_therapy"] == "no prior therapy required"
    assert "taltz_sc" not in approved_label_reads(ev).index                       # its launch date is waiting
    # a newer waiting row doesn't replace the approved value; a newer approved one does
    newer = "otezla_oral,line_of_therapy,later,OTEZLA is indicated for...,https://x.gov/otezla.pdf,ORIG label," \
            "agent:gemini,2026-11-24,{},,verbatim,,"
    evfile.write_text(evfile.read_text() + newer.format("false") + "\n")
    assert approved_label_reads(review.load(evfile)).loc["otezla_oral", "line_of_therapy"] == \
        "no prior therapy required"
    evfile.write_text(evfile.read_text() + newer.format("true") + "\n")
    assert approved_label_reads(review.load(evfile)).loc["otezla_oral", "line_of_therapy"] == "later"


# --- UI follow-ups from the PR #21 review: the source up front, undoing a quote edit ------------------------------

def test_an_agent_reader_shows_as_its_model_name():
    from analog_explorer.app import ui
    assert ui.reader_name("agent:gemini:gemini-4-hydrogen") == "gemini-4-hydrogen"
    assert ui.reader_name("claude (Claude Code)") == "claude (Claude Code)"   # a person or a named tool: as written


def test_review_page_has_an_open_source_button_and_the_reader(run_app, evfile):
    at = open_row(run_app, evfile, "taltz", "launch_date", reviewer="Joshua")
    [button] = at.get("link_button")
    assert button.proto.label == "Open source" and button.proto.url == "https://www.sec.gov/a.htm"
    assert button.proto.type == "primary"                       # a launch date: opening the source is the check
    assert any("Read by <b>claude (Claude Code)</b> on 2026-10-21" in h for h in html(at))
    at = open_row(run_app, evfile, "latuda", "line_of_therapy", reviewer="Joshua")
    assert at.get("link_button")[0].proto.type == "secondary"   # a label quote: checked against its quote first


def test_review_page_without_a_usable_link_says_so(run_app, evfile):
    evfile.write_text(evfile.read_text().replace("https://www.sec.gov/a.htm", "javascript:alert(1)"))
    at = open_row(run_app, evfile, "taltz", "launch_date")
    assert not at.get("link_button")
    assert any("No usable source link" in m.value for m in at.markdown)


def test_review_page_resets_an_edited_quote(run_app, evfile):
    at = open_row(run_app, evfile, "latuda", "line_of_therapy", reviewer="Joshua")
    row = rec(evfile, "latuda_oral", "line_of_therapy")["row"]
    original = rec(evfile, "latuda_oral", "line_of_therapy")["quote"]
    at.text_area(key=f"quote-{row}-0").set_value("LATUDA is indicated for something else")
    at.button(key=f"reset-quote-{row}").click().run()
    assert not at.exception
    assert at.text_area(key=f"quote-{row}-1").value == original
    at.button(key=f"approve-{row}").click().run()
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    assert r["status"] == "approved" and r["quote"] == original and r["quote_check"] == "verbatim"


def test_review_page_edited_verbatim_quote_can_be_ticked_and_approved(run_app, evfile):
    """A verbatim quote needs no tick, but an edited one does (review.decide). The form doesn't redraw before it's
    submitted, so the tick sits under the quote box, where the edit is made (2026-12-13: there was no box to tick)."""
    at = open_row(run_app, evfile, "latuda", "line_of_therapy", reviewer="Joshua")
    row = rec(evfile, "latuda_oral", "line_of_therapy")["row"]
    assert not [c for c in at.checkbox if c.key == f"checked-{row}"]                  # verbatim: no tick in the form
    edited = "LATUDA is indicated for the treatment of adult patients with schizophrenia"
    at.text_area(key=f"quote-{row}-0").set_value(edited)
    at.button(key=f"approve-{row}").click().run()
    assert [e.value for e in at.error] and rec(evfile, "latuda_oral", "line_of_therapy")["status"] == "waiting"
    at.checkbox(key=f"checked-edit-{row}").check()
    at.button(key=f"approve-{row}").click().run()
    assert not at.exception and not at.error
    r = rec(evfile, "latuda_oral", "line_of_therapy")
    assert r["status"] == "approved" and r["quote"] == edited and r["quote_check"] == "not_checked"


# --- tags and notes as the reviewer sees them (team feedback, 2026-12-09) ----------------------------------------

@pytest.mark.parametrize("quote, tags, text", [
    ("[derived, verify each date] approved for the same indication before launch: Abilify (2002-11-15)",
     ["derived", "verify each date"], "approved for the same indication before launch: Abilify (2002-11-15)"),
    ("[excerpt, verify] Taltz is expected to be available", ["excerpt", "verify"], "Taltz is expected to be available"),
    ("LATUDA is indicated for schizophrenia [see Clinical Studies]", [],
     "LATUDA is indicated for schizophrenia [see Clinical Studies]"),
    ("", [], ""),
])
def test_split_tags(quote, tags, text):
    assert review.split_tags(quote) == (tags, text)


def test_reviewer_notes_leave_out_the_paid_label_checks():
    notes = ("suggested by 2 searches and the model, checked in Drugs@FDA; 2 paid label checks; check Fanapt: ANDA "
             "approved 2016-11-28, no generic dispensed (SDUD)")
    assert review.reviewer_notes(notes) == [
        "suggested by 2 searches and the model, checked in Drugs@FDA",
        "check Fanapt: ANDA approved 2016-11-28, no generic dispensed (SDUD)"]
    assert review.reviewer_notes("1 paid label check") == [] and review.reviewer_notes("") == []


def test_review_page_shows_the_tags_as_badges_not_in_the_quote(run_app, evfile):
    """The derived count's tags: the source badge says "Derived from ...", "Verify each date" is an action badge in
    the accent colour, and the quote starts at its words."""
    with open(evfile, "a", encoding="utf-8") as f:
        f.write("lybalvi_oral,n_competitors_at_launch,1,\"[derived, verify each date] approved for the same indication "
                "before launch: Caplyta (2019-12-20)\",https://www.accessdata.fda.gov/y,derived from FDA approval "
                "history and labels,agent:gemini,2026-12-08,false,,not_checked,,\"suggested by 2 searches; 1 paid "
                "label checks\"\n")
    at = open_row(run_app, evfile, "lybalvi", "n_competitors_at_launch")
    assert not at.exception
    badges = {b.proto.body for b in at.markdown if "color-badge" in str(b.proto.body) or ":" in str(b.proto.body)}
    text = " ".join(badges)
    assert "Derived from FDA approval history and labels" in text
    assert ":primary-badge[:material/task_alt: Verify each date]" in text
    assert "[Derived]" not in text                                                  # folded into the source badge
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "<blockquote>approved for the same indication before launch: Caplyta" in html
    assert "paid label check" not in html and "suggested by 2 searches" in html


# --- running the Label Research Agent from the review page (Team files only) ------------------------------------

class PricedModel:
    """A stand-in for Gemini with a price: enough for the page to offer the run (cli.main is replaced)."""
    name, priced = "gemini-test", True


def run_button(at):
    [button] = [b for b in at.button if b.label == "Run the agent"]
    return button


@pytest.fixture
def fake_agent(monkeypatch):
    """research.__main__.main replaced: records its options and appends one waiting read, as a run would."""
    from analog_explorer.app import state
    from analog_explorer.research import __main__ as cli, extract
    seen = {}

    def main(argv, out, llm, evidence_path):
        seen.update(argv=argv, llm=llm, path=evidence_path)
        print("  rexulti_oral  dosing_frequency  written", file=out)
        extract.append_rows([{"analog_id": "rexulti_oral", "field": "dosing_frequency", "value": "once daily",
                              "quote": "once daily", "approved": "false"}], evidence_path)
        return [{}], []
    monkeypatch.setattr(cli, "main", main)
    monkeypatch.setattr(state, "env", lambda k, default=None: {"SEC_USER_AGENT": "test"}.get(k, default))
    return seen


def test_agent_run_needs_team_files_a_model_and_a_name(run_app, evfile, fake_agent):
    at = run_app("views/review.py", evfile, reviewer="Joshua")                       # Demo data
    assert not at.exception and run_button(at).disabled
    assert any("Team files only" in c.value for c in at.caption)
    at = run_app("views/review.py", evfile, reviewer="Joshua", data_mode="live")    # no key, no model
    assert run_button(at).disabled and any("AI model key" in c.value for c in at.caption)
    at = run_app("views/review.py", evfile, data_mode="live", agent_llm=PricedModel())  # no name
    assert run_button(at).disabled and any("your name" in c.value for c in at.caption)
    assert not fake_agent


def test_agent_run_appends_waiting_reads_and_shows_the_log(run_app, evfile, fake_agent):
    before = review.counts(review.load(evfile))["waiting"]
    old = evfile.read_bytes()
    at = run_app("views/review.py", evfile, reviewer="Joshua", data_mode="live", agent_llm=PricedModel())
    assert not run_button(at).disabled
    at = run_button(at).click().run()
    assert not at.exception
    assert fake_agent["argv"] == ["--scenario", "torevia", "--limit", "3", "--max-cost", "1.00", "--fields",
                                  *queue.FIELDS]
    assert fake_agent["path"] == evfile and isinstance(fake_agent["llm"], PricedModel)
    assert evfile.read_bytes().startswith(old)                                         # appended, nothing changed
    assert review.counts(review.load(evfile))["waiting"] == before + 1
    assert [s.value for s in at.success] == ["1 new read waiting for review."]
    [log] = [c.value for c in at.code if "Started by Joshua" in c.value]
    assert "python -m analog_explorer.research --scenario torevia" in log and "rexulti_oral" in log


def test_agent_run_one_at_a_time_and_launch_dates_need_sec_user_agent(run_app, evfile, fake_agent, monkeypatch):
    from analog_explorer.app import state
    state.AGENT_LOCK.acquire()
    try:
        at = run_app("views/review.py", evfile, reviewer="Joshua", data_mode="live", agent_llm=PricedModel())
        at = run_button(at).click().run()
    finally:
        state.AGENT_LOCK.release()
    assert [e.value for e in at.error] == ["The agent is already running in another window. Try again when it's "
                                           "done."] and not fake_agent
    monkeypatch.setattr(state, "env", lambda k, default=None: default)
    at = run_app("views/review.py", evfile, reviewer="Joshua", data_mode="live", agent_llm=PricedModel())
    assert any("Launch dates aren't set up" in c.value for c in at.caption)
    run_button(at).click().run()
    assert "launch_date" not in fake_agent["argv"]
