# target (step 2)
Purpose: load the drug being forecast from its scenario file and check it has what the finder needs.

Input: `analog_explorer/scenarios/<scenario>.yaml`, `target:` block. Keys follow the `target_drug` table in [data_model.md](../../../docs/data_model.md#scenario-and-output-tables-created-per-forecast); `preferences` (feature weights) sits at the top level of the scenario, as in step 1.

Output: `target.load_target(scenario) -> Target` ([Shared contracts](../../../docs/implementation_plan.md#shared-contracts)): `name`, `indication_text`, `atc4`, `atc3`, `area`, `route_group`, `dosage_form`, `line_of_therapy`, `dosing_frequency`, `n_competitors`, `order_of_entry`, `is_estimate`, `preferences`, plus `extra` (the descriptive fields the finder doesn't score, e.g. `launch_date`, `efficacy_safety_vs_soc`). A bad profile raises `TargetError` naming the field. `line_of_therapy`, when given, must be one of `first` / `later` / `any` / `not stated` (lowercased), on the label basis; free text is refused with a pointer to `target_patient_definition` (decisions.md 2026-11-19).

Depends on: step 1 (`io.load_scenario`).

Decisions made:
- **Required:** `name`, `indication`, `class_narrow` (ATC 4), `route_group`. Everything else is optional; a missing optional field is simply not scored (step 5).
- **Names:** the YAML uses the data_model.md names (`class_narrow`, `entry_order`, `n_competitors_at_launch`); `Target` uses the contract names (`atc4`, `order_of_entry`, `n_competitors`). The mapping lives only in `target.py`.
- **Class codes:** `class_narrow` may be a code (`N05AX`) or a label (`N05AX Other antipsychotics`); only the code is kept. `class_broad` and `therapeutic_area` are derived from it (first 4 characters, first character) when not given, and must agree with it when given.
- **Route group** must be `oral` or `sc`, the same route groups the pipeline gives analogs, so the route filter can't silently drop every match.
- **Pre-launch estimates allowed:** `n_competitors_at_launch` (a number ≥ 0) and `entry_order` (a whole number ≥ 1) carry `is_estimate` (default true).
- **Entry order = 1 + # competitors at launch** (decisions.md 2026-12-01), enforced here: when `entry_order` is left out it's filled in from a whole-number `n_competitors_at_launch`; when both are given and disagree, the scenario is refused. `entry_order` alone (no competitor count) is kept as given. `entry_order` is a position, so a whole number ≥ 1 (a decimal was truncated before, 8.7 → 8).
- **Unknown keys are errors**, as in step 1, so a typo fails instead of being ignored.
- **Torevia's profile** is copied from [example_drug.md](../../../docs/example_drug.md). Its indication sentence is written in the style of the analogs' NME-compilation text ("TOREVIA is indicated for …"), so the text similarity compares like with like.

Open questions:
- Which "first" (`first_definition`) feeds scoring is still the user-journey open question; it's stored in `extra`, not scored. Decides: team.

Done when: Torevia loads; a bad or missing required field fails with a clear message; tests cover both. ✅ (`tests/test_target.py`)
