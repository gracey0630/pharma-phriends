"""Typical-drug curve, backtest and memo PDF on the fixture tables, offline."""
import io as stdio

import numpy as np
import pandas as pd
import pytest
from pypdf import PdfReader

from analog_explorer import backtest, evaluate, io, memo
from analog_explorer.finder import curve
from analog_explorer.tests.conftest import FINDER_USABLE_ORAL


@pytest.fixture
def cfg():
    return io.load_config()


# --- typical-drug curve -----------------------------------------------------------------------------------------

def test_typical_curve_is_the_median_of_usable_analogs_in_the_route_group(finder_tables):
    t = curve.typical_curve(finder_tables, "oral")
    assert list(t.columns) == curve.TYPICAL_COLUMNS and list(t.quarter) == list(range(21))
    lc = finder_tables["launch_curves"]
    q5 = lc[lc.analog_id.isin(FINDER_USABLE_ORAL) & (lc.q_since_launch == 5)].share_of_peak
    row = t.set_index("quarter").loc[5]
    assert row.typical_share_of_peak == pytest.approx(q5.median(), abs=1e-4) and row.n_analogs == 12
    assert row.p25 <= row.typical_share_of_peak <= row.p75
    assert t.set_index("quarter").n_analogs[13] == 11         # o04 is provisional from Q13: dropped there


def test_typical_curve_leaves_out_other_routes_unusable_and_excluded(finder_tables):
    with_all = curve.typical_curve(finder_tables, "oral").set_index("quarter")
    without = curve.typical_curve(finder_tables, "oral", exclude=["o01_oral"]).set_index("quarter")
    assert (with_all.n_analogs - without.n_analogs).loc[0] == 1
    sc = curve.typical_curve(finder_tables, "sc").set_index("quarter")
    assert sc.n_analogs.max() == 1                               # s01 only; late/gen/thin are never in


def test_typical_curve_matches_the_evaluation_baseline(finder_tables):
    actual = evaluate.actual_curves(finder_tables)
    base, _ = evaluate.baselines("o03_oral", actual, finder_tables["analog_features"])
    t = curve.typical_curve(finder_tables, "oral", exclude=["o03_oral"]).set_index("quarter")
    np.testing.assert_allclose(t.typical_share_of_peak.loc[0:12].to_numpy(), base["all_analog_median"].to_numpy(), atol=1e-4)


# --- backtest -----------------------------------------------------------------------------------------------------

def test_backtest_holds_the_analog_out_and_equals_its_evaluation_row(finder_tables, cfg):
    b = backtest.run("o03_oral", finder_tables, cfg)
    assert "o03_oral" not in set(b.candidates.analog_id) and "o03_oral" not in b.confirmed
    assert len(b.confirmed) == cfg["top_k"] and b.weights.weight.sum() == pytest.approx(1)
    assert set(b.confirmed) >= {"o01_oral", "o02_oral"}         # the schizophrenia analogs rank first
    row = evaluate.run(finder_tables, cfg, analogs=["o03_oral"]).iloc[0]
    assert b.error_finder == pytest.approx(row[f"error_{cfg['embedder']}_hybrid"])
    assert b.error_typical == pytest.approx(row.error_all_analog_median)
    assert b.actual.loc[0] == pytest.approx(1 / 12, abs=1e-4)   # o03's own curve (k=2: (q+1)/(10+k))


def test_backtest_refuses_an_analog_it_cant_score(finder_tables, cfg):
    assert "thin_oral" not in backtest.choices(finder_tables)
    with pytest.raises(ValueError, match="can't be backtested"):
        backtest.run("thin_oral", finder_tables, cfg)


def test_backtest_cli_prints_the_picks_and_both_gaps(finder_tables, cfg, monkeypatch):
    monkeypatch.setattr(io, "load_tables", lambda *a, **k: finder_tables)
    out = stdio.StringIO()
    backtest.main(["o03_oral"], out=out)
    text = out.getvalue()
    assert "Othree (o03_oral), held out" in text and "Oone" in text and "typical drug" in text


# --- memo PDF -----------------------------------------------------------------------------------------------------

def _memo_inputs(finder_tables, **over):
    b = backtest.run("o03_oral", finder_tables, io.load_config())
    names = b.candidates.set_index("analog_id").drug_name
    sim = b.scores.set_index("analog_id")
    conf = pd.DataFrame([{"drug_name": names[a], "rank": int(sim["rank"][a]), "similarity": sim.similarity[a],
                          "weight": b.weights.set_index("analog_id").weight[a], "launch": "2015Q1",
                          "alike": ["Same ATC 4 class: Other antipsychotics"]} for a in b.confirmed])
    lc = finder_tables["launch_curves"]
    lines = lc[lc.analog_id.isin(b.confirmed)].assign(drug_name=lambda d: d.analog_id.map(names))
    kw = dict(drug="Tgt", scenario="test", profile=[("Indication", "schizophrenia in adults")], confirmed=conf,
              rejected=pd.DataFrame([{"drug_name": "Ofive", "rank": 6, "reason": "different indication"}]),
              curve=b.predicted, typical=b.typical, lines=lines[["drug_name", "q_since_launch", "share_of_peak"]],
              evidence=[("Oone", "Line of therapy", "any", "OONE is indicated for schizophrenia.",
                         "https://www.accessdata.fda.gov/x.pdf")],
              caveats=curve.caveats(True), prepared_by="Grace", prepared_on="2026-12-02", data_label="Demo data")
    kw.update(over)
    return memo.MemoInputs(**kw)


def test_memo_is_a_pdf_with_every_section(finder_tables):
    pdf = memo.build_pdf(_memo_inputs(finder_tables))
    assert pdf[:5] == b"%PDF-"
    r = PdfReader(stdio.BytesIO(pdf))
    text = " ".join(p.extract_text() for p in r.pages)
    for s in ["Tgt: launch analogs and uptake trajectory", "Prepared by Grace", "Demo data", "The drug",
              "Uptake curve", "Year 3 (Q12)", "Typical drug", "Analog set (5 confirmed)", "Oone",
              "Considered and rejected", "different indication", "Label evidence (approved)",
              "OONE is indicated for schizophrenia.", "Read before using", "leave-one-out"]:
        assert s in text, s
    first = r.pages[0].extract_text()                                  # the caveats come first, before the numbers
    assert "leave-one-out" in first and first.index("Read before using") < first.index("The drug")
    links = [a.get_object()["/A"]["/URI"] for p in r.pages for a in (p.get("/Annots") or [])]
    assert "https://www.accessdata.fda.gov/x.pdf" in links


def test_memo_without_evidence_or_rejections_says_so(finder_tables):
    m = _memo_inputs(finder_tables, evidence=[], rejected=pd.DataFrame(columns=["drug_name", "rank", "reason"]))
    text = " ".join(p.extract_text() for p in PdfReader(stdio.BytesIO(memo.build_pdf(m))).pages)
    assert "No approved label reads" in text and "Considered and rejected" not in text


def test_memo_accuracy_note_follows_use_evidence(finder_tables):
    """decisions.md 2026-12-13: with evidence on, the memo gives the step 15 result for label-read matching."""
    def text(on):
        pdf = memo.build_pdf(_memo_inputs(finder_tables, use_evidence=on))
        return " ".join(p.extract_text() for p in PdfReader(stdio.BytesIO(pdf)).pages).replace("\n", " ")
    note = "that didn't measurably change accuracy"                                  # the note, not the caveat
    assert note in text(True)
    assert note not in text(False) and "are the next test" in text(False)


def test_memo_flows_onto_more_pages_when_long(finder_tables):
    many = [("Oone", "Line of therapy", "any", "quote " * 60, "") for _ in range(30)]
    r = PdfReader(stdio.BytesIO(memo.build_pdf(_memo_inputs(finder_tables, evidence=many))))
    assert len(r.pages) >= 3
