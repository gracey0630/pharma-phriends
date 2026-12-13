# memo (curve page download)
Purpose: the PDF leadership reads (user journey: results reach brand leadership and finance "through the memo and final presentation"). One page for the drug and the curve, one or more for the analogs and the evidence.

Run: "Memo (PDF)" on the app's curve page, once at least 3 analogs are confirmed. Built when clicked; nothing is saved.

Input: `memo.MemoInputs`, gathered by `app/state.py` (`memo_inputs`) from what the curve page shows: the target's profile, the confirmed analogs (rank, similarity, weight, launch quarter, the "alike" points of their summary card), the rejected ones with reasons, the uptake curve, the typical-drug curve, each analog's curve, approved label evidence for the confirmed analogs (value, quote, link), `curve.CAVEATS`, who prepared it, the date, the data mode and whether `use_evidence` was on.
Output: PDF bytes (US letter).

Layout:
1. Title, prepared by / date / data mode, one-line purpose; **Read before using**: the caveats plus the evaluation result (first, so leadership reads them before the numbers; moved from the end 2026-12-10); **The drug** (indication, patients, class, route and form, line of therapy, dosing, competitors, order of entry, launch); **Uptake curve** (weighted, range, each analog, typical drug dashed; year lines) and the year 1/2/3/5 table (weighted, range, typical, # analogs).
2. **Analog set** with why (up to 3 card points each) and upper-bound note; **Considered and rejected**; **Label evidence (approved)** with quotes and clickable links, or a line saying there's none.

Decisions made:
- **matplotlib only** (`PdfPages`), already pinned: no new dependency. DejaVu Sans, TrueType embedded (`pdf.fonttype` 42); the app's palette.
- **Same numbers as the page:** built from the same objects, so the memo can't disagree with the screen. "≤" marks upper bounds as on the page.
- **The evaluation result is always stated** (decisions.md 2026-11-18): matched analogs weren't yet more accurate than the typical drug on average. With `use_evidence` on (`MemoInputs.use_evidence`, from the config the analogs were matched with; decisions.md 2026-12-11) it adds that these analogs were also matched on approved label reads, and that on the 44 past launches with reads that didn't measurably change accuracy (step 15, decisions.md 2026-12-13). The caveats are `curve.caveats(use_evidence)`, so the label-reads caveat prints too.
- **Caveats first** (2026-12-10, team feedback): "Read before using" opens page 1, so it's read before any number. To keep page 1 whole with a long drug profile, the curve shrinks from 3.3 in to as little as 2.4 in rather than leave the year table alone on page 2.
- **Footer on every page:** drug, data mode ("Demo data" makes a demo memo recognizable), "Illustrative, not a forecast", date.

Open questions:
- Add the ceiling (journey step 3) once it exists in the app.
