"""Demo data for the app: sample Label Research Agent reads and a sandbox, so the app can be built and shown before
the team has a Gemini key. Nothing here writes the team's files.

    python -m analog_finder.app.demo    rebuilds analog_finder/app/demo_evidence.csv (fetches 5 ORIG labels once)

The sample rows come from the real step-11 readers (research/extract.py) with FakeLLM standing in for Gemini. Its
answers are copied from each ORIG label (line of therapy, dosing) or are the brands a model would propose
(competitors); the code then checks them exactly as it checks the agent's: quotes against the label, approval dates
and generic entry against Drugs@FDA and Medicaid. Their `extracted_by` is `agent:fake`. Launch dates are left out:
their sources need SEC_USER_AGENT or a page a person found, so the real file's 4 waiting seed launch dates stand in.

In demo mode the app works on a sandbox under data/cache/app_demo/ (gitignored): a copy of the real evidence file
plus these rows, the finder's decisions, seeded from the committed demo scenario, and the drugs saved on the Drug
profile page. Resetting deletes it.

Spec: analog_finder/docs/components/app.md
"""
import shutil
from pathlib import Path

import pandas as pd

from pipeline.common import ROOT

HERE = Path(__file__).resolve().parent
ROWS = HERE / "demo_evidence.csv"                     # committed: the sample rows only
SANDBOX = ROOT / "data" / "cache" / "app_demo"        # gitignored: the working copy the app writes
EXPECTED = ["latuda_oral", "rexulti_oral", "vraylar_oral", "caplyta_oral", "lybalvi_oral"]

# What FakeLLM answers for each label, copied from the ORIG label text (data/raw/labels/<ApplNo>.txt).
LABEL_ANSWERS = {
    "latuda_oral": ("any", "LATUDA is indicated for the treatment of patients with schizophrenia.",
                    "once daily", "The recommended starting dose of LATUDA is 40 mg once daily."),
    "rexulti_oral": ("any", "Treatment of schizophrenia",
                     "once daily", "Administer REXULTI once daily with or without food"),
    "vraylar_oral": ("any", "VRAYLAR is indicated for the: • Treatment of schizophrenia",
                     "once daily", "VRAYLAR is given orally once daily and can be taken with or without food."),
    "caplyta_oral": ("any", "CAPLYTA is indicated for the treatment of schizophrenia in adults",
                     "once daily",
                     "The recommended dosage of CAPLYTA is 42 mg administered orally once daily with food."),
    # The PDF splits "food" as "f ood"; step 11's quote check joins split words, so this still checks as verbatim.
    "lybalvi_oral": ("any", "LYBALVI is indicated for the treatment of: • Schizophrenia in adults",
                     "once daily", "Administer LYBALVI once daily with or without food."),
}
# Schizophrenia brands a model would propose, oldest first; each analog is offered those approved before its launch
# year. The code keeps those approved before the launch with no generic entry by then.
SCHIZOPHRENIA_BRANDS = [("Clozaril", "clozapine", 1989), ("Risperdal", "risperidone", 1993),
                        ("Zyprexa", "olanzapine", 1996), ("Seroquel", "quetiapine", 1997),
                        ("Geodon", "ziprasidone", 2001), ("Abilify", "aripiprazole", 2002),
                        ("Invega", "paliperidone", 2006), ("Fanapt", "iloperidone", 2009),
                        ("Saphris", "asenapine", 2009), ("Latuda", "lurasidone", 2010),
                        ("Rexulti", "brexpiprazole", 2015), ("Vraylar", "cariprazine", 2015),
                        ("Caplyta", "lumateperone", 2019), ("Lybalvi", "olanzapine and samidorphan", 2021)]


def build_rows():
    """The sample rows, read by the step-11 code with FakeLLM. Fetches each ORIG label through the gate."""
    from analog_finder import io
    from analog_finder.llm import FakeLLM
    from analog_finder.research import extract, queue, verify
    from analog_finder.research.__main__ import analogs_for
    from analog_finder.research.sources import default_gate

    cfg = io.load_config("torevia")
    q = queue.for_scenario("torevia", analogs=EXPECTED)
    tables = io.load_tables(cfg["paths"]["processed"], ["analogs", "analog_features"])
    analogs = analogs_for(EXPECTED, tables, io.load_approved_evidence(cfg["paths"]["reference"]),
                          q.drop_duplicates("analog_id").set_index("analog_id").orig_application)
    gate, fda = default_gate(), verify.DrugsFDA()
    generic = verify.GenericEntry(tables["analogs"], fda)
    rows = []
    for analog_id in EXPECTED:
        a = analogs[analog_id]
        lot, lot_q, dose, dose_q = LABEL_ANSWERS[analog_id]
        fake = FakeLLM({"label_read": {"line_of_therapy": lot, "line_of_therapy_quote": lot_q,
                                       "dosing_frequency": dose, "dosing_frequency_quote": dose_q}})
        res = extract.read_label(a, gate, fake)
        if res.skipped:
            raise RuntimeError(f"{analog_id}: label not read: {res.skipped}")
        rows += res.rows
        year = int(a.launch_point[:4])
        proposed = [{"brand": b, "active_ingredient": i, "approval_year": y, "reason": "treats schizophrenia"}
                    for b, i, y in SCHIZOPHRENIA_BRANDS if y <= year and b.lower() != a.brand.lower()]
        rows += extract.read_competitors(a, FakeLLM({"competitors": {"competitors": proposed}}), fda, generic).rows
    return pd.DataFrame(rows)


def main():
    rows = build_rows()
    rows.to_csv(ROWS, index=False)
    print(f"{len(rows)} sample rows -> {ROWS}")
    print(rows[["analog_id", "field", "value", "quote_check", "notes"]].to_string())


# --- the sandbox the app uses in demo mode ----------------------------------------------------------------------

def evidence_copy(real_path, sandbox=None):
    """The demo evidence file: made on first use from the real file plus the sample rows, then kept, so decisions
    made in the demo persist until reset."""
    from analog_finder.research import extract
    sandbox = Path(sandbox or SANDBOX)
    path = sandbox / "analog_evidence.csv"
    if not path.exists():
        sandbox.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(real_path, path)
        sample = pd.read_csv(ROWS, dtype=str, keep_default_na=False)
        extract.append_rows(sample.to_dict("records"), path)
    return path


def scenarios_dir(committed, scenario, sandbox=None):
    """The demo copy of data/scenarios/: on first use for a scenario, seeded with its committed outputs (Torevia:
    the forecaster-style session with Nuplazid rejected), so every page has something to show."""
    root = Path(sandbox or SANDBOX) / "scenarios"
    src, dst = Path(committed) / scenario, root / scenario
    if not dst.exists():
        dst.mkdir(parents=True)
        if src.is_dir():
            for f in src.glob("*.csv"):
                shutil.copyfile(f, dst / f.name)
    return root


def drugs_dir(sandbox=None):
    """Where the Drug profile page saves drugs in demo mode (state.drugs_dir); Reset demo data deletes them."""
    return Path(sandbox or SANDBOX) / "drugs"


def reset(sandbox=None):
    """Delete the sandbox: the next page load starts again from the real files and the sample rows."""
    shutil.rmtree(Path(sandbox or SANDBOX), ignore_errors=True)


def made_at(sandbox=None):
    """When the demo evidence copy was made (its file time), or None."""
    path = Path(sandbox or SANDBOX) / "analog_evidence.csv"
    return pd.Timestamp(path.stat().st_ctime, unit="s").tz_localize("UTC").tz_convert(None) if path.exists() else None


if __name__ == "__main__":
    main()
