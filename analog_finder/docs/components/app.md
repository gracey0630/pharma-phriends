# app (steps 12 and 14, with step 13's cards)
Purpose: the Analog Finder in the browser. A forecaster sees where the work stands, reviews the agent's label reads, confirms or rejects candidates with a summary card each, and gets the similarity-weighted uptake curve. Every page shows what the code modules compute; none re-implements a rule.

Run from the repo root: `streamlit run analog_finder/app/Home.py`.

Input: the scenario YAML (`analog_finder/scenarios/`), `data/processed/` (as the CLI), `data/reference/analog_evidence.csv`, `data/scenarios/<scenario>/` (decision log, weights, curve). In demo mode, copies of the last two (below).

Output: the same files the CLI and the spreadsheet write, in the same formats: evidence decisions (`review.decide`), `analog_recommendations.csv` after each confirm / reject / restore, `analog_weights.csv` and `uptake_curve.csv` when they change.

## Screens

| Page | File | What it does | Code it uses |
| --- | --- | --- | --- |
| Find analogs (`/finder`, the forecaster's landing page) | `views/finder.py` | The top 5 as cards; confirm, or reject with a reason (the next-ranked comes in); rejected list with restore; start over; the analog set and progress to 3. Each card's **Characteristics and their data** lists every weighted similarity characteristic: the target's value, the analog's, its score × weight, and the data the analog's value comes from (FDA novel approvals list for the indication, NLM RxClass for ATC classes, the label read with its status, reviewer and quote for line of therapy, dosing and # competitors), plus a button that opens Review label reads on that analog. A "Show second opinion" toggle (off by default, disabled without a key) adds the side-by-side panel and an "AI #k" on each card (`llm_rank.md`) | `finder/loop.py`, `finder/summarize.py`, `finder/llm_rank.py`, `state.characteristics` |
| Uptake curve (`/curve`) | `views/curve.py` | Weighted curve, band and analog lines (one colour each, a legend with weights, names at the line ends; hover a line or click legend entries to pick lines out), and the typical-drug curve (dashed); years 1, 2, 3, 5 with a Typical column; caveats behind a "Read before using" popover (closed until clicked; the memo PDF prints them in full); weights with overrides; Bass fits; CSV downloads and the memo PDF | `finder/curve.py`, `memo.py` |
| Overview (`/overview`) | `views/overview.py` | The drug's profile; one row per stage (analog set, uptake curve, label evidence behind the matches) with its status and a link; scope and data limits | `review.counts`, the finder session, `curve` |
| Review label reads (`/review`) | `views/review.py` | Waiting / approved / rejected / all, filter by field or analog, optional priority order; the selected read with an "Open source" button (primary for launch dates and competitor counts, which are checked on the source) and who read it, its source excerpt, checks and the forecast warning (`review.is_forecast`); approve, edit (with "Reset to the original quote") or reject. The label reviewer's only page | `research/review.py` (step 12) |
| Backtest (`/backtest`) | `views/backtest.py` | Pick a past launch (default Caplyta); the finder picks its analogs with it held out; predicted vs actual vs typical-drug curve, the two Q0–Q12 gaps, the picks; on request, the same for every usable analog (`evaluate.run`, ~20 s, cached) | `backtest.py`, `evaluate.py` |

`Home.py` sets up the page, the sidebar (scenario, your name, data mode) and the navigation for the role. `state.py` holds what a page reads and writes and the finder session; `ui.py` the shared styles and components; `demo.py` the demo data. Pages live in `views/`, not `pages/`: Streamlit treats a `pages/` folder as its older file-based navigation until `st.navigation` runs, so a link straight to `/finder` after a restart showed "Page not found".

## Roles (decisions.md 2026-12-08)
The app has two views, and the role is set where the app is launched, never picked in the app: `ANALOG_FINDER_ROLE` in the environment or `.env` (`state.role`).
- **Forecaster** (the default): every page, in forecast order: Find analogs (where the app opens), Uptake curve, Overview; then, under "Check the data", Review label reads and Backtest.
- **Label reviewer** (`ANALOG_FINDER_ROLE=reviewer`): Review label reads only, with no navigation and no scenario box, and the page doesn't name the drug being forecast ("Priority reads first" instead of "Torevia's analogs first"). A label reviewer can be someone hired for the reads who needs no forecasting context. Any other value of the setting gives this view, the smaller one.
- **Not access control.** Anyone who can edit `.env` or the environment can change the role; a login (who you are decides the role) is a later extension. Run a reviewer's copy with the setting fixed where they can't change it.

## Data modes
- **Demo data** (default without `GEMINI_API_KEY`): the team's evidence file plus 15 sample agent reads for Torevia's 5 analogs, and the committed Torevia session, copied to `data/cache/app_demo/` (gitignored). Every decision goes to the copy; "Reset demo data" deletes it. The team's files are never written.
- **Team files** (default once `GEMINI_API_KEY` is set): `data/reference/` and `data/scenarios/`, as the CLI uses them. Commit them when you're done.
- **The sample reads** (`app/demo_evidence.csv`, made by `python -m analog_finder.app.demo`) are made the honest way: step 11's own readers run on the real ORIG labels with `FakeLLM` answering with quotes copied from those labels, and the competitor count is checked in Drugs@FDA by the step-11 code. So they carry real quote checks (the 10 label quotes verbatim; the 5 competitor counts not checked, as they aren't label quotes) and real notes, marked `extracted_by = agent:fake`. They're replaced by real agent rows once the key is in: switch to Team files and run `python -m analog_finder.research`.

## Decisions made (step 14's questions)
- **Loop state:** a `CandidateQueue` in session state, resumed from `analog_recommendations.csv` on first load (as the CLI's `--resume`), saved after each decision. A log that no longer replays (the candidates changed) starts fresh, with a notice.
- **Weight overrides:** a table with an override (0 to 1) and a required reason per analog, checked by `curve.weights` before it's used, saved in `analog_weights.csv`; on the next visit they're read back if the confirmed set is the same, else from the scenario YAML's `weight_overrides`.
- **The curve shows from 3 confirmed** (D3's stop rule); before that the page says how many more are needed. Values whose analogs lack a confirmed peak show as "≤".
- **Restore** puts a rejected candidate back on the list (`loop.restore`); **Start over** clears the scenario's decisions after a confirm step.
- **Source links** everywhere go through `review.link` (http(s) only, percent-encoded), as on the review page.
- **Your name** is required to decide, on every page (saved as `approved_by` and `decided_by`); buttons are disabled until it's typed. The app doesn't read the OS user name.
- **Cards** are step 13's (`summarize.Summarizer`, unchanged), with the same `summaries` setting as the CLI (`scoring.yaml`: `template` now; `auto` uses Gemini once a key is set). A card is made once per session for the same facts, so the model is never asked twice for one card; a badge says who writes them, a card whose model text failed the fact check says why, and a setting that can't run (`gemini` without a key) shows a warning and template cards. The page shows the headline without the rank, name and similarity the card already has above it.
- **Typical-drug curve** (decisions.md 2026-12-02): the median share of peak of every usable analog in the target's route group (`curve.typical_curve`, the evaluation's all-analog median), drawn dashed on the curve page, so the forecaster sees whether the confirmed analogs differ from a typical launch. Not a forecast either; it doesn't change the weighted curve or any saved file.
- **Memo PDF** (`memo.py`, spec `memo.md`): a download on the curve page, built when clicked from what the page shows; nothing is saved.
- **Backtest** (`backtest.py`, spec `backtest.md`): one row of the evaluation, shown in full; read-only.
- **Files are written only on a decision** or when the weights or curve actually change, so opening a page changes nothing (tested: the app resumes the CLI's Torevia session and gets byte-identical outputs).

## Design system
Based on [impeccable](https://github.com/pbakaus/impeccable)'s product-UI guidance: a working tool, so the design serves the task, color carries meaning, and the same thing looks the same everywhere.

- **Color, by role.** Ink `#17262B` on a near-white ground `#FBFCFC`; panels `#EEF2F3`, rules `#D3DCDF`, secondary text `#5B6B70`. One accent, Rx teal `#0B6E80`, only for actions, selection, focus and the weighted curve. The curve chart's analog lines take `ui.ANALOG_COLORS` (blue, orange, violet, yellow, red) in confirmation order, so a colour stays with its analog when weights change; past the 5th they're gray, never a repeated hue. Checked with the dataviz palette rules (2026-12-07): neighbouring colours ≥ 15 OKLab ΔE apart and ≥ 8 under colour-blindness simulation; each ≥ 6 from the teal, which is also thicker; no green or aqua, too close to the teal for colour-blind readers. Orange and yellow are under 3:1 contrast, so every line also has its name at its end, in ink, and in the legend. Status colors only for status: green approved / confirmed, amber waiting / warning flags, red rejected / errors. The "Demo data" badge is amber (orange), so a sandbox session is hard to miss (was violet until 2026-12-03). Violet marks only the AI's second opinion (`llm_rank.md`; the Backtest page's "Held out" badge is gray): a pale violet panel, its rows tinted blue (AI only), teal (recommender only) and amber (moved). The sidebar is a dark teal rail (`#12313A`) so navigation reads apart from the work. Theme in `app/.streamlit/config.toml`.
- **Type.** IBM Plex Sans for the interface (one family, weights 400–600), Plex Mono for IDs (`latuda_oral`), and Plex Serif **only** for words quoted from a source document. Fixed scale on a 15 px base (title 1.625 rem, section 1.1 rem); tabular figures throughout so numbers line up. Fonts are served from `app/static/fonts/` (SIL Open Font License, `OFL.txt`), so the app needs no network.
- **The source excerpt** (`ui.excerpt`) is the one signature element: a quote in serif on white with square corners, like the label it came from, under a strip naming the source, linked (underlined, with ↗). On the review page an "Open source" button and the reader (`ui.provenance`, an agent's name in bold) sit above it. Used for evidence quotes on the review page, indications and sources on cards.
- **Components** (`ui.py`): page header with a one-line lede; fact list (label / value); score bars (feature score, then weight); short point lists; status badges from one map per kind (review status, quote check, decision); small tables with right-aligned figures; a side panel that stays in view on long pages.
- **States.** Every list has an empty state that says what to do next ("Confirm at least 3 analogs…", "Every label read is decided…"); disabled buttons say why; each decision confirms with a toast; errors from the code modules are shown as they're raised.
- **Not used:** gradient text, decorative icons or emoji, colored side stripes on cards, hero metrics, a grid of identical cards; color is never the only signal (badges carry a word and an icon).

Depends on: streamlit 1.67.0 and altair (already in `analog_finder/requirements.txt` through streamlit). No new packages.

Open questions:
- One reviewer per batch still commits the evidence file (Working agreements); the app doesn't lock it. Decides: team, if two people start reviewing at once in step 15.
- Correcting an approved value in the app (review.md's open question).

Done when: rejecting a candidate shows the 6th-ranked one with a new card ✅ (`tests/test_app.py`, and in the browser); confirming 5 shows the weighted curve, band, Bass table and caveats ✅ (the demo session; `tests/test_app.py` checks 3 and the resumed 5); every page runs headless ✅.
