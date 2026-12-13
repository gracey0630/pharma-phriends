# Launch Analog and Input Tool: User Journey

> **Status: v2.3** · last updated 2026-12-13 · v1 transcribed from [user_journey_v1.pdf](user_journey_v1.pdf); v2 follows the agreed [implementation plan](implementation_plan.md) (decisions D1–D8). Earlier versions are in [archive/](archive/).
> This document is expected to change as we work through the components. Edit it in a PR and add a line to the change log at the bottom. Tables and sources for each step are in [data_model.md](data_model.md) and [data_sources.md](data_sources.md); decisions and open questions are in [decisions.md](decisions.md); how steps 2 and 4 are built is in [implementation_plan.md](implementation_plan.md).

**Motivating question:** How many TRx will a new brand sell in its first three years, how uncertain is that, and what drives the uncertainty?

**Purpose:** Help a pharma forecasting team choose and defend the two inputs a launch forecast depends on: how big the launch can get (the **ceiling**) and how fast it gets there (the **trajectory**). The tool covers the trajectory: it recommends comparable launches and turns their uptake into a similarity-weighted curve with its range and limitations stated. The ceiling (market size) is out of scope for this tool; the forecaster sizes it separately (steps 3 and 5, not built).

## Users
- **Primary user: forecaster.** Enters the profile, reviews and approves analogs, defends the trajectory input.
- **Audience for results: brand leadership and finance.** They see the analog set and the weighted uptake curve with its caveats through the memo and final presentation, and use them to judge whether the inputs are defensible and what forecast to commission.

## Fixed assumptions (not user inputs)
- **US only.**
- **New molecular entity or new therapeutic biologic** (NDA or BLA brand), first indication, with no generic entry in its first three years.
- **Pharmacy-dispensed, self-administered products** (oral or self-injected). Clinic-administered drugs are out of scope because our data barely covers them.
- **Unit of analysis: dispensed prescriptions** (not shipments). One analog = one brand × route group.
- **Payer population:** analog curves come from Medicaid dispensing data (Medicare Part D is used for cross-checks), so they may differ from commercial behavior. Any curve we show states this.
- **Medicaid data reading (not confirmed with CMS):** a quarter with no SDUD row means 0 prescriptions, and a suppressed row holds fewer than 11.

## Two questions for leadership
- **How big can the launch be (ceiling)?** Epi funnel (not built in this tool; future work)
  - Prevalent population → diagnosed → drug-treated → eligible → peak brand share → M
  - Line of therapy: first-line M is much larger than third-line M
  - Peak brand share: default from order of entry (Zipf)
- **How fast can we get to the ceiling (trajectory)?** Analogs
  - Borrow uptake shape (Bass p and q) from previous launches
  - Novelty: first in class, or entering a competitive market
  - Line of therapy and competition shape which launches are comparable

## Data limits to state up front
- Distribution channel (pharmacy-based vs. medical-based): our data covers pharmacy-dispensed drugs only.
- For novel competitive drugs, distribution data may not be available, because manufacturers may keep it private.

---

## Forecaster journey

### 1. Define the drug
The forecaster enters the brand profile:
- Indication and target patient definition (e.g., adults with moderate-to-severe plaque psoriasis who are candidates for systemic therapy and have not yet received a biologic)
- Class (narrow and broad, e.g., TYK2 inhibitor / JAK family)
- Route of administration / formulation (oral, self-injected)
- Line of therapy
- Order of entry (rank among entrants) and expected eventual number of entrants
  - Define what "first" means: first in class, first for the indication, or first at this line
  - Classes can compete with each other and can expand
- Competitors at launch
  - Number of competitors
  - How the drug compares on efficacy and safety to the standard of care
- Dosing frequency and days supply (one of the most important)
  - Important: how it compares to current alternatives
- Launch date

The forecaster enters the profile on the app's **Drug profile** page, which saves it as a scenario file, or writes the file by hand (`analog_explorer/scenarios/<scenario>.yaml`, e.g. `torevia.yaml` for the [example drug](example_drug.md)); the page lists the saved drugs, so the forecaster can switch between them. In the app's Demo data mode a saved profile stays in the sandbox. It can also set the forecaster's **feature preferences**: weights for how much each feature counts in the similarity score (step 2), overriding the defaults (D7).

**Output:** a saved brand profile that drives the analog search.
**Tables:** [`target_drug`](data_model.md#scenario-and-output-tables-created-per-forecast)

### 2. Find comparable launches
**Analog data (built ahead of time, not at query time):**
- Build the analog pool from the data schema for analogs ([data_model.md](data_model.md); one analog = brand × route group, launches from roughly 2010 onward, since SDUD managed-care records start in 2010)
- Structured sources (NME compilation, NDC directory, Drugs@FDA, RxClass, SDUD) fill the tabular fields, including indication at approval and class (ATC)
- **Label Research Agent (Stage 1):** reads approved sources only (original approval labels, press releases / SEC filings, Drugs@FDA; the list is in [data_sources.md](data_sources.md#approved-source-list)) to fill the four fields that aren't tabular: line of therapy, dosing frequency, launch date, # competitors at launch
  - Each value is saved with a verbatim quote, a link and a quote check, as an unapproved row; it never overwrites an approved row
  - A person approves, edits or rejects each value once, in the app's review screen or the spreadsheet. Only approved values are used in matching (D8; `use_evidence`, on since 2026-12-11; step 15 found no measurable change in accuracy and kept it on as a caveat, decisions.md 2026-12-13)

**Analog Recommender (Stage 2, at query time):**
- **Hard filters** run first (D1, D2): only the usable analogs from the `checks.md` funnel (which already excludes generic entry in the first three years and late launches) in the target's route group. Possible label expansion and multi-route brands are **warnings** shown on the card, not exclusions.
- **Similarity score** (D6): a hybrid of text similarity between profile texts (indication, class, route and form, plus approved label reads; RxBERT or TF-IDF) and one score per structured feature (ATC 4, ATC 3, therapeutic area, line of therapy, dosing frequency, # competitors, order of entry), combined with the forecaster's feature weights (D7). A feature the analog or target lacks is left out, not counted as a mismatch. Ranking is deterministic.
- **Top 5, confirmed one at a time** (D3): each candidate is shown with a summary card. The forecaster confirms or rejects it; a rejection brings in the next-ranked candidate with a new card. The forecaster can stop at 3–5 confirmed. Every decision and reason is logged.
- **Summary cards** (D4): a template card built from the facts (similarities, differences, score breakdown, flags, sources); no language model, so the same facts always give the same card (`summaries: template`, decisions.md 2026-11-20; after two Gemini-card trials the template stayed, summarize.md). Model-written cards (`summaries: auto|gemini`, fact-checked) are an option that hasn't run live; either way the card doesn't re-rank or add drugs.
- **The model's blind ranking** (optional, D4 amended 2026-12-03): with the toggle on, the model ranks the candidates from their drug information alone, without the scores, and its top 10 is shown next to the score's ranking with how far the two agree. A second opinion only: the forecaster decides on the score's ranking, and may add one of the model's own picks to decide on like any candidate (D4 amended 2026-12-11).
- For evaluation, the held-out drug is removed from the pool before any filtering.

**Output:** a confirmed set of 3–5 analogs, each with a summary card (headline, similarities and differences, per-feature score breakdown, warning flags, sources with quotes).
**Tables:** built ahead: `candidate_pool`, `analog_evidence`, `ndc_map`, `sdud_quarterly`, `indication_history`, `exclusivity`, `drug_master`, `analog_features`; per forecast: `analog_recommendations` (all in [data_model.md](data_model.md))

### 3. Understand the potential market (not built)
The ceiling: an epidemiology funnel (prevalent population → diagnosed → drug-treated → eligible → peak brand share → M, peak patients on therapy), with peak brand share defaulted from order of entry (Zipf). Out of scope for this tool: the forecaster sizes M separately. Future work (`market_size`, `epi_funnel` in [data_model.md](data_model.md), not started).

### 4. Review historical uptake
For each confirmed analog, the user sees its launch trajectory: TRx over time, then normalized uptake, then a fitted Bass curve.

**Uptake curve:** the share of a drug's eventual peak TRx reached in each quarter after launch.
- Normalized curves are overlaid, with the spread shown as a band (min–max of the confirmed analogs).
- **Weighted uptake curve** (D5): each confirmed analog's weight is its similarity score, normalized so the weights sum to 1. The curve covers Q0–Q20; where an analog has no data for a quarter, the average uses the analogs available and the number is shown.
- The forecaster can override any weight with a written reason (setting it to 0 drops the analog), and the curve and (p, q) spread update.
- A small table lists each analog's fitted (p, q) and fit quality, flagging weak fits.
- This is a review step. Similarities and differences with the new drug are on each analog's summary card from step 2.

**Output:** the range of uptake speeds and shapes implied by history, and one similarity-weighted curve with its band.

**Tables:** `launch_curves`, `bass_fits`, `analog_weights`, `uptake_curve`

### 5. Illustrative sample curve (not built)
Combining the weighted uptake curve with a placeholder M to show a sample TRx forecast. Not built: the tool stops at the share-of-peak curve (step 4), with its range and caveats.

---

## Open questions (journey)
Project-wide questions (data, scope, process) are in [decisions.md](decisions.md#open-questions).
- **Which "first" drives matching?** Step 1 asks the forecaster to define first in class / for the indication / at this line; `drug_master` computes all three. Which one feeds the similarity score? (Order of entry isn't scored for analogs yet.)

Settled in v2: how weights become numbers (D5) and evaluation (leave-one-out holdout against the all-analog median; [decisions.md](decisions.md), 2026-11-17).

## Change log
| Date | Version | Change |
|---|---|---|
| 2026-12-13 | v2.3 | Trajectory only: steps 3 (ceiling, epi funnel) and 5 (illustrative sample curve) marked not built, out of scope for this tool; purpose, users and step 1's output no longer mention sizing the market; the peak-share open question removed |
| 2026-12-13 | v2.2 | Step 2: summary cards are template cards (the model writes none by default); the forecaster may add one of the AI second opinion's picks to decide on; label reads in matching after step 15 (no measurable change, kept on) |
| 2026-12-09 | v2.1 | Step 1: the profile can be entered and saved on the app's Drug profile page (decisions.md 2026-12-09) |
| 2026-11-17 | v2 | Follows the agreed [implementation plan](implementation_plan.md): step 1 saved as a scenario file with feature preferences; step 2 split into the Label Research Agent (approved sources, four fields) and the Analog Finder (hard filters, hybrid similarity, top 5 confirmed one at a time, model writes summary cards only, no re-rank); step 4 similarity weights with overrides and the `uptake_curve` table. Removed the settled open questions on weights and evaluation. v1 in [archive/](archive/user_journey_2026-11-17.md) |
| 2026-10-21 | v1 | Transcribed from the PDF; added table links and open questions |
