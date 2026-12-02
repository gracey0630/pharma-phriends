# Data Sources

What to pull. Tables built from these are in [data_model.md](data_model.md).

**Scope:** US, novel drugs (NME / new BLA), first indication, pharmacy-dispensed only. Analog data is Medicaid/Medicare-based, not commercial. Launches from 2010 onward (SDUD managed-care data starts in 2010).

## Sources

| # | Source | Access | Used for | Priority | ⚠️ Freshness check before each build |
|---|---|---|---|---|---|
| 1 | [CDER NME & New Biologic Approvals compilation](https://www.fda.gov/drugs/drug-approvals-and-databases/compilation-cder-new-molecular-entity-nme-drug-and-new-biologic-approvals) (+ data dictionary) | xlsx | Candidate pool, indication at approval, FDA designations | Core | Newer yearly edition? Spot-check `Approved Use(s)` vs. approval letters |
| 2 | [Drugs@FDA data files](https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files) | zip (tab-separated) | Sponsor, approval date, submission class, route/form, later indications, label links | Core | Weekly: re-download |
| 3 | [NDC Directory](https://www.fda.gov/drugs/drug-approvals-and-databases/national-drug-code-directory) + NDC excluded file | zip (tab-separated) | NDC ↔ brand × route group, market category | Core | Daily: re-download |
| 4 | Medicaid SDUD (data.medicaid.gov, one dataset per year) | API (national rows per year) | Quarterly TRx (analogs + competitors), units per Rx | Core | CMS republishes years; record last-modified; latest 1–2 quarters incomplete |
| 5 | RxClass API (`rxnav.nlm.nih.gov/REST/rxclass`) | API | Class narrow (ATC 4) and broad (ATC 3) | Core | ATC revised yearly: record version |
| 6 | Original approval labels (URLs in Drugs@FDA `ApplicationDocs`) | PDF | **Agent extraction:** indication, dosing, days supply, line of therapy, boxed warning at launch | Core | Fixed; confirm it's the ORIG label |
| 7 | ClinicalTrials.gov API v2 | API | **Agent extraction:** comparators, competitors (line of therapy comes from the ORIG label only, decisions.md 2026-11-19) | Core | Changes daily: date-stamp pulls |
| 8 | Press releases (company sites) + [SEC EDGAR](https://www.sec.gov/edgar/search/) filings | web / API | **Agent extraction:** launch date, competitors at launch | Core | Fixed once found; save a copy |
| 9 | [Novel Drug Approvals reports](https://www.fda.gov/drugs/development-approval-process-drugs/novel-drug-approvals-fda) | web / PDF | First-in-class; approvals after the NME compilation (competitors) | Core | Yearly |
| 10 | [FDA REMS list](https://www.accessdata.fda.gov/scripts/cder/rems/) | web | REMS at launch (distortion flag) | Flags | As updated |
| 11 | [Orange Book](https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files) + [Purple Book](https://purplebooksearch.fda.gov/) | tab-separated / CSV | Generic/biosimilar entry (distortion flag). v1 uses Purple Book (351(k) products) + Drugs@FDA ANDAs to find generic NDCs, then SDUD for the entry quarter; Orange Book not used yet | Flags | Monthly: re-download; Purple Book URL is per month (update it in `pipeline/fda.py`) |
| 12 | Medicaid & CHIP enrollment (data.medicaid.gov, "State Medicaid and CHIP Applications, Eligibility Determinations, and Enrollment Data") | API | Enrollment-shock flag (no curve normalization in v1) | Flags | Monthly; record last-modified |
| 13 | [Medicare Part D Spending by Drug](https://data.cms.gov/summary-statistics-on-use-and-payments/medicare-medicaid-spending-by-drug/medicare-part-d-spending-by-drug) | CSV per release | Days-supply cross-check (units per claim) | Optional | New release yearly |
| 14 | SEER, CDC (NHANES, BRFSS, WONDER), GBD, literature | web / tables / papers | Full epi funnel (optional ceiling path) | Optional | SEER updates each April; save a copy |
| 15 | Treatment guidelines (e.g. NCCN) | read manually | Line-of-therapy definitions | Reference | Check version cited |

**Out of scope for now:** Medicaid Spending by Drug, Part D formulary files, NADAC (fills conversion, access scenarios and pricing aren't in the demo).

## Approved source list

Sources 6–10 (original approval labels, ClinicalTrials.gov, press releases / SEC EDGAR, Novel Drug Approvals, the REMS list), plus Drugs@FDA (source 2) for checking competitors' approval dates, are the only sites the Label Research Agent may read ([implementation_plan.md](implementation_plan.md), Stage 1). The list lives in `analog_finder/config/approved_sources.yaml`.
- Every fetch goes through one gate (`analog_finder/research/sources.py`), which refuses any site not on the list, including a redirect to an unlisted site. Hosts match exactly: a subdomain counts only if it's listed itself. With a field, the host must be listed for that field (a press-release site can't supply dosing).
- The model's web search may **suggest** names and pages from any site, never evidence: a name counts only once confirmed on a listed source, and a page is fetched only if the gate allows it. Suggestions are logged; refused URLs go to `data/raw/research/refused.csv` (decisions.md 2026-12-01).
- Press-release sites are company sites, so they're added to the list one by one as they're found, each approved only for its own analog and under the company's part of the site. SEC-registered companies' launch statements come from 8-K exhibits instead. Newswires and reprint sites (FiercePharma, BioSpace) aren't sources.
- Downloads follow the `pipeline/common.py` conventions (~2 req/s, retries, saved unchanged under `data/raw/research/<host>/` with a manifest). SEC hosts need `SEC_USER_AGENT` in `.env`.

## Source rules

| Source | Rule |
|---|---|
| NME compilation | `Approved Use(s)` = indication at original approval. Normalize double-spaced headers. |
| Drugs@FDA | Original approval = earliest `ORIG` + `AP`; same-day ties go to the Type 1 (NME) submission, then the lowest number (Savaysa ORIG-1, Rydapt ORIG-2). Later indications = `EFFICACY` supplements and type 6/9/10 applications, but an efficacy supplement can also be new clinical data, so treat them as *possible* expansions. Match on application number. |
| NDC Directory | Current listings only: add the excluded file + NDCs seen in SDUD. `0069-0187` → `000690187`. Keep NDA/BLA. Route group from `ROUTENAME` (oral, subcutaneous, IV…). Excluded-file rows have no route: use the earliest listed NDC under the same application. If no NDC under the application has a route (kits such as Trikafta list a blank route; fully delisted applications such as Ocaliva), use the route in Drugs@FDA Products (`TABLET;ORAL` → oral; `ORAL-28` → oral). Repeated routes collapse (`SUBCUTANEOUS; SUBCUTANEOUS` → sc). Drugs@FDA's `INJECTABLE;INJECTION` doesn't say sc, IV or IM, so those brands stay out of the pool and are listed in `checks.md`. Under a later application, keep only NDCs with the brand's name (NDA213051 carries Rybelsus and Ozempic tablets). |
| SDUD | National rows (`state = XX`); sum FFSU + MCOU; join on 9-digit NDC, not `product_name` (truncated). Suppressed rows (< 11 Rx) are imputed: `trx` = reported rows + 5 per suppressed row, with `trx_low` (1 per row) and `trx_high` (10 per row) as bounds and `trx_reported` kept. A quarter with no SDUD row for any of the analog's NDCs is 0 TRx (SDUD has rows only for paid / dispensed prescriptions and reports no explicit zeros). **Model assumptions, not confirmed with CMS:** no row = 0 Rx, and a suppressed row is < 11 Rx, i.e. no secondary suppression in the national rows, which would make 10 too low a ceiling. Units and reimbursement are not imputed. Pull whole years: all `XX` rows of each year from the datastore API (8,000 rows/page, ~3.5 min/year), saved to `data/raw/sdud/national_<year>.csv`. |
| Medicaid & CHIP enrollment | Updated rows only (`final_report = Y`); sum `total_medicaid_and_chip_enrollment` over states, average the months of each quarter. Covers 2013-09, then 2017-06 on: no baseline for the 2014 expansion. Saved to `data/raw/enrollment/enrollment.csv` |
| RxClass | Narrow = ATC level 4 (e.g. CDK inhibitors); broad = ATC level 3 (looked up by id, e.g. `L04A IMMUNOSUPPRESSANTS`) or a manual family (e.g. JAK family); therapeutic area = ATC level 1. FDA's pharmacologic class can be too broad. RxClass returns the classes of every product with the ingredient: for single-ingredient brands keep only classes found on the ingredient itself (not combination products: empagliflozin is SGLT2, not "combinations"), and drop topical / eye classes (ATC D, S) when another class remains (ruxolitinib is JAK, not the dermatitis class of its cream). Classes still several are listed in `checks.md`. |
| Labels | ORIG label only. DailyMed is the *current* label. URL: Drugs@FDA `ApplicationDocs` (type 2 = Label, `ORIG`); `python -m pipeline.labels <ApplNo>` downloads it and extracts text (when Drugs@FDA files the original label under a supplement row, e.g. Caplyta's `209500s000lbl.pdf`, the `s000` label is used); `python -m pipeline.labels --check` checks every label quote in `analog_evidence.csv` against its label. |
| ClinicalTrials.gov | Phase 3 + Phase 2 started before approval. "Adjuvant" in metastatic trials usually means *prior* therapy. |
| Press releases / SEC | Launch date = first commercial availability. "Expected to be available" is a forecast, never a launch date. Cross-check with first SDUD quarter. SEC EDGAR requires a descriptive `User-Agent` (`SEC_USER_AGENT` in `.env`). |
| Agent-read sources | Approved-source list only. Every extracted value saved with a verbatim quote + link and a `quote_check` (verbatim / partial / not_checked, against the fetched page), as an `approved=false` row; a person approves it once. # competitors at launch: names suggested by search, each confirmed by code (Drugs@FDA, generic entry, the competitor's ORIG label) (`[derived, verify each date]`). |
| Part D | `Overall` manufacturer row; sum formulations to brand. |
| Epi | Save each page/table to `data/raw/epi/` with URL + access date. |
| Guidelines | Licensed: cite, don't scrape. |

## Pull conventions
- Bulk files > APIs > HTML scraping.
- Raw files go to `data/raw/<source>/` (gitignored), unchanged.
- **Manifest per source:** URL, download date, version / last-modified, file hash, row count. This is how stale files are caught.
- Re-download FDA and CMS files right before any final build.
- Throttle APIs (~1–2 req/s), descriptive `User-Agent`, keys in `.env` (incl. `GEMINI_MODEL` and `SEC_USER_AGENT` for the Analog Finder; never commit your own `SEC_USER_AGENT`).

## Data limits to state in the app
- Pharmacy-dispensed drugs only; no medical-benefit (clinic-administered) data.
- Analog curves are Medicaid (low income), not commercial.
- Distribution data for recent competitors may be unavailable (kept private by manufacturers).
- Enrollment shocks (2014 expansion, COVID, 2023–24 unwinding) and label expansions distort curves; flagged per analog.
- Suppressed counts (< 11 Rx) are imputed at 5 per row; small drugs' curves rest partly on that assumption (`imputed_share`, `low_volume`).
- We assume, without CMS confirmation, that a quarter with no SDUD row is 0 Rx and that a suppressed row is < 11 Rx.
