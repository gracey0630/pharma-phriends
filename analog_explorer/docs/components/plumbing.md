# plumbing (step 1)
Purpose: one place to load config, processed tables and approved evidence, and one wrapper for the language model, so later steps never reimplement them.

Input:
- `analog_explorer/config/scoring.yaml` (defaults) and `analog_explorer/scenarios/<scenario>.yaml` (overrides)
- `data/processed/`: analog_features, candidate_pool, launch_curves, bass_fits, analogs
- `data/reference/analog_evidence.csv`
- `.env`: `GEMINI_API_KEY`, `GEMINI_MODEL` (optional)
- `analog_explorer/config/llm_prices.yaml`: price per model (input, output, cached input, search query), with the date checked and the source

Output ([Shared contracts](../../../docs/implementation_plan.md#shared-contracts)):
- `io.load_config(scenario)` → merged config: `filters`, `weights`, `top_k`, `embedder`, `embedding_models`, `paths` (absolute), `scenario`
- `io.load_tables()` → `{name: DataFrame}` for the five processed tables
- `io.load_approved_evidence(analog_ids=None)` → wide approved evidence, index `analog_id`, columns `<field>`, `<field>_quote`, `<field>_url` for `line_of_therapy`, `n_competitors_at_launch`, `launch_date`, `dosing_frequency`
- `io.write_scenario_outputs(scenario, {name: df})` → `data/scenarios/<scenario>/<name>.csv`, names limited to `analog_recommendations`, `analog_weights`, `uptake_curve`
- `llm.get_llm()` → `GeminiLLM` when `GEMINI_API_KEY` is set, else `FakeLLM`; both have `.generate_json(prompt, schema, thinking="low") -> dict`, `.search(prompt, title, thinking="high") -> SearchResult(text, links, queries)`, `.name`, `.usage` (one `Usage` per call: tokens, search queries, `cost_usd`), `.cost` (USD so far) and `.priced`
- `python -m analog_explorer.io --scenario torevia` prints the merged config and what loads

Depends on: step 0 docs; `pipeline/build.py` (`EVIDENCE_COLS`, `EVIDENCE_FIELDS`: one evidence schema); `pipeline/common.py` (`ROOT`, `env()`).

Decisions made:
- **Two approved rows for one analog and field:** the latest `approved_at` wins. Rows without `approved_at` (all current rows: the column doesn't exist yet) count as oldest, and ties go to the later row in the file, as in `pipeline/features.py`. Once step 11 adds `approved_at`, a dated approval beats an undated one.
- **Scenario overrides replace only the keys they name**, recursing into nested blocks. `preferences` overrides feature weights; `config` overrides any other `scoring.yaml` key. An unknown key is an error, so a typo (`atc_4`) fails instead of being ignored. Weights must be numbers ≥ 0.
- **FakeLLM** returns a fixture keyed by the schema's `title` (the prompt type, e.g. `summary_card`), deep-copied; with no fixture it returns a skeleton of the schema (first enum value, `""`, `0`, `False`, `[]`). Deterministic and offline. Both LLMs check the schema's `required` keys are present and raise `LLMError` otherwise.
- **Gemini** JSON calls use `response_mime_type="application/json"`, `response_json_schema=<schema>` (google-genai 3.4.0; checked on the first live run, Latuda, 2026-12-02). A key without `GEMINI_MODEL` is an error, not a silent default, because model ids change.
- **No `temperature`** (decisions.md 2026-12-01): Gemini 4 ignores it and later models reject it.
- **Timeout:** each request gets 5 minutes (`TIMEOUT_S`, the client's `HttpOptions.timeout`); one that times out is retried once, then raises `LLMError`. A search with `high` thinking takes 1–2 minutes; on the first live competitor run (2026-12-06) one request hung for 40 minutes with no timeout set. A timed-out request may still be billed by Google and isn't in `.usage`, so a run's cost can be slightly under the bill.
- **Rate limits and overload:** a request refused with 429 (rate limit or quota) or 500 / 503 (overloaded) is retried once after `RETRY_WAIT_S` (30 s). A second 429 raises `QuotaExhausted` (a kind of `LLMError`), which stops a research run (extract.md); a second 500 / 503 raises `LLMError`. Other errors (e.g. 400) aren't retried.
- **Thinking level per call** (`minimal` / `low` / `medium` / `high`; anything else is an error): label fields and cards `low`, launch dates `medium`, competitors `high`. Defaults: `low` for `generate_json`, `high` for `search`.
- **Search call** (`.search(prompt, title)`): Google Search grounding, plain text out (no JSON schema). Returns the text, the `(title, uri)` links Google cited (deduplicated) and the queries it ran. The links are Google redirects: callers log them and never fetch them (decisions.md 2026-12-01). An empty answer is an `LLMError`. `title` names the prompt type, for `FakeLLM` fixtures.
- **Token use and cost:** every call records the response's `usage_metadata` (prompt minus cached, cached, tool-use prompt, answer, thinking) and the number of search queries, priced from `llm_prices.yaml`. Counted on the safe side so a cap never under-counts: thinking is output (as Google bills it), the tool-use prompt is charged as input, and every search query is charged although the first 5,000 a month are free. A model not in the file records tokens with `cost_usd = None`. Prices for `gemini-4-hydrogen` (Standard paid tier, checked 2026-12-06): $1.50 / 1M input, $7.50 / 1M output, $0.075 / 1M cached, $14 per 1,000 search queries.
- **FakeLLM** search fixtures are a `SearchResult`, a string or a list taken in order; `cost_per_call` gives each call a made-up cost for tests of `--max-cost`. It records each call's thinking level in `.thinking`.
- **Evidence field name** is `n_competitors_at_launch` (as in `analog_evidence.csv` and data_model.md), not `n_competitors`; the plan's contract is updated to match. The scoring feature stays `n_competitors`.
- **Default weights in `scoring.yaml` are provisional** (low for ATC class and area, 1.0 otherwise) until step 5 confirms them.
- **Dependencies** live in `analog_explorer/requirements.txt` (`-r ../requirements.txt` plus google-genai, pyyaml, pytest); scikit-learn, transformers, torch and streamlit are added by the steps that need them.

Open questions:
- ~~Rows marked rejected in review need a representation~~ Settled in step 12: `approved=rejected` (review.md).
- ~~`pipeline/features.py` resolves duplicate approvals by file order only~~ Settled 2026-11-30: `pipeline.common.latest_approved` is the one rule, for `io`, `analogs.csv`, `analog_features` and launch quarters.

Done when: `pytest analog_explorer/tests` passes offline ✅ (37 tests); loading Torevia's config prints merged weights ✅ (`python -m analog_explorer.io --scenario torevia`). Thinking, search and cost (2026-12-06): 13 new tests on a stub client and `FakeLLM`; not yet run live.
