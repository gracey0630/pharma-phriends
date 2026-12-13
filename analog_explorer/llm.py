"""One interface to the language model: `.generate_json(prompt, schema)` and `.search(prompt, title)`.

GeminiLLM calls Gemini; FakeLLM returns fixed answers, so tests and runs without an API key are deterministic and
offline. Callers use get_llm() and never import google-genai themselves.

- generate_json: structured JSON output. The schema's `title` (e.g. "label_read", "summary_card") names the prompt
  type, which is how FakeLLM picks its fixture.
- search: Google Search grounding; returns plain text plus the links and queries Google used (SearchResult). The
  links are Google redirects: log them, never fetch them (decisions.md 2026-12-01).

Every call takes a thinking level ("minimal", "low", "medium", "high"); there is no temperature (Gemini 4 ignores it,
later models reject it). Every call appends a Usage record (tokens, search queries, cost from
config/llm_prices.yaml) to `.usage`; `.cost` is their total, which `--max-cost` reads.
"""
import copy
import json
import time
from dataclasses import dataclass
from pathlib import Path

import yaml

from pipeline.common import env

PRICES = Path(__file__).parent / "config" / "llm_prices.yaml"
THINKING = ("minimal", "low", "medium", "high")
TIMEOUT_S = 300  # per request; a search with high thinking takes 1-2 minutes, and one hung for 40 (2026-12-06)
RETRY_WAIT_S = 30  # before the one retry of a rate-limited (429) or overloaded (500, 503) request
RETRY_CODES = (429, 500, 503)


class LLMError(RuntimeError):
    """The model's answer couldn't be used (not JSON, missing required keys, or no text), or the request timed out
    twice."""


class QuotaExhausted(LLMError):
    """Gemini refused a request twice with 429: the daily search quota or the rate limit is used up. A run stops
    here rather than carry on without searches (research/__main__.py)."""


def _status(e):
    """The HTTP status of a google-genai API error (APIError.code), else None."""
    code = getattr(e, "code", None)
    return code if isinstance(code, int) else None


def _is_timeout(e):
    """A request that ran out of time (httpx, which google-genai uses, or Python's own)."""
    return isinstance(e, TimeoutError) or any("Timeout" in c.__name__ for c in type(e).__mro__)


@dataclass(frozen=True)
class SearchResult:
    text: str                   # the model's answer, plain text
    links: tuple = ()           # (title, uri) Google cited; uris are redirects, logged only
    queries: tuple = ()         # the search queries the model ran


@dataclass(frozen=True)
class Usage:
    """One call: what it used and what it cost (None when the model has no price)."""
    title: str
    kind: str                   # json | search
    input_tokens: int = 0       # prompt tokens, not cached
    cached_tokens: int = 0
    tool_tokens: int = 0        # tool-use prompt (search results fed back in)
    output_tokens: int = 0      # answer tokens
    thinking_tokens: int = 0
    search_queries: int = 0
    cost_usd: float | None = 0.0


def load_prices(path=None):
    """{model: {input, output, cached_input, search_query, checked, source}} from llm_prices.yaml."""
    return yaml.safe_load(Path(path or PRICES).read_text()) or {}


def cost(usage, price):
    """USD for one call's tokens and queries at `price` (one model's entry in llm_prices.yaml); None without one."""
    if not price:
        return None
    m = 1_000_000
    return ((usage["input_tokens"] + usage["tool_tokens"]) * price["input"] / m
            + usage["cached_tokens"] * price.get("cached_input", price["input"]) / m
            + (usage["output_tokens"] + usage["thinking_tokens"]) * price["output"] / m
            + usage["search_queries"] * price.get("search_query", 0))


def _check_required(answer, schema):
    if not isinstance(answer, dict):
        raise LLMError(f"expected a JSON object for '{schema.get('title', '?')}', got {type(answer).__name__}")
    missing = [k for k in schema.get("required", []) if k not in answer]
    if missing:
        raise LLMError(f"answer for '{schema.get('title', '?')}' is missing required keys {missing}")
    return answer


def _check_thinking(thinking):
    if thinking not in THINKING:
        raise ValueError(f"thinking must be one of {THINKING}, got {thinking!r}")


def skeleton(schema):
    """A minimal value that matches a JSON schema: first enum value, "", 0, False, [] or an object of those."""
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type", "object")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "null")
    if kind == "object":
        return {k: skeleton(v) for k, v in schema.get("properties", {}).items()}
    return {"string": "", "integer": 0, "number": 0, "boolean": False, "array": [], "null": None}[kind]


class _Metered:
    """Usage records and their total."""

    def _init_usage(self):
        self.usage = []

    @property
    def cost(self):
        """Total USD of every call so far (calls without a price count 0)."""
        return sum(u.cost_usd or 0 for u in self.usage)

    @property
    def priced(self):
        """Whether calls get a cost (the model is in llm_prices.yaml)."""
        return self.price is not None


class FakeLLM(_Metered):
    """Offline stand-in.

    generate_json returns `fixtures[schema['title']]` (a deep copy), else a skeleton of the schema. search returns
    `fixtures[title]`: a SearchResult, a string (text only) or a list of those, taken in order; else an empty result.
    `calls` records (title, prompt) and `thinking` the level of each call. `cost_per_call` gives each call a made-up
    cost, so tests can exercise --max-cost."""
    name = "fake"

    def __init__(self, fixtures=None, cost_per_call=0.0):
        self.fixtures = fixtures or {}
        self.calls, self.thinking = [], []
        self.price = {"fake": True} if cost_per_call else None
        self.cost_per_call = cost_per_call
        self._init_usage()

    def _record(self, title, kind, prompt, thinking):
        _check_thinking(thinking)
        self.calls.append((title, prompt))
        self.thinking.append(thinking)
        self.usage.append(Usage(title, kind, cost_usd=self.cost_per_call))

    def generate_json(self, prompt, schema, thinking="low"):
        title = schema.get("title", "")
        self._record(title, "json", prompt, thinking)
        answer = copy.deepcopy(self.fixtures[title]) if title in self.fixtures else skeleton(schema)
        return _check_required(answer, schema)

    def search(self, prompt, title, thinking="high"):
        self._record(title, "search", prompt, thinking)
        answer = self.fixtures.get(title, "")
        if isinstance(answer, list):
            answer = answer.pop(0) if answer else ""
        return answer if isinstance(answer, SearchResult) else SearchResult(str(answer))


class GeminiLLM(_Metered):
    """Gemini via the google-genai SDK: JSON output constrained to the schema, or Google Search grounding."""

    def __init__(self, api_key, model, client=None, prices=None, timeout_s=TIMEOUT_S, retry_wait_s=RETRY_WAIT_S):
        if not model:
            raise ValueError("GEMINI_MODEL is not set: add it to .env (see .env.example)")
        if client is None:
            from google import genai  # imported here so offline runs and tests don't need the SDK loaded
            from google.genai import types
            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))
        self.client = client
        self.model = model
        self.name = f"gemini:{model}"
        self.price = (load_prices() if prices is None else prices).get(model)
        self.retry_wait_s = retry_wait_s
        self._init_usage()

    def _call(self, prompt, title, kind, thinking, **config):
        from google.genai import types
        _check_thinking(thinking)
        cfg = types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level=thinking.upper()),
                                          **config)
        for attempt in (1, 2):  # a timeout, a 429 or a 500 / 503 is retried once (after a wait, except a timeout)
            try:
                response = self.client.models.generate_content(model=self.model, contents=prompt, config=cfg)
                break
            except Exception as e:
                timeout, code = _is_timeout(e), _status(e)
                if not (timeout or code in RETRY_CODES):
                    raise
                if attempt == 2:
                    if code == 429:
                        raise QuotaExhausted(f"Gemini refused '{title}' twice (429: quota or rate limit)") from e
                    why = "timed out" if timeout else f"failed ({code})"
                    raise LLMError(f"Gemini request for '{title}' {why} twice") from e
                if not timeout:
                    time.sleep(self.retry_wait_s)
        self.usage.append(self._usage(response, title, kind))
        return response

    def _usage(self, response, title, kind):
        u = getattr(response, "usage_metadata", None)

        def n(attr):
            return int(getattr(u, attr, None) or 0)

        grounding = _grounding(response)
        counts = {"cached_tokens": n("cached_content_token_count"), "tool_tokens": n("tool_use_prompt_token_count"),
                  "output_tokens": n("candidates_token_count"), "thinking_tokens": n("thoughts_token_count"),
                  "search_queries": len(getattr(grounding, "web_search_queries", None) or [])}
        counts["input_tokens"] = max(0, n("prompt_token_count") - counts["cached_tokens"])
        return Usage(title, kind, **counts, cost_usd=cost(counts, self.price))

    def generate_json(self, prompt, schema, thinking="low"):
        title = schema.get("title", "?")
        response = self._call(prompt, title, "json", thinking,
                              response_mime_type="application/json", response_json_schema=schema)
        try:
            answer = json.loads(response.text)
        except (TypeError, json.JSONDecodeError) as e:
            raise LLMError(f"Gemini returned no valid JSON for '{title}': {e}") from e
        return _check_required(answer, schema)

    def search(self, prompt, title, thinking="high"):
        from google.genai import types
        response = self._call(prompt, title, "search", thinking,
                              tools=[types.Tool(google_search=types.GoogleSearch())])
        if not response.text:
            raise LLMError(f"Gemini returned no text for search '{title}'")
        g = _grounding(response)
        chunks = getattr(g, "grounding_chunks", None) or []
        links = tuple(dict.fromkeys((c.web.title or "", c.web.uri) for c in chunks
                                    if getattr(c, "web", None) and c.web.uri))
        return SearchResult(response.text, links, tuple(getattr(g, "web_search_queries", None) or ()))


def _grounding(response):
    for c in getattr(response, "candidates", None) or []:
        if getattr(c, "grounding_metadata", None):
            return c.grounding_metadata
    return None


def get_llm(fixtures=None):
    """GeminiLLM when GEMINI_API_KEY is set (.env or environment), else FakeLLM(fixtures)."""
    key = env("GEMINI_API_KEY")
    if not key:
        return FakeLLM(fixtures)
    return GeminiLLM(key, env("GEMINI_MODEL"))
