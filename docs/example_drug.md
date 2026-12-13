# Example drug: Torevia (velapiprazole)

> **Status: agreed by the team** · 2026-10-27 · Christina · logged in [decisions.md](decisions.md)
> The example drug for the demo: a fictional drug to run the tool end to end (user journey steps 1–5). The name and molecule are invented; check that neither matches a real product before using them in slides.

**Data:** `data/processed/` on `main` at `062a1d7` (Q0–Q28 peak, 2026-11-14). EDA references are the write-ups on the `eda` branch (`eda/eda_*.md`).

## Summary

A once-daily oral antipsychotic for adults with schizophrenia, launching in January 2027 as the 8th branded novel antipsychotic since 2010. Chosen because it has the cleanest analog set in our data:

- **5 usable analogs in the same market:** Latuda, Rexulti, Vraylar, Caplyta, Lybalvi (all oral, schizophrenia).
- **High Medicaid volume** (peak 34k–206k TRx a quarter), so the Bass fits are trustworthy: all five have R² ≈ 0.99 and none is weak. Low volume is the main cause of weak fits (`volume_vs_shape`).
- **Medicaid is the most representative payer here.** Medicaid is widely reported as the largest payer for schizophrenia care (cite a source before presenting), which answers the "can Medicaid curves stand in for the market?" question better than any other area.
- **In scope:** novel oral drug, pharmacy-dispensed, self-administered, first indication only, no generic entry in its first 3 years.

## Why schizophrenia (nervous system), not psoriasis (immunology)

| | Schizophrenia (nervous system) | Psoriasis (immunology) |
|---|---|---|
| Close usable analogs | 5 oral antipsychotics | 7 psoriasis drugs (the 6 seed brands + Ilumya), plus Otezla (psoriatic arthritis first) |
| Medicaid volume | Large: peak 34k–206k TRx a quarter | Mixed: Siliq 358, Ilumya 604, up to Cosentyx 15k |
| Bass fits | All 5 good (R² 0.99) | 2 of 7 psoriasis drugs weak (Taltz, Tremfya: m at the cap) |
| Medicaid representative? | Yes: Medicaid is the largest payer for schizophrenia | Weaker: psoriasis biologics are mostly commercial |
| Clinic-administered products | None (all oral) | Yes (Ilumya); no self-administered flag yet |
| Label reads done | None yet (~20 values to read) | 27 seed values approved (PR #6) |

The one advantage of psoriasis is the label reads already done. The antipsychotic set is small enough to read quickly.

## Drug profile

Fields follow the `target_drug` table ([data_model.md](data_model.md#scenario-and-output-tables-created-per-forecast)). This profile becomes `analog_explorer/scenarios/torevia.yaml`, the scenario the Analog Explorer is built and tested on ([implementation_plan.md](implementation_plan.md), step 2).

| Field | Value |
|---|---|
| `indication` | Treatment of schizophrenia in adults. Schizophrenia only at launch, to match the first-indication scope |
| `target_patient_definition` | Adults with schizophrenia on antipsychotic therapy who switch because of inadequate response or intolerance (weight gain, metabolic effects, movement disorders) on a generic antipsychotic |
| `class_narrow` | ATC N05AX Other antipsychotics (a D2 / 5-HT1A partial agonist, like aripiprazole and brexpiprazole) |
| `class_broad` | ATC N05A Antipsychotics |
| `route_group` | oral |
| `dosage_form` | Tablet, 15 mg |
| `line_of_therapy` | Any: the label ("treatment of schizophrenia in adults"), like the analogs' original labels, sets no prior-therapy requirement. In practice it is second line, after at least one generic antipsychotic: Medicaid preferred-drug lists usually require a generic first, and that step is already in the analogs' Medicaid curves. The practice line is kept in `target_patient_definition`, so the target and analogs are compared on the same (label) basis |
| `entry_order` | 8th branded option at launch: 1 + the 7 competitors at launch (Fanapt, Rexulti, Vraylar, Caplyta, Lybalvi, Cobenfy, Bysanti; Latuda went generic in 2023). Defined as 1 + # competitors at launch (decisions.md 2026-12-01) |
| `first_definition` | Not first in class, for the indication or at this line |
| `expected_n_entrants` | 8–10 |
| `n_competitors_at_launch` | 7 branded novel oral schizophrenia drugs without generic entry by launch: Fanapt (its approved generics aren't dispensed), Rexulti, Vraylar, Caplyta, Lybalvi, Cobenfy, Bysanti (approved 2026-02-20; not in our pool, which ends in 2025). Latuda went generic in 2023; Aristada is a long-acting injectable, another setting (definition in decisions.md 2026-11-19, amended 2026-11-30). Generics are the standard of care |
| `efficacy_safety_vs_soc` | Similar efficacy; less weight gain and fewer metabolic effects; low risk of movement disorders (EPS) |
| `dosing_frequency` | Once daily, no titration |
| `days_supply` | 30 |
| `dosing_vs_alternatives` | Same as most branded alternatives; simpler than Cobenfy (twice daily, titrated) |
| `launch_date` | 2027-01 |

**Why a late entrant, not a new mechanism:** four of the five analogs were also late entrants into a market where generics are the standard of care, so the analog set matches the target. A novel mechanism would have only Cobenfy as a close analog, and it has 4 quarters of data (not usable).

## Expected analogs

From `launch_curves.csv` and `analog_features.csv`. Share of peak is against the Q0–Q28 peak (decision 2026-11-14). Caplyta and Lybalvi don't have 7 years of data yet, so their peak is the highest quarter so far and their shares are upper bounds (≤).

| Analog | Approved | Launch quarter | Share of peak Q4 / Q8 / Q12 | Peak quarter (Q0–Q28) | Peak TRx a quarter | Possible expansion in Q0–Q12 |
|---|---|---|---|---|---|---|
| Latuda | 2010-10 | 2011Q1 | 0.12 / 0.20 / 0.37 | Q25 | 249,328 | Q5, Q9 |
| Rexulti | 2015-07 | 2015Q3 | 0.27 / 0.45 / 0.59 | Q28 | 79,932 | Q4 |
| Vraylar | 2015-09 | 2016Q1 | 0.06 / 0.11 / 0.19 | Q26 | 265,358 | Q7 |
| Caplyta | 2019-12 | 2020Q2 | ≤ 0.09 / 0.26 / 0.54 | Q21 (latest, not confirmed) | 66,867 | Q6 |
| Lybalvi | 2021-05 | 2021Q4 | ≤ 0.36 / 0.61 / 0.80 | Q15 (latest, not confirmed) | 33,885 | none |

- **Wide spread at year 3: 0.19 to 0.59 of peak for the three with a confirmed peak, ≤ 0.54 and ≤ 0.80 for the two without.** That fits the EDA's recommendation to show the analogs' range, not one borrowed curve (`analog_similarity`).
- **Part of the spread is probably indications.** Rexulti launched with MDD (adjunct) as well as schizophrenia, and Lybalvi with bipolar I. Latuda (bipolar depression) and Caplyta (bipolar depression) added indications within 3 years. These are leads until the approval letters are read.
- **Wider pool for comparison:** the 41 usable nervous-system analogs (7 of 41 weak fits, median R² 0.98), and the large Medicaid-volume band (`volume_vs_shape`).

## Ceiling inputs (illustrative; not used by the tool)

M = eligible patients × peak brand share (user journey step 3, not built: the tool covers the trajectory only). Kept as a starting point for a forecaster sizing Torevia separately.

| Input | Value | Source / status |
|---|---|---|
| Prevalence | 0.25–0.64% of US adults, about 0.65–1.7 million | NIMH; confirm the current page and the adult population used |
| Diagnosed, treated, switch candidates | To source | Literature / CDC; needs ranges |
| Order of entry / eventual entrants | 8th of 8–10 | Profile above |
| Peak brand share (Zipf) | ~4.4% at α = 1 (2.3% at α = 1.5, 7.5% at α = 0.5), for 8th of 9 entrants | Computed; α range to agree |

Decide whether the Zipf share applies to all treated patients or only the branded segment, since generics hold most of the volume.

## Caveats to state with the forecast

1. **Peaks:** shares are against the Q0–Q28 peak (decision 2026-11-14). Caplyta and Lybalvi are still at their highest quarter, so their year-3 shares are upper bounds. Vraylar's peak (Q26) comes after later indications, so its 0.19 at Q12 partly reflects growth from new indications, not first-indication uptake.
2. **Label expansions:** 4 of the 5 analogs carry `label_expansion_in_window`. Read the approval letters to separate new indications from new clinical data.
3. **Launch indications differ:** Rexulti and Vraylar launched with a second indication, which breaks the first-indication assumption. Drop them or show them separately.
4. **Medicaid shapes:** the most representative payer for this disease, but still Medicaid, not the whole market.
5. **Launch quarters** are the first SDUD quarter until launch dates are read (Caplyta's is a quarter after approval).

## Next steps

1. ~~**Team:** agree on this example~~ Done 2026-10-27. This settles the "pick the example drug's therapeutic area" step in the label-reads plan (PR #6).
2. **Label reads** for the 5 analogs, 4 fields each (line of therapy, dosing, # competitors, launch date), with quotes and links, `approved=false` until reviewed. Done by the Label Research Agent and reviewed on the app's review page ([implementation_plan.md](implementation_plan.md) steps 10–12; step 12 is done when Torevia's 20 values are reviewed). Then the 41 usable nervous-system analogs (step 15).
3. **Approval letters** for the analogs' efficacy supplements in Q0–Q12. Until then, `label_expansion_in_window` is a warning on the analog's card, not an exclusion (decision D2, 2026-11-17).
4. **Run the Analog Explorer on Torevia:** `python -m analog_explorer.finder --scenario torevia --auto-confirm` should pass all 5 analogs through the filters and write `analog_recommendations`, `analog_weights` and `uptake_curve` to `data/scenarios/torevia/` (plan step 7, checks 2 and 3).
5. ~~Source the epi funnel~~ Out of scope: the tool covers the trajectory only (user journey v2.3).

## Second example: Cefrava (acute migraine)

Added 2026-12-13 so the app shows more than one drug: **Cefrava (tozagepant)**, an oral CGRP receptor antagonist for **acute** migraine (N02CD, as needed, 3 competitors at launch: Ubrelvy, Nurtec ODT, Reyvow). Fictional, like Torevia. Profile: `analog_explorer/scenarios/cefrava.yaml`. Find analogs ranks Nurtec ODT, Qulipta, Ubrelvy and Reyvow first; Qulipta is a preventive, a natural reject. Its four top analogs already have approved label reads (they are nervous-system drugs, read for Torevia). Not a worked example: no confirmed set and no sized ceiling. Not the migraine-prevention fallback below.

## Fallback: migraine prevention

Kept in case the schizophrenia example runs into a blocker. An oral CGRP-class migraine preventive. 6 usable CGRP analogs (Aimovig, Ajovy, Emgality, Ubrelvy, Nurtec, Qulipta), all high volume with good fits, and a clear order of entry. Weaker on Medicaid representativeness (migraine patients are more often commercially insured), and 5 of the 7 migraine analogs carry the label-expansion flag.
