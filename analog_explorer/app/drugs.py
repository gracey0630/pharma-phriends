"""Drug profiles made in the app (journey step 1): the Drug profile page's form, saved as a scenario file.

A drug is a scenario YAML (`<slug>.yaml`), the file the CLI reads with `--scenario <slug>`. `build` turns the form's
values into the file's contents and checks them as the finder will (`target.from_dict`); `save` writes it. Where it
goes follows the data mode (`state.drugs_dir`): the demo sandbox, or analog_explorer/scenarios/ with Team files.

A file the app wrote carries `saved_in_app` (who, when). A file written by hand (Torevia's, with its comments and
committed outputs) is never overwritten: the page saves changes to it as a new drug.

Spec: analog_explorer/docs/components/app.md
"""
import copy
import re
from datetime import datetime
from pathlib import Path

import yaml

from analog_explorer import io
from analog_explorer.finder import target as target_module

# The form's fields: `target:` keys (docs/data_model.md target_drug). entry_order is never written: the target derives
# it as 1 + n_competitors_at_launch (decisions.md 2026-12-01), so it can't disagree with an edited count.
FIELDS = ["name", "indication", "target_patient_definition", "class_narrow", "route_group", "dosage_form",
          "dosing_frequency", "days_supply", "line_of_therapy", "n_competitors_at_launch", "is_estimate",
          "expected_n_entrants", "first_definition", "efficacy_safety_vs_soc", "dosing_vs_alternatives",
          "launch_date"]
REQUIRED = {"name": "Brand name", "indication": "Indication", "class_narrow": "Class (ATC 4)", "route_group": "Route"}
WHOLE = ("days_supply", "n_competitors_at_launch")
# Carried over by "Save as a new drug": the forecaster's preferences. expected_analogs and weight_overrides name the
# old drug's analogs, so they stay with it.
KEEP = ("preferences", "config")
LAUNCH = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")
HEADER = ("# Saved from the Analog Explorer app (Drug profile page). Keys follow the target_drug table in "
          "docs/data_model.md;\n# spec: analog_explorer/docs/components/target.md\n")


class DrugError(ValueError):
    """The form can't be saved as a drug; the message says what to fix."""


def slug(name):
    """'Zepra XR' -> 'zepra_xr': the file name and the scenario's id."""
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")


def made_in_app(spec):
    """True for a drug the app saved (it may be overwritten); False for a hand-written file."""
    return isinstance(spec, dict) and "saved_in_app" in spec


def build(form, by, base=None, now=None):
    """The scenario file's contents from the form ({target key: value}); blank values are left out.

    by: the person saving (required, as for every decision). base: the drug this one was made from; its preferences
    and config carry over. Raises DrugError with what to fix."""
    if not str(by or "").strip():
        raise DrugError("Type your name in the sidebar first: it's saved with the drug.")
    target = {}
    for key in FIELDS:
        value = form.get(key)
        if isinstance(value, str):
            value = value.strip()
        if value is None or value == "":
            continue
        if key in WHOLE:
            try:
                number = float(value)
            except (TypeError, ValueError):
                number = float("nan")
            if not number.is_integer() or number < 0:
                raise DrugError(f"{key.replace('_', ' ').capitalize()}: a whole number, 0 or more.")
            value = int(number)
        target[key] = value
    missing = [label for key, label in REQUIRED.items() if key not in target]
    if missing:
        raise DrugError("Fill in " + ", ".join(missing) + ".")
    if "launch_date" in target and not LAUNCH.match(str(target["launch_date"])):
        raise DrugError(f"Expected launch: a month as YYYY-MM, e.g. 2027-01 (got {target['launch_date']!r}).")
    try:
        target_module.from_dict(target)
    except target_module.TargetError as e:
        raise DrugError(str(e).removeprefix("target.").removeprefix("target: ")) from None
    spec = {"name": target["name"]}
    for key in KEEP:
        if base and base.get(key):
            spec[key] = copy.deepcopy(base[key])
    spec["target"] = target
    spec["saved_in_app"] = {"by": str(by).strip(),
                            "at": (now or datetime.now()).isoformat(timespec="seconds")}
    return spec


def save(spec, folder, name, overwrite=False, taken=()):
    """Write the drug to <folder>/<name>.yaml and return the path.

    overwrite: replace a drug the app saved (a hand-written file is refused). Without it, a name already used here or
    in `taken` (drugs saved elsewhere, e.g. the team's scenarios beside the demo sandbox) is refused."""
    if not name:
        raise DrugError("The brand name needs at least one letter or digit.")
    path = Path(folder) / f"{name}.yaml"
    if overwrite:
        if path.exists() and not made_in_app(yaml.safe_load(path.read_text()) or {}):
            raise DrugError(f"{path.name} was written by hand; save your changes as a new drug.")
    elif path.exists() or name in set(taken):
        raise DrugError(f"A drug saved as “{name}” exists already. Pick it under Your drugs to edit it, "
                        "or give this one another brand name.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEADER + yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=110))
    return path


def delete(folder, name, outputs_dir=None):
    """Delete a drug the app saved: <folder>/<name>.yaml and its outputs in <outputs_dir>/<name>/ (the decision
    log, weights and curve; io.OUTPUTS files only, and the folder if that leaves it empty). Returns what it deleted.

    A hand-written file is refused, as for overwriting: the team's scenarios are changed in git, not from the app."""
    path = Path(folder) / f"{name}.yaml"
    if not name or not path.exists():
        raise DrugError(f"No drug saved as “{name}” in {Path(folder).name}/.")
    if not made_in_app(yaml.safe_load(path.read_text()) or {}):
        raise DrugError(f"{path.name} was written by hand; the app doesn't delete the team's scenario files.")
    gone = [path]
    path.unlink()
    out = Path(outputs_dir) / name if outputs_dir and name else None
    if out and out.is_dir():
        for table in io.OUTPUTS:
            f = out / f"{table}.csv"
            if f.exists():
                f.unlink()
                gone.append(f)
        if not any(out.iterdir()):
            out.rmdir()
    return gone
