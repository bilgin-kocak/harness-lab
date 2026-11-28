"""A small AIsa client with a study-wide hard spending cap.

One key reaches every provider: the data APIs at ``/apis/v1/...`` and the OpenAI-compatible
models at ``/v1/chat/completions``. Each response carries ``X-AISA-Customer-Cost-Micros-USD``,
the settled charge for that call, which is what makes cost per verified answer measurable call
by call. A missing header means the cost is unknown, not zero: the ledger then counts the
call's upper estimate.

The key is read from ``AISAONE_KEY`` (or ``AISA_API_KEY``) and is never written anywhere.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

BASE = "https://api.aisa.one"
KEY_VARIABLES = ("AISAONE_KEY", "AISA_API_KEY")


def api_key() -> str:
    for name in KEY_VARIABLES:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise RuntimeError(f"set one of {', '.join(KEY_VARIABLES)} to an AIsa API key")


class BudgetExceeded(RuntimeError):
    """The next call could take total spend over the study's cap."""


class RateLimited(RuntimeError):
    """AIsa asked us to wait longer than a run should block; the run is retried later."""

    def __init__(self, wait_s: float, detail: str) -> None:
        super().__init__(f"rate limited for {wait_s:.0f}s: {detail}")
        self.wait_s = wait_s


@dataclass
class Call:
    endpoint: str
    status: int
    cost_usd: float | None  # settled charge; None when AIsa did not report one
    latency_s: float
    request_id: str | None
    error: str | None = None
    counted_usd: float = 0.0  # what the ledger charged against the cap

    def to_dict(self) -> dict:
        return asdict(self)


class Ledger:
    """Append-only record of every paid call, with a hard cap that survives restarts."""

    def __init__(self, path: Path, cap_usd: float) -> None:
        self.path = path
        self.cap_usd = cap_usd
        self._lock = threading.Lock()
        self._reserved = 0.0
        self.spent_usd = 0.0
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    self.spent_usd += json.loads(line)["counted_usd"]

    def reserve(self, estimate_usd: float) -> None:
        with self._lock:
            if self.spent_usd + self._reserved + estimate_usd > self.cap_usd:
                raise BudgetExceeded(
                    f"spent ${self.spent_usd:.4f} + reserved ${self._reserved:.4f} + next "
                    f"${estimate_usd:.4f} would pass the ${self.cap_usd:.2f} cap"
                )
            self._reserved += estimate_usd

    def settle(self, call: Call, estimate_usd: float, tag: str) -> None:
        if call.cost_usd is not None:
            counted = call.cost_usd
        elif 400 <= call.status < 500:
            counted = 0.0  # request errors are rejected before dispatch and not charged
        else:
            counted = estimate_usd  # no response, 5xx or a missing header: assume the estimate
        call.counted_usd = counted
        with self._lock:
            self._reserved -= estimate_usd
            self.spent_usd += counted
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as handle:
                handle.write(json.dumps({"tag": tag, **call.to_dict()}) + "\n")


def _cost(headers) -> float | None:
    value = headers.get("X-AISA-Customer-Cost-Micros-USD")
    if value is None or value == "":
        return None
    return int(value) / 1_000_000


def request(
    method: str,
    path: str,
    *,
    params: dict | None = None,
    body: dict | None = None,
    ledger: Ledger | None = None,
    estimate_usd: float = 0.0,
    max_price_usd: float | None = None,
    quote: bool = False,
    tag: str = "",
    timeout: float = 120.0,
    retries: int = 3,
) -> tuple[dict | None, Call]:
    """Send one request; retry only answers AIsa marks as safe to retry (not charged)."""
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode() if body is not None else None
    endpoint = f"{method} {path}"
    if ledger is not None and not quote:
        ledger.reserve(estimate_usd)
    attempt = 0
    while True:
        headers = {
            "Authorization": f"Bearer {api_key()}",
            "Accept": "application/json",
            "Idempotency-Key": str(uuid.uuid4()),
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        if quote:
            headers["X-AISA-Cost-Mode"] = "quote"
        if max_price_usd is not None:
            headers["X-AISA-Max-Price-USD"] = f"{max_price_usd:.6f}"
        started = time.monotonic()
        status, payload, response_headers, error = 0, None, {}, None
        try:
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as response:
                status = response.status
                response_headers = response.headers
                raw = response.read()
        except urllib.error.HTTPError as http_error:
            status = http_error.code
            response_headers = http_error.headers
            raw = http_error.read()
        except Exception as exc:  # timeout or connection failure: outcome unknown
            raw = b""
            error = f"{type(exc).__name__}: {exc}"
        latency = time.monotonic() - started
        if raw:
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"_raw": raw[:2000].decode(errors="replace")}
        if status >= 400:
            error = json.dumps(payload)[:600] if payload is not None else f"HTTP {status}"
        call = Call(
            endpoint=endpoint,
            status=status,
            cost_usd=_cost(response_headers) if response_headers else None,
            latency_s=round(latency, 3),
            request_id=(response_headers.get("X-Request-ID") if response_headers else None),
            error=error,
        )
        retry_after = _retry_after(status, payload, response_headers)
        if retry_after is not None and retry_after <= 90 and attempt < retries:
            attempt += 1
            time.sleep(retry_after)
            continue
        if ledger is not None and not quote:
            ledger.settle(call, estimate_usd, tag)
        if status == 429:
            raise RateLimited(retry_after or 60.0, call.error or "HTTP 429")
        return payload, call


def _retry_after(status: int, payload, headers) -> float | None:
    """Seconds to wait before a retry, or None when a retry is not safe or not useful."""
    if status == 429:
        try:
            wait = float(headers.get("Retry-After", "5"))
        except (TypeError, ValueError):
            wait = 5.0
        return max(wait, 1.0)
    if status == 503 and isinstance(payload, dict):
        hint = (payload.get("error") or {}).get("retry_hint") if isinstance(payload.get("error"), dict) else None
        if hint == "after_delay":
            return 3.0
    if status in (502, 504) and not (headers and headers.get("X-Request-ID")):
        return 5.0  # network edge in front of AIsa, never dispatched
    return None


def chat(
    model: str,
    messages: list[dict],
    *,
    ledger: Ledger,
    tag: str,
    max_tokens: int = 400,
    estimate_usd: float = 0.002,
) -> tuple[str | None, dict, Call]:
    """One chat completion through AIsa's OpenAI-compatible endpoint, at temperature 0."""
    payload, call = request(
        "POST",
        "/v1/chat/completions",
        body={"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0},
        ledger=ledger,
        estimate_usd=estimate_usd,
        max_price_usd=0.05,
        tag=tag,
    )
    text, usage = None, {}
    if call.status == 200 and isinstance(payload, dict) and payload.get("choices"):
        text = payload["choices"][0].get("message", {}).get("content")
        usage = payload.get("usage") or {}
    return text, usage, call


def balance_usd() -> float:
    payload, call = request("GET", "/v1/credits/balance")
    if call.status != 200 or not isinstance(payload, dict):
        raise RuntimeError(f"balance check failed: {call.error}")
    return payload["available_balance_micros_usd"] / 1_000_000
