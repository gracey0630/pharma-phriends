# 2026-12-08: Label Research Agent, first live batch on Torevia's 37 analogs

Grace, `main` (01288fc, e2be7e1); rules in `gy/torevia-label-reads`

`gemini-4-hydrogen` on Torevia's 37 analogs (tier 1: the 5 expected; tier 2: the 32 other oral nervous-system analogs). Line of therapy and dosing for all 37 (74 reads: 72 verbatim, 2 partial on Onfi from line numbers in its label PDF) and launch dates for 9 from SEC filings (each in the same quarter as its first Medicaid Rx). No competitors in this batch (the 9 competitor counts are the build session's, log -1). 64 model calls, 596k input / 71k output tokens, ≈ $1.42 at list price ($1.50 / $7.50 per M), measured from Gemini usage metadata by a wrapper outside the repo (`--max-cost` came after this batch, PR #30).

Review: 15 approved (Grace), among them a correction row for Aptiom (line of therapy `later`); 69 waiting. Reading rules in decisions.md: 2026-12-06 (several indications → the least restrictive line; adjunctive / add-on = `later`; dosing values `once daily` / `twice daily` / `three times daily` / `four times daily` / `as needed`) and 2026-12-07 (forecasts shown, the reviewer decides with the "checked against the source" tick; agreed in the PR #29 review, in code in the label-reader follow-up PR). Applied by hand until the label prompt has them (build session's follow-up PR, which also fixes `score.doses_per_week` reading "3 times daily" as once daily).

Test fix (01288fc): the two CLI tests built the work queue from the team's evidence file, so they failed once Latuda had rows; they now use their own file.

Left: 28 launch dates for a person (`--source-url`):
- forecast only (13): Caplyta, Ampyra, Aptiom, Azstarys, Epidiolex, Firdapse, Hetlioz, Horizant, Nuplazid, Ongentys, Sunosi, Viibryd, Ztalmy (the forecast's filing is in the run reports; the actual launch is likely in the next 10-Q);
- SEC filer, nothing found (5): Vraylar, Belsomra, Potiga, Qulipta, Diacomit;
- not SEC-registered (10): Latuda, Rexulti (pages in `approved_sources.yaml`), Brintellix, Briviact, Dayvigo, Nourianz, Onfi, Quviviq, Xadago, Xcopri (a company source has to be approved first).
