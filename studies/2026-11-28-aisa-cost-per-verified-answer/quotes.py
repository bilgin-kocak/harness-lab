"""Ask AIsa for a free cost quote of each request shape the agent sends.

    uv run python quotes.py

Quotes use ``X-AISA-Cost-Mode: quote``, run nothing and charge nothing. The report sets them
beside the settled charges from the ledger.
"""

from __future__ import annotations

import datetime as dt
import json

import agent
from aisa import request
from run import STUDY

QUESTION = json.loads((STUDY / "practice.json").read_text())[2]["question"]

SHAPES = [
    ("POST", "/apis/v1/brave/llm/context",
     {"q": QUESTION, "count": 5, "maximum_number_of_urls": 5, "maximum_number_of_tokens": 2048,
      "maximum_number_of_snippets_per_url": 4}, None),
    ("POST", "/apis/v1/tavily/search",
     {"query": QUESTION, "search_depth": "basic", "max_results": 5}, None),
    ("POST", "/apis/v1/tavily/search",
     {"query": QUESTION, "search_depth": "advanced", "max_results": 5}, None),
    ("POST", "/apis/v1/exa/search",
     {"query": QUESTION, "numResults": 5, "type": "auto",
      "contents": {"text": {"maxCharacters": 1500}}}, None),
    ("POST", "/apis/v1/querit/search",
     {"query": QUESTION, "count": 5, "needContent": True, "contentMaxChars": 1500}, None),
    ("GET", "/apis/v1/fred/series/observations", None,
     {"series_id": "DGS10", "file_type": "json", "units": "lin",
      "observation_start": "2023-10-22", "observation_end": "2023-11-11"}),
    ("GET", "/apis/v1/financial/financials/income-statements", None,
     {"ticker": "TSLA", "period": "annual", "limit": 5}),
    ("POST", "/apis/v1/perplexity/sonar",
     {"model": "sonar", "search_context": "low", "temperature": 0, "max_tokens": 400,
      "messages": [{"role": "system", "content": agent.ANSWER_ENGINE_SYSTEM},
                   {"role": "user", "content": QUESTION}]}, None),
    ("POST", "/apis/v1/exa/answer",
     {"query": QUESTION, "text": False, "outputSchema": agent.EXA_ANSWER_SCHEMA}, None),
    ("POST", "/v1/chat/completions",
     {"model": "qwen-flash", "max_tokens": 400, "temperature": 0,
      "messages": [{"role": "user", "content": QUESTION}]}, None),
    ("POST", "/v1/chat/completions",
     {"model": "qwen3.7-flash", "max_tokens": 400, "temperature": 0,
      "messages": [{"role": "user", "content": QUESTION}]}, None),
]


def main() -> None:
    out = []
    for method, path, body, params in SHAPES:
        payload, call = request(method, path, body=body, params=params, quote=True)
        label = path
        if body and "search_depth" in body:
            label += f" ({body['search_depth']})"
        if body and path == "/v1/chat/completions":
            label += f" ({body['model']})"
        estimate = None
        if call.status == 200 and isinstance(payload, dict):
            micros = payload.get("estimated_cost_micros_usd")
            estimate = micros / 1_000_000 if micros is not None else None
        out.append({"endpoint": f"{method} {label}", "status": call.status,
                    "quoted_usd": estimate,
                    "may_exceed_estimate": (payload or {}).get("may_exceed_estimate"),
                    "error": None if call.status == 200 else (call.error or "")[:300]})
        print(out[-1])
    result = {"quoted_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "quotes": out}
    (STUDY / "results").mkdir(exist_ok=True)
    (STUDY / "results" / "quotes.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
