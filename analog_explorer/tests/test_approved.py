"""Two approved rows for one analog and field: every reader takes the same one (pipeline.common.latest_approved)."""
import pandas as pd
import pytest

from analog_explorer import io
from pipeline import build, curves, features
from pipeline.common import PROCESSED, latest_approved

COLS = ["analog_id", "field", "value", "quote", "source_url", "source_type", "extracted_by", "extracted_at",
        "approved", "approved_by", "quote_check", "approved_at", "notes"]


def evidence(*rows, field="line_of_therapy"):
    """rows: (value, approved, approved_at), in file order."""
    return pd.DataFrame([["a_oral", field, v, "q", "u", "ORIG label", "x", "2026-11-01", ok, "J", "", at, ""]
                         for v, ok, at in rows], columns=COLS)


CASES = [
    ([("later", "true", "2026-11-28T10:00:00"), ("any", "true", "2026-11-25T10:00:00")], "later"),  # not file order
    ([("later", "true", "2026-11-25T10:00:00"), ("any", "true", "2026-11-28T10:00:00")], "any"),
    ([("later", "true", "2026-11-28T10:00:00"), ("any", "true", "")], "later"),             # no stamp = oldest
    ([("later", "true", ""), ("any", "true", "")], "any"),                                  # tie: later in the file
    ([("later", "true", "2026-11-28T10:00:00"), ("any", "true", "2026-11-25")], "later"),   # date and date-time mixed
    ([("any", "true", "2026-11-25"), ("later", "true", "2026-11-28T10:00:00")], "later"),
    ([("later", "TRUE ", "2026-11-25"), ("any", "false", ""), ("first", "rejected", "2026-11-29")], "later"),
]


@pytest.mark.parametrize("rows, want", CASES)
def test_analogs_csv_and_the_finder_agree(tmp_path, rows, want):
    ev = evidence(*rows)
    assert list(latest_approved(ev).value) == [want]
    assert build.approved_label_reads(ev).loc["a_oral", "line_of_therapy"] == want
    ev.to_csv(tmp_path / "analog_evidence.csv", index=False)
    assert io.load_approved_evidence(tmp_path).loc["a_oral", "line_of_therapy"] == want


def test_launch_quarter_uses_the_same_rule():
    ev = evidence(("2015-02", "true", "2026-11-28T10:00:00"), ("2016-08", "true", "2026-11-25T10:00:00"),
                  field="launch_date")
    pool = pd.DataFrame({"analog_id": ["a_oral"], "approval_date": ["2015-01-01"]})
    quarterly = pd.DataFrame({"analog_id": ["a_oral"], "metric": ["trx"], "period": ["2015Q3"], "value": [5]})
    assert curves.launch_quarters(pool, quarterly, ev).loc["a_oral", "launch_quarter"] == "2015Q1"


def test_analog_features_uses_the_same_rule():
    """The real build on the committed tables, for one analog (no raw files needed)."""
    def table(name):
        t = pd.read_csv(PROCESSED / f"{name}.csv", dtype=str, keep_default_na=False)
        return t[t.analog_id == "latuda_oral"]

    ev = evidence(("later", "true", "2026-11-28T10:00:00"), ("any", "true", "2026-11-25T10:00:00"))
    ev["analog_id"] = "latuda_oral"
    pool, analogs, ndc_map = table("candidate_pool"), table("analogs"), table("ndc_map")
    quarterly = pd.read_csv(PROCESSED / "sdud_quarterly.csv")
    quarterly = quarterly[quarterly.analog_id == "latuda_oral"]
    history = pd.read_csv(PROCESSED / "indication_history.csv")
    history = history[history.analog_id == "latuda_oral"]
    launch = curves.launch_quarters(pool, quarterly, ev)
    peak = curves.peaks(quarterly, launch)
    lc = curves.build(quarterly, launch, history, peak)
    out = features.build(pool, analogs, ndc_map, quarterly, lc, launch, peak, history, ev, {}, {})
    assert out.set_index("analog_id").loc["latuda_oral", "line_of_therapy"] == "later"


def test_older_files_without_approved_at_and_empty_evidence():
    ev = evidence(("later", "true", ""), ("any", "true", "")).drop(columns=["approved_at"])
    assert list(latest_approved(ev).value) == ["any"]
    assert latest_approved(ev.iloc[:0]).empty
