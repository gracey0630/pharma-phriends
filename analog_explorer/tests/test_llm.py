import json
from types import SimpleNamespace

import pytest

from analog_explorer import llm

CARD = {
    "title": "summary_card", "type": "object", "required": ["headline", "similarities"],
    "properties": {
        "headline": {"type": "string"},
        "similarities": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "n_shared": {"type": "integer"},
        "extra": {"type": "object", "properties": {"flag": {"type": "boolean"}, "note": {"type": ["null", "string"]}}},
    },
}


# --- FakeLLM ----------------------------------------------------------------------------------------------

def test_fake_returns_fixture_by_schema_title():
    fixture = {"headline": "Close match", "similarities": ["same class"]}
    fake = llm.FakeLLM({"summary_card": fixture})
    assert fake.generate_json("prompt 1", CARD) == fixture
    assert fake.calls == [("summary_card", "prompt 1")]


def test_fake_fixture_is_copied():
    fake = llm.FakeLLM({"summary_card": {"headline": "x", "similarities": []}})
    fake.generate_json("p", CARD)["similarities"].append("mutated")
    assert fake.generate_json("p", CARD)["similarities"] == []


def test_fake_without_fixture_returns_schema_skeleton():
    assert llm.FakeLLM().generate_json("p", CARD) == {
        "headline": "", "similarities": [], "confidence": "high", "n_shared": 0,
        "extra": {"flag": False, "note": ""}}


def test_fake_fixture_missing_required_key_fails():
    with pytest.raises(llm.LLMError, match="similarities"):
        llm.FakeLLM({"summary_card": {"headline": "x"}}).generate_json("p", CARD)


def test_fake_is_deterministic():
    assert llm.FakeLLM().generate_json("p", CARD) == llm.FakeLLM().generate_json("other prompt", CARD)


# --- get_llm ----------------------------------------------------------------------------------------------

def _env(values):
    return lambda name, default=None: values.get(name, default)


def test_get_llm_without_key_is_fake(monkeypatch):
    monkeypatch.setattr(llm, "env", _env({}))
    fake = llm.get_llm({"summary_card": {"headline": "x", "similarities": []}})
    assert isinstance(fake, llm.FakeLLM)
    assert fake.generate_json("p", CARD)["headline"] == "x"


def test_get_llm_with_key_but_no_model_fails(monkeypatch):
    monkeypatch.setattr(llm, "env", _env({"GEMINI_API_KEY": "k"}))
    with pytest.raises(ValueError, match="GEMINI_MODEL"):
        llm.get_llm()


# --- GeminiLLM (stub client, no network) ------------------------------------------------------------------

PRICES = {"gemini-test": {"input": 1.50, "output": 7.50, "cached_input": 0.075, "search_query": 0.014}}
USAGE = SimpleNamespace(prompt_token_count=10_000, cached_content_token_count=2_000, tool_use_prompt_token_count=3_000,
                        candidates_token_count=500, thoughts_token_count=1_500)


class StubModels:
    def __init__(self, text, usage=None, grounding=None):
        self.text, self.usage, self.grounding, self.requests = text, usage, grounding, []

    def generate_content(self, model, contents, config):
        self.requests.append(SimpleNamespace(model=model, contents=contents, config=config))
        candidates = [SimpleNamespace(grounding_metadata=self.grounding)] if self.grounding else []
        return SimpleNamespace(text=self.text, usage_metadata=self.usage, candidates=candidates)


def _gemini(text, usage=None, grounding=None, prices=PRICES):
    models = StubModels(text, usage, grounding)
    return llm.GeminiLLM("key", "gemini-test", client=SimpleNamespace(models=models), prices=prices), models


def test_gemini_requests_json_with_schema():
    gem, models = _gemini(json.dumps({"headline": "h", "similarities": ["a"]}))
    assert gem.generate_json("the prompt", CARD) == {"headline": "h", "similarities": ["a"]}
    req = models.requests[0]
    assert req.model == "gemini-test" and req.contents == "the prompt"
    assert req.config.response_mime_type == "application/json"
    assert req.config.response_json_schema == CARD
    assert req.config.temperature is None  # Gemini 4 ignores it, later models reject it
    assert req.config.thinking_config.thinking_level.value == "LOW"  # the default for JSON calls
    assert not req.config.tools
    assert gem.name == "gemini:gemini-test"


@pytest.mark.parametrize("text", ["not json", None, json.dumps(["a list"]), json.dumps({"headline": "h"})])
def test_gemini_unusable_answer_fails(text):
    gem, _ = _gemini(text)
    with pytest.raises(llm.LLMError):
        gem.generate_json("p", CARD)


# --- thinking, search, usage and cost (decisions.md 2026-12-01) -------------------------------------------

def test_thinking_level_per_call():
    gem, models = _gemini(json.dumps({"headline": "h", "similarities": []}))
    gem.generate_json("p", CARD, thinking="high")
    assert models.requests[0].config.thinking_config.thinking_level.value == "HIGH"
    with pytest.raises(ValueError, match="thinking"):
        gem.generate_json("p", CARD, thinking="max")
    with pytest.raises(ValueError, match="thinking"):
        llm.FakeLLM().generate_json("p", CARD, thinking="hot")


def test_usage_and_cost_of_a_call():
    gem, _ = _gemini(json.dumps({"headline": "h", "similarities": []}), usage=USAGE)
    gem.generate_json("p", CARD)
    u = gem.usage[0]
    assert (u.title, u.kind, u.input_tokens, u.cached_tokens, u.tool_tokens, u.output_tokens, u.thinking_tokens) == \
        ("summary_card", "json", 8_000, 2_000, 3_000, 500, 1_500)
    # (8,000 + 3,000) x 1.50 + 2,000 x 0.075 + (500 + 1,500) x 7.50, per million
    assert u.cost_usd == pytest.approx((11_000 * 1.50 + 2_000 * 0.075 + 2_000 * 7.50) / 1e6)
    gem.generate_json("p", CARD)
    assert gem.cost == pytest.approx(2 * u.cost_usd) and gem.priced


def test_unpriced_model_records_tokens_without_cost():
    gem, _ = _gemini(json.dumps({"headline": "h", "similarities": []}), usage=USAGE, prices={})
    gem.generate_json("p", CARD)
    assert gem.usage[0].cost_usd is None and gem.usage[0].output_tokens == 500
    assert gem.cost == 0 and not gem.priced


def test_missing_usage_metadata_counts_zero():
    gem, _ = _gemini(json.dumps({"headline": "h", "similarities": []}))
    gem.generate_json("p", CARD)
    assert gem.usage[0].input_tokens == 0 and gem.cost == 0


def test_gemini_search_returns_text_links_and_queries():
    redirect = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc"
    grounding = SimpleNamespace(
        web_search_queries=["schizophrenia drugs approved 2010", "new antipsychotic FDA approval"],
        grounding_chunks=[SimpleNamespace(web=SimpleNamespace(title="fda.gov", uri=redirect)),
                          SimpleNamespace(web=SimpleNamespace(title="fda.gov", uri=redirect)),  # duplicate
                          SimpleNamespace(web=None)])
    gem, models = _gemini("Latuda (lurasidone), approved 2010 ...", usage=USAGE, grounding=grounding)
    res = gem.search("which drugs?", "competitor_search")
    assert res.text.startswith("Latuda") and res.links == (("fda.gov", redirect),)
    assert res.queries == ("schizophrenia drugs approved 2010", "new antipsychotic FDA approval")
    cfg = models.requests[0].config
    assert cfg.tools[0].google_search is not None and cfg.thinking_config.thinking_level.value == "HIGH"
    assert cfg.response_mime_type is None  # plain text
    u = gem.usage[0]
    assert (u.kind, u.search_queries) == ("search", 2)
    assert u.cost_usd == pytest.approx((11_000 * 1.50 + 2_000 * 0.075 + 2_000 * 7.50) / 1e6 + 2 * 0.014)


def test_gemini_search_without_text_fails():
    gem, _ = _gemini("")
    with pytest.raises(llm.LLMError, match="no text"):
        gem.search("p", "competitor_search")


def test_fake_search_fixtures_in_order():
    first = llm.SearchResult("Rexulti, Vraylar", (("x", "https://r/1"),), ("q1",))
    fake = llm.FakeLLM({"competitor_search": [first, "Caplyta"]})
    assert fake.search("a", "competitor_search") == first
    assert fake.search("b", "competitor_search") == llm.SearchResult("Caplyta")
    assert fake.search("c", "competitor_search") == llm.SearchResult("")
    assert fake.search("d", "other") == llm.SearchResult("")
    assert fake.calls[0] == ("competitor_search", "a") and fake.thinking == ["high"] * 4


def test_fake_cost_per_call():
    fake = llm.FakeLLM(cost_per_call=0.25)
    fake.generate_json("p", CARD)
    fake.search("p", "competitor_search")
    assert fake.cost == 0.5 and fake.priced and [u.kind for u in fake.usage] == ["json", "search"]
    assert llm.FakeLLM().cost == 0 and not llm.FakeLLM().priced


def test_price_file_has_the_agent_model():
    p = llm.load_prices()["gemini-4-hydrogen"]
    assert {"input", "output", "cached_input", "search_query", "checked", "source"} <= set(p)


# --- timeout (a request hung for 40 minutes on the first live competitor run, 2026-12-06) ----------------

class ReadTimeout(Exception):  # named like httpx's
    pass


class FlakyModels(StubModels):
    def __init__(self, text, failures):
        super().__init__(text)
        self.failures = list(failures)

    def generate_content(self, model, contents, config):
        if self.failures:
            raise self.failures.pop(0)
        return super().generate_content(model, contents, config)


def _flaky(failures):
    models = FlakyModels(json.dumps({"headline": "h", "similarities": []}), failures)
    gem = llm.GeminiLLM("key", "gemini-test", client=SimpleNamespace(models=models), prices=PRICES, retry_wait_s=0)
    return gem, models


class APIError(Exception):  # like google.genai.errors.APIError: the HTTP status in .code
    def __init__(self, code):
        super().__init__(f"{code} error")
        self.code = code


def test_timeout_is_retried_once():
    gem, models = _flaky([ReadTimeout("read timed out")])
    assert gem.generate_json("p", CARD)["headline"] == "h" and len(models.requests) == 1 and len(gem.usage) == 1


def test_second_timeout_is_an_llm_error():
    gem, _ = _flaky([ReadTimeout("1"), TimeoutError("2")])
    with pytest.raises(llm.LLMError, match="timed out twice"):
        gem.generate_json("p", CARD)


def test_other_errors_are_not_retried():
    gem, _ = _flaky([ValueError("bad request"), ReadTimeout("never reached")])
    with pytest.raises(ValueError):
        gem.generate_json("p", CARD)


# --- rate limits and overload (before the 37-analog run, 2026-12-07) ---------------------------------------

@pytest.mark.parametrize("code", [429, 500, 503])
def test_rate_limit_and_overload_are_retried_once(code):
    gem, models = _flaky([APIError(code)])
    assert gem.generate_json("p", CARD)["headline"] == "h" and len(models.requests) == 1


def test_429_twice_is_quota_exhausted():
    gem, _ = _flaky([APIError(429), APIError(429)])
    with pytest.raises(llm.QuotaExhausted, match="429"):
        gem.generate_json("p", CARD)
    assert issubclass(llm.QuotaExhausted, llm.LLMError)


def test_503_twice_is_an_llm_error_not_quota():
    gem, _ = _flaky([APIError(503), APIError(503)])
    with pytest.raises(llm.LLMError, match=r"failed \(503\) twice") as e:
        gem.generate_json("p", CARD)
    assert not isinstance(e.value, llm.QuotaExhausted)


def test_a_bad_request_is_not_retried():
    gem, _ = _flaky([APIError(400), APIError(429)])
    with pytest.raises(APIError):
        gem.generate_json("p", CARD)
