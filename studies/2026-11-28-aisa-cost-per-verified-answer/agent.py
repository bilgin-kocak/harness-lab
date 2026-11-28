"""The research agent under test, and every configuration the sweep compares.

A configuration is a data path plus a model. Every path goes through the same AIsa key:

* ``closed_book``: the model alone, no data call (a control);
* ``brave`` / ``tavily_basic`` / ``tavily_advanced`` / ``exa`` / ``querit``: one web search with
  the question as the query, then the model reads the top results;
* ``structured``: the model picks one structured call (FRED observations, or a company's income
  statements from Financial Datasets), the agent makes it, and the model reads the result;
* ``sonar`` / ``exa_answer``: an answer engine that searches and answers in one call.

The agent sees only the question text. It never opens the answer key.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field

from aisa import Call, Ledger, chat, request

MAX_SOURCES = 5
MAX_SOURCE_CHARS = 1500

FORMAT = (
    "End your reply with one final line in exactly this form:\n"
    "ANSWER: <number>\n"
    "Write the number in the unit the question asks for, without commas, currency symbols or "
    "percent signs. If you cannot determine the answer, end with: ANSWER: unknown"
)
CLOSED_BOOK_SYSTEM = (
    "You are a financial research assistant. Answer the question from your own knowledge. "
    "Do not guess: if you do not know the exact value, say so.\n" + FORMAT
)
RAG_SYSTEM = (
    "You are a financial research assistant. Answer the question using only the numbered "
    "sources provided. Give the exact value the question asks for, converted to the unit it "
    "asks for. Do not guess: if the sources do not contain the value, the answer is unknown.\n"
    + FORMAT
)
PLANNER_SYSTEM = """You answer questions about the US economy and US public companies by making \
one data API call. Choose the call that returns the value the question asks for.

Available calls:
1. FRED (Federal Reserve Economic Data) observations:
   {"api": "fred", "series_id": "<FRED series ID>", "date": "YYYY-MM-DD", "units": "lin"}
   Returns the series' observations from 10 days before to 10 days after the date. Use units
   "lin" for levels, or "pc1" for the percent change from one year earlier.
2. Company income statements from SEC filings:
   {"api": "financials", "ticker": "<stock ticker>"}
   Returns the company's five most recent annual income statements: revenue and net income in
   US dollars, with each report's fiscal period and period end date.

Reply with the JSON object only."""
STRUCTURED_SYSTEM = (
    "You are a financial research assistant. Answer the question using only the data returned "
    "by the API call below. Give the exact value the question asks for, converted to the unit "
    "it asks for. Do not guess: if the data does not contain the value, the answer is unknown.\n"
    + FORMAT
)
ANSWER_ENGINE_SYSTEM = "You are a financial research assistant. Find the exact value.\n" + FORMAT
EXA_ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean", "description": "Whether the sources state the value"},
        "value": {
            "type": "number",
            "description": "The value the question asks for, in the unit the question asks for",
        },
    },
    "required": ["found", "value"],
}


@dataclass(frozen=True)
class Config:
    key: str
    path: str
    model: str | None = None


CONFIGS: tuple[Config, ...] = (
    Config("closed-book/qwen-flash", "closed_book", "qwen-flash"),
    Config("closed-book/qwen3.7-flash", "closed_book", "qwen3.7-flash"),
    Config("brave/qwen-flash", "brave", "qwen-flash"),
    Config("brave/qwen3.7-flash", "brave", "qwen3.7-flash"),
    Config("tavily-basic/qwen-flash", "tavily_basic", "qwen-flash"),
    Config("tavily-basic/qwen3.7-flash", "tavily_basic", "qwen3.7-flash"),
    Config("tavily-advanced/qwen3.7-flash", "tavily_advanced", "qwen3.7-flash"),
    Config("exa/qwen3.7-flash", "exa", "qwen3.7-flash"),
    Config("querit/qwen3.7-flash", "querit", "qwen3.7-flash"),
    Config("structured/qwen-flash", "structured", "qwen-flash"),
    Config("structured/qwen3.7-flash", "structured", "qwen3.7-flash"),
    Config("sonar", "sonar"),
    Config("exa-answer", "exa_answer"),
)
BY_KEY = {config.key: config for config in CONFIGS}
BASELINE = "tavily-basic/qwen3.7-flash"

# Upper estimates used to reserve budget before each call (settled costs replace them).
ESTIMATE_USD = {
    "chat": 0.002,
    "brave": 0.005,
    "tavily_basic": 0.016,
    "tavily_advanced": 0.032,
    "exa": 0.10,  # the gateway estimates $0.097; settled charges are about $0.007
    "querit": 0.0048,
    "fred": 0.0001,
    "financials": 0.02,
    "sonar": 0.13,
    "exa_answer": 0.01,
}


@dataclass
class Outcome:
    text: str | None
    calls: list[Call] = field(default_factory=list)
    error: str | None = None
    trace: dict = field(default_factory=dict)

    @property
    def cost_usd(self) -> float:
        return round(sum(call.counted_usd for call in self.calls), 6)


def flatten(value) -> list[str]:
    """Provider text fields come as a string, a list of strings, or nothing."""
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in value if x]
    return [str(value)]


def clip(text: str, limit: int = MAX_SOURCE_CHARS) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit] + " ..."


def sources_block(sources: list[dict]) -> str:
    return "\n\n".join(
        f"[{i}] {s.get('title') or 'Untitled'} ({s.get('url') or 'no url'})\n{clip(s.get('text', ''))}"
        for i, s in enumerate(sources[:MAX_SOURCES], 1)
    )


def search(path: str, query: str, ledger: Ledger, tag: str) -> tuple[list[dict], Call]:
    """One web search through AIsa; returns normalized sources [{title, url, text}]."""
    if path == "brave":
        payload, call = request(
            "POST", "/apis/v1/brave/llm/context",
            body={"q": query, "count": MAX_SOURCES, "maximum_number_of_urls": MAX_SOURCES,
                  "maximum_number_of_tokens": 2048, "maximum_number_of_snippets_per_url": 4},
            ledger=ledger, estimate_usd=ESTIMATE_USD["brave"], max_price_usd=0.05, tag=tag,
        )
        rows = ((payload or {}).get("grounding") or {}).get("generic") or [] if call.status == 200 else []
        return [{"title": r.get("title"), "url": r.get("url"),
                 "text": " ... ".join(r.get("snippets") or [])} for r in rows], call
    if path in ("tavily_basic", "tavily_advanced"):
        depth = "basic" if path == "tavily_basic" else "advanced"
        payload, call = request(
            "POST", "/apis/v1/tavily/search",
            body={"query": query, "search_depth": depth, "max_results": MAX_SOURCES},
            ledger=ledger, estimate_usd=ESTIMATE_USD[path], max_price_usd=0.05, tag=tag,
        )
        rows = (payload or {}).get("results") or [] if call.status == 200 else []
        return [{"title": r.get("title"), "url": r.get("url"), "text": r.get("content")}
                for r in rows], call
    if path == "exa":
        payload, call = request(
            "POST", "/apis/v1/exa/search",
            body={"query": query, "numResults": MAX_SOURCES, "type": "auto",
                  "contents": {"text": {"maxCharacters": MAX_SOURCE_CHARS}}},
            ledger=ledger, estimate_usd=ESTIMATE_USD["exa"], max_price_usd=0.15, tag=tag,
        )
        rows = (payload or {}).get("results") or [] if call.status == 200 else []
        return [{"title": r.get("title"), "url": r.get("url"), "text": r.get("text")}
                for r in rows], call
    if path == "querit":
        payload, call = request(
            "POST", "/apis/v1/querit/search",
            body={"query": query, "count": MAX_SOURCES, "needContent": True,
                  "contentMaxChars": MAX_SOURCE_CHARS},
            ledger=ledger, estimate_usd=ESTIMATE_USD["querit"], max_price_usd=0.05, tag=tag,
        )
        results = ((payload or {}).get("results") or {}) if call.status == 200 else {}
        rows = results.get("result") or [] if isinstance(results, dict) else []
        return [{"title": r.get("title"), "url": r.get("url"),
                 "text": " ".join(flatten(r.get("snippet")) + flatten(r.get("sentence")))}
                for r in rows], call
    raise ValueError(f"unknown search path {path}")


def first_json_object(text: str | None) -> dict | None:
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def structured_call(plan: dict, ledger: Ledger, tag: str) -> tuple[object, Call | None, str | None]:
    """Execute the model's chosen call; returns (data for the model, call, error)."""
    api = plan.get("api")
    if api == "fred":
        series_id = str(plan.get("series_id") or "").strip()
        try:
            day = dt.date.fromisoformat(str(plan.get("date")))
        except ValueError:
            return None, None, "plan has no valid date"
        units = plan.get("units") if plan.get("units") in ("lin", "pc1") else "lin"
        payload, call = request(
            "GET", "/apis/v1/fred/series/observations",
            params={"series_id": series_id, "file_type": "json", "units": units,
                    "observation_start": (day - dt.timedelta(days=10)).isoformat(),
                    "observation_end": (day + dt.timedelta(days=10)).isoformat()},
            ledger=ledger, estimate_usd=ESTIMATE_USD["fred"], max_price_usd=0.01, tag=tag,
        )
        if call.status != 200:
            return {"error": call.error}, call, None
        observations = [{"date": o.get("date"), "value": o.get("value")}
                        for o in (payload or {}).get("observations", [])]
        return {"series_id": series_id, "units": units, "observations": observations}, call, None
    if api == "financials":
        ticker = str(plan.get("ticker") or "").strip().upper()
        payload, call = request(
            "GET", "/apis/v1/financial/financials/income-statements",
            params={"ticker": ticker, "period": "annual", "limit": 5},
            ledger=ledger, estimate_usd=ESTIMATE_USD["financials"], max_price_usd=0.05, tag=tag,
        )
        if call.status != 200:
            return {"error": call.error}, call, None
        keep = ("ticker", "report_period", "fiscal_period", "currency", "revenue", "net_income",
                "net_income_common_stock", "consolidated_income",
                "net_income_non_controlling_interests")
        rows = [{k: row.get(k) for k in keep} for row in (payload or {}).get("income_statements", [])]
        return {"income_statements": rows}, call, None
    return None, None, f"plan names no known api: {json.dumps(plan)[:200]}"


def answer(config: Config, question: str, ledger: Ledger, tag: str) -> Outcome:
    path, model = config.path, config.model
    if path == "closed_book":
        text, _, call = chat(model, [{"role": "system", "content": CLOSED_BOOK_SYSTEM},
                                     {"role": "user", "content": question}],
                             ledger=ledger, tag=tag, estimate_usd=ESTIMATE_USD["chat"])
        return Outcome(text, [call], call.error)

    if path in ("brave", "tavily_basic", "tavily_advanced", "exa", "querit"):
        sources, search_call = search(path, question, ledger, tag)
        outcome = Outcome(None, [search_call], trace={"urls": [s.get("url") for s in sources]})
        if search_call.status != 200:
            outcome.error = f"search failed: {search_call.error}"
            return outcome
        user = f"Question: {question}\n\nSources:\n{sources_block(sources) or '(no results)'}"
        text, _, call = chat(model, [{"role": "system", "content": RAG_SYSTEM},
                                     {"role": "user", "content": user}],
                             ledger=ledger, tag=tag, estimate_usd=ESTIMATE_USD["chat"])
        outcome.calls.append(call)
        outcome.text, outcome.error = text, call.error
        return outcome

    if path == "structured":
        plan_text, _, plan_call = chat(model, [{"role": "system", "content": PLANNER_SYSTEM},
                                               {"role": "user", "content": question}],
                                       ledger=ledger, tag=tag, max_tokens=200,
                                       estimate_usd=ESTIMATE_USD["chat"])
        outcome = Outcome(None, [plan_call])
        plan = first_json_object(plan_text)
        outcome.trace["plan"] = plan if plan is not None else (plan_text or "")[:300]
        if plan is None:
            outcome.error = plan_call.error or "planner returned no JSON"
            return outcome
        data, data_call, plan_error = structured_call(plan, ledger, tag)
        if data_call is not None:
            outcome.calls.append(data_call)
        if plan_error:
            outcome.error = plan_error
            return outcome
        user = (f"Question: {question}\n\nAPI call: {json.dumps(plan)}\n"
                f"API result: {json.dumps(data)[:6000]}")
        text, _, call = chat(model, [{"role": "system", "content": STRUCTURED_SYSTEM},
                                     {"role": "user", "content": user}],
                             ledger=ledger, tag=tag, estimate_usd=ESTIMATE_USD["chat"])
        outcome.calls.append(call)
        outcome.text, outcome.error = text, call.error
        return outcome

    if path == "sonar":
        payload, call = request(
            "POST", "/apis/v1/perplexity/sonar",
            body={"model": "sonar", "search_context": "low", "temperature": 0, "max_tokens": 400,
                  "messages": [{"role": "system", "content": ANSWER_ENGINE_SYSTEM},
                               {"role": "user", "content": question}]},
            ledger=ledger, estimate_usd=ESTIMATE_USD["sonar"], tag=tag,
        )
        text = None
        if call.status == 200 and (payload or {}).get("choices"):
            text = payload["choices"][0].get("message", {}).get("content")
        return Outcome(text, [call], call.error,
                       trace={"urls": (payload or {}).get("citations", [])[:MAX_SOURCES]})

    if path == "exa_answer":
        payload, call = request(
            "POST", "/apis/v1/exa/answer",
            body={"query": question, "text": False, "outputSchema": EXA_ANSWER_SCHEMA},
            ledger=ledger, estimate_usd=ESTIMATE_USD["exa_answer"], max_price_usd=0.05, tag=tag,
        )
        text = None
        if call.status == 200 and isinstance(payload, dict):
            raw = payload.get("answer")
            if isinstance(raw, str):
                parsed = first_json_object(raw)
                raw = parsed if parsed is not None else raw
            if isinstance(raw, dict):
                found, value = raw.get("found"), raw.get("value")
                text = f"ANSWER: {value}" if found and value is not None else "ANSWER: unknown"
            elif isinstance(raw, str):
                text = raw  # free text without an ANSWER line is recorded as no_answer
        urls = [c.get("url") for c in (payload or {}).get("citations", []) if isinstance(c, dict)]
        return Outcome(text, [call], call.error, trace={"urls": urls[:MAX_SOURCES]})

    raise ValueError(f"unknown path {path}")
