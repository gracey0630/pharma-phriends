"""Demo data for the app: a frozen review queue of real label reads, and a sandbox, so the review can be shown
(approve, edit, reject) without touching the team's files. Nothing here writes the team's files.

    python -m analog_explorer.app.demo    rebuilds analog_explorer/app/demo_evidence.csv (needs git; rarely needed)

`demo_evidence.csv` is a whole evidence file, committed and fixed, so the demo doesn't change as the team's review
moves on (decisions.md 2026-12-11): the team's reviewed file, with the rows in DEMO_ROWS put back to the agent's
original read (as it was at ORIGINAL, before the review), waiting. Every other row is as the team decided it.

In demo mode the app works on a sandbox under data/cache/app_demo/ (gitignored): a copy of that file, the finder's
decisions, seeded from the scenario's committed outputs (none for Torevia: it starts empty), and the drugs saved on
the Drug profile page. Resetting deletes it.

Spec: analog_explorer/docs/components/app.md
"""
import argparse
import hashlib
import io as _io
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from pipeline.common import ROOT

HERE = Path(__file__).resolve().parent
ROWS = HERE / "demo_evidence.csv"                     # committed: the demo's whole evidence file
SANDBOX = ROOT / "data" / "cache" / "app_demo"        # gitignored: the working copy the app writes
TEAM = ROOT / "data" / "reference" / "analog_evidence.csv"
ORIGINAL = "a3bbd90"                                  # main before the 2026-12-11 review: every read below waiting

# The reads left waiting in the demo, each the agent's original read, with what the demo shows on it.
DEMO_ROWS = {
    ("caplyta_oral", "line_of_therapy"): "approve: verbatim schizophrenia quote; Caplyta's card then counts it",
    ("nurtecodt_oral", "dosing_frequency"): "edit, then approve: value and quote (the tick appears)",
    ("tremfya_sc", "launch_date"): "reject: the quote is a forecast ('expects to launch'), with its warning",
    ("rexulti_oral", "line_of_therapy"): "left waiting: quotes the adjunctive MDD indication (a second edit)",
    ("lybalvi_oral", "n_competitors_at_launch"): "left waiting: a competitor count, opened on its source",
}


def _read(text):
    return pd.read_csv(_io.StringIO(text), dtype=str, keep_default_na=False)


def build_rows(team=TEAM, original=ORIGINAL):
    """The demo file: the team's evidence file, with each DEMO_ROWS row replaced by its version at `original`."""
    reviewed = _read(Path(team).read_text())
    before = _read(subprocess.run(["git", "show", f"{original}:data/reference/analog_evidence.csv"], cwd=ROOT,
                                  check=True, capture_output=True, text=True).stdout)
    for analog_id, field in DEMO_ROWS:
        at = reviewed.index[(reviewed.analog_id == analog_id) & (reviewed.field == field)]
        old = before[(before.analog_id == analog_id) & (before.field == field)]
        if len(at) != 1 or len(old) != 1:
            raise ValueError(f"{analog_id} {field}: expected one row in each file, got {len(at)} and {len(old)}")
        if old.iloc[0].approved != "false":
            raise ValueError(f"{analog_id} {field}: not waiting at {original}")
        reviewed.loc[at[0]] = old.iloc[0].reindex(reviewed.columns).fillna("").values
    return reviewed


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m analog_explorer.app.demo", description=__doc__.splitlines()[0])
    ap.add_argument("--team", default=str(TEAM), help="the reviewed evidence file to start from")
    args = ap.parse_args(argv)
    rows = build_rows(args.team)
    rows.to_csv(ROWS, index=False)
    print(f"{len(rows)} rows -> {ROWS}; waiting:")
    print(rows[rows.approved == "false"][["analog_id", "field", "value"]].to_string(index=False))


# --- the sandbox the app uses in demo mode ----------------------------------------------------------------------

def evidence_copy(sandbox=None):
    """The demo evidence file: copied from demo_evidence.csv on first use, then kept, so decisions made in the demo
    persist until reset. A sandbox made from an older demo_evidence.csv (its stamp differs) is reset first, so a
    pulled change to the demo shows without clicking Reset. The team's evidence file is never read."""
    sandbox = Path(sandbox or SANDBOX)
    path, stamp = sandbox / "analog_evidence.csv", sandbox / "demo_evidence.sha256"
    digest = hashlib.sha256(ROWS.read_bytes()).hexdigest()
    if path.exists() and (not stamp.exists() or stamp.read_text().strip() != digest):
        reset(sandbox)
    if not path.exists():
        sandbox.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROWS, path)
        stamp.write_text(digest + "\n")
    return path


def scenarios_dir(committed, scenario, sandbox=None):
    """The demo copy of data/scenarios/: on first use for a scenario, seeded with its committed outputs, if any
    (none for Torevia since 2026-12-11: the demo starts with nothing confirmed)."""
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
    """Delete the sandbox: the next page load starts again from demo_evidence.csv and an empty session."""
    shutil.rmtree(Path(sandbox or SANDBOX), ignore_errors=True)


def made_at(sandbox=None):
    """When the demo evidence copy was made (its file time), or None."""
    path = Path(sandbox or SANDBOX) / "analog_evidence.csv"
    return pd.Timestamp(path.stat().st_ctime, unit="s").tz_localize("UTC").tz_convert(None) if path.exists() else None


if __name__ == "__main__":
    main()
