# 2026-11-17: Analog Finder step 1, plumbing

Christina, `ch/step-01-plumbing`

added `analog_explorer/` with config (`scoring.yaml`, `approved_sources.yaml`), `scenarios/torevia.yaml`, `io.py`, `llm.py` and 37 offline tests; spec in `analog_explorer/docs/components/plumbing.md`. Approved evidence: the latest `approved_at` wins (file order until that column exists). Scenario overrides change only the keys they name; unknown keys fail. Default weights are provisional until step 5. Plan contract: the evidence field is `n_competitors_at_launch`. No pipeline code or data changed.
