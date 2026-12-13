"""Drug profiles made in the app (app/drugs.py): the form as a scenario file, checked as the finder reads it, saved
without overwriting a hand-written one. Offline. The page itself: test_app.py."""
from datetime import datetime

import pytest
import yaml

from analog_explorer import io
from analog_explorer.app import drugs
from analog_explorer.finder.target import load_target
from analog_explorer.research import queue

NOW = datetime(2026, 12, 9, 10, 30, 0)
FORM = {"name": "Zepra XR", "indication": "ZEPRA XR is indicated for the acute treatment of migraine in adults.",
        "target_patient_definition": "", "class_narrow": "N02CD Calcitonin gene-related peptide (CGRP) antagonists",
        "route_group": "oral", "dosage_form": "TABLET", "dosing_frequency": "as needed", "days_supply": 30,
        "line_of_therapy": "any", "n_competitors_at_launch": 4.0, "is_estimate": True, "expected_n_entrants": "",
        "first_definition": "", "efficacy_safety_vs_soc": "", "dosing_vs_alternatives": "", "launch_date": "2027-06"}


def test_slug():
    assert drugs.slug("Zepra XR") == "zepra_xr" and drugs.slug("  Év-12 (oral) ") == "v_12_oral"
    assert drugs.slug("***") == ""


def test_build_checks_like_the_finder_and_leaves_blanks_out():
    spec = drugs.build(FORM, "Joshua", now=NOW)
    t = spec["target"]
    assert spec["name"] == "Zepra XR" and spec["saved_in_app"] == {"by": "Joshua", "at": "2026-12-09T10:30:00"}
    assert t["n_competitors_at_launch"] == 4 and isinstance(t["n_competitors_at_launch"], int)
    assert "entry_order" not in t and "target_patient_definition" not in t        # derived; blank
    assert drugs.made_in_app(spec)


@pytest.mark.parametrize("change, message", [
    ({"name": "", "route_group": None}, "Fill in Brand name, Route."),
    ({"class_narrow": "antipsychotics"}, "expected an ATC level 4 code"),
    ({"route_group": "iv"}, "route_group: expected one of"),
    ({"launch_date": "next year"}, "Expected launch: a month as YYYY-MM"),
    ({"n_competitors_at_launch": 2.5}, "a whole number"),
])
def test_build_refuses_what_the_finder_would(change, message):
    with pytest.raises(drugs.DrugError, match=message):
        drugs.build({**FORM, **change}, "Joshua")


def test_build_needs_a_name():
    with pytest.raises(drugs.DrugError, match="Type your name"):
        drugs.build(FORM, " ")


def test_save_as_new_keeps_preferences_but_not_the_old_drugs_analogs(tmp_path):
    base = io.load_scenario("torevia")
    base = {**base, "preferences": {"text": 2.0}}
    spec = drugs.build({**FORM, "name": "Torevia XR"}, "Joshua", base=base, now=NOW)
    assert spec["preferences"] == {"text": 2.0} and "expected_analogs" not in spec
    path = drugs.save(spec, tmp_path, "torevia_xr", taken=["torevia"])
    assert path.read_text().startswith("# Saved from the Analog Explorer app")
    assert yaml.safe_load(path.read_text())["target"]["launch_date"] == "2027-06"
    t = load_target("torevia_xr", tmp_path)                                         # the finder reads it as is
    assert t.name == "Torevia XR" and t.order_of_entry == 5 and t.n_competitors == 4
    assert io.load_config("torevia_xr", scenarios_dir=tmp_path)["weights"]["text"] == 2.0


def test_save_refuses_a_clash_and_a_hand_written_file(tmp_path):
    spec = drugs.build(FORM, "Joshua", now=NOW)
    drugs.save(spec, tmp_path, "zepra_xr")
    with pytest.raises(drugs.DrugError, match="exists already"):
        drugs.save(spec, tmp_path, "zepra_xr")
    with pytest.raises(drugs.DrugError, match="exists already"):
        drugs.save(spec, tmp_path, "torevia", taken=["torevia"])                    # the team's, in another folder
    drugs.save({**spec, "name": "Zepra"}, tmp_path, "zepra_xr", overwrite=True)    # the app's own: replaced
    assert yaml.safe_load((tmp_path / "zepra_xr.yaml").read_text())["name"] == "Zepra"
    (tmp_path / "hand.yaml").write_text("# by hand\nname: Hand\ntarget: {}\n")
    with pytest.raises(drugs.DrugError, match="written by hand"):
        drugs.save(spec, tmp_path, "hand", overwrite=True)
    with pytest.raises(drugs.DrugError, match="at least one letter"):
        drugs.save(spec, tmp_path, "")


def test_the_label_queue_reads_a_drug_from_its_folder(tmp_path):
    """The review page orders reads by the drug's work queue; a demo drug lives in the sandbox, not the team's
    scenarios folder."""
    drugs.save(drugs.build(FORM, "Joshua", now=NOW), tmp_path, "zepra_xr")
    q = queue.for_scenario("zepra_xr", scenarios_dir=tmp_path)
    assert len(q) and q.priority.min() >= 1


def test_delete_removes_the_drug_and_its_outputs_only(tmp_path):
    folder, out = tmp_path / "drugs", tmp_path / "scenarios_out"
    drugs.save(drugs.build(FORM, "Joshua", now=NOW), folder, "zepra_xr")
    (out / "zepra_xr").mkdir(parents=True)
    for t in io.OUTPUTS:
        (out / "zepra_xr" / f"{t}.csv").write_text("x\n")
    (out / "torevia").mkdir()
    (out / "torevia" / "analog_recommendations.csv").write_text("x\n")
    gone = drugs.delete(folder, "zepra_xr", out)
    assert len(gone) == 1 + len(io.OUTPUTS)
    assert not (folder / "zepra_xr.yaml").exists() and not (out / "zepra_xr").exists()
    assert (out / "torevia" / "analog_recommendations.csv").exists()                 # another drug's: untouched


def test_delete_keeps_a_folder_with_other_files_and_works_without_outputs(tmp_path):
    folder, out = tmp_path / "drugs", tmp_path / "scenarios_out"
    drugs.save(drugs.build(FORM, "Joshua", now=NOW), folder, "zepra_xr")
    (out / "zepra_xr").mkdir(parents=True)
    (out / "zepra_xr" / "notes.txt").write_text("someone's notes")
    drugs.delete(folder, "zepra_xr", out)
    assert (out / "zepra_xr" / "notes.txt").exists()                                  # not an app output: kept
    drugs.save(drugs.build(FORM, "Joshua", now=NOW), folder, "zepra_xr")
    assert drugs.delete(folder, "zepra_xr") == [folder / "zepra_xr.yaml"]


def test_delete_refuses_a_hand_written_file_and_a_missing_one(tmp_path):
    (tmp_path / "torevia.yaml").write_text("name: Torevia\ntarget: {name: Torevia}\n")
    with pytest.raises(drugs.DrugError, match="written by hand"):
        drugs.delete(tmp_path, "torevia")
    assert (tmp_path / "torevia.yaml").exists()
    with pytest.raises(drugs.DrugError, match="No drug saved"):
        drugs.delete(tmp_path, "nothing")
