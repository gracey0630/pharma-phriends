# 2026-12-13: A second example drug (Cefrava) and the tick for an edited quote

Grace (with Claude Code), straight to `main` (small)

- **Cefrava (tozagepant)**, `analog_explorer/scenarios/cefrava.yaml`: a second fictional drug, so the demo shows the app with more than one drug. An oral CGRP antagonist for acute migraine (N02CD, as needed, 3 competitors at launch: Ubrelvy, Nurtec ODT, Reyvow). Find analogs ranks Nurtec ODT, Qulipta, Ubrelvy, Reyvow, then unrelated nervous-system drugs (Wakix); Qulipta is preventive, a natural reject. "As needed" dosing isn't scored (no doses per week). Hand-written, so the app can only "Save as a new drug" from it; make a copy there to show saving and deleting.
- **Review page bug:** editing a verbatim quote needs the source tick, but the tick was only drawn for quotes that needed it already, and a form doesn't redraw before it's submitted, so there was nowhere to tick. For those quotes the tick now sits under the quote box in "Edit the quote". Test: `test_review_page_edited_verbatim_quote_can_be_ticked_and_approved`.
