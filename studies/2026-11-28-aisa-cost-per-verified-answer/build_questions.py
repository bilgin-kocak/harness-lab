"""Build the question set and the hidden answer key from primary sources.

Run once, before any agent run:

    uv run python studies/2026-11-28-aisa-cost-per-verified-answer/build_questions.py

Writes ``questions.json`` (the only file agents see) and ``key/answer_key.json`` (read only by
``verify.py``). Every value comes from the publisher of the number, fetched directly and not
through AIsa:

* company figures: SEC XBRL company facts (data.sec.gov), value as first reported in a 10-K;
* CPI: the BLS public API (series CUUR0000SA0), cross-checked against FRED's CPIAUCNS mirror;
* mortgage rates, 10-year Treasury yields and the effective federal funds rate: FRED CSVs.

Questions are drawn with a fixed seed, so nothing is hand-picked. Re-running on a later day can
draw different questions if the sources publish new observations; the committed files and their
hashes in ``freeze.json`` are the record.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import random
import time
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

STUDY = Path(__file__).resolve().parent
SEED = 20261128
WINDOW_START = dt.date(2023, 1, 1)
WINDOW_END = dt.date(2026, 10, 31)
PER_MACRO_SERIES = 6
TENK_QUESTIONS = 24
USER_AGENT = "annealab-research/0.1 (cost-per-verified-answer study)"

# Companies with one unambiguous total-revenue line and no bank or insurance accounting.
COMPANIES: list[tuple[str, int, str]] = [
    ("AAPL", 320193, "Apple Inc."),
    ("MSFT", 789019, "Microsoft Corporation"),
    ("NVDA", 1045810, "NVIDIA Corporation"),
    ("AMZN", 1018724, "Amazon.com, Inc."),
    ("GOOGL", 1652044, "Alphabet Inc."),
    ("META", 1326801, "Meta Platforms, Inc."),
    ("TSLA", 1318605, "Tesla, Inc."),
    ("NFLX", 1065280, "Netflix, Inc."),
    ("WMT", 104169, "Walmart Inc."),
    ("COST", 909832, "Costco Wholesale Corporation"),
    ("KO", 21344, "The Coca-Cola Company"),
    ("PEP", 77476, "PepsiCo, Inc."),
    ("NKE", 320187, "NIKE, Inc."),
    ("ORCL", 1341439, "Oracle Corporation"),
    ("ADBE", 796343, "Adobe Inc."),
    ("CRM", 1108524, "Salesforce, Inc."),
    ("AMD", 2488, "Advanced Micro Devices, Inc."),
    ("CSCO", 858877, "Cisco Systems, Inc."),
    ("MCD", 63908, "McDonald's Corporation"),
    ("SBUX", 829224, "Starbucks Corporation"),
    ("DIS", 1744489, "The Walt Disney Company"),
    ("HD", 354950, "The Home Depot, Inc."),
    ("IBM", 51143, "International Business Machines Corporation"),
    ("UBER", 1543151, "Uber Technologies, Inc."),
    ("INTC", 50863, "Intel Corporation"),
    ("QCOM", 804328, "QUALCOMM Incorporated"),
]
REVENUE_TAGS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
NET_INCOME_TAG = "NetIncomeLoss"


def fetch(url: str, *, attempts: int = 4) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def fred_series(series_id: str) -> dict[dt.date, Decimal]:
    raw = fetch(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}").decode()
    out: dict[dt.date, Decimal] = {}
    for row in csv.DictReader(io.StringIO(raw)):
        date_text = row.get("observation_date") or row.get("DATE")
        value = (row.get(series_id) or "").strip()
        if not date_text or value in ("", "."):
            continue
        out[dt.date.fromisoformat(date_text)] = Decimal(value)
    return out


def spread_sample(
    rng: random.Random, dates: list[dt.date], k: int, start: dt.date, end: dt.date
) -> list[dt.date]:
    """One random date from each of ``k`` equal slices of the window, so years are covered."""
    span = (end - start).days
    picks: list[dt.date] = []
    for i in range(k):
        lo = start + dt.timedelta(days=span * i // k)
        hi = start + dt.timedelta(days=span * (i + 1) // k)
        pool = [d for d in dates if lo <= d < hi]
        if pool:
            picks.append(rng.choice(pool))
    return picks


def month_name(d: dt.date) -> str:
    return d.strftime("%B %Y")


def long_date(d: dt.date) -> str:
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def macro_questions(rng: random.Random) -> list[dict]:
    items: list[dict] = []

    mortgage = fred_series("MORTGAGE30US")
    for d in spread_sample(rng, sorted(mortgage), PER_MACRO_SERIES, WINDOW_START, WINDOW_END):
        items.append(
            {
                "family": "mortgage_rate",
                "question": (
                    "What was the average 30-year fixed mortgage rate in Freddie Mac's Primary "
                    f"Mortgage Market Survey released on {long_date(d)}? Give the rate in percent."
                ),
                "unit": "percent",
                "value": float(mortgage[d]),
                "tolerance": {"abs": 0.005},
                "source": "Freddie Mac PMMS via FRED series MORTGAGE30US",
                "source_url": "https://fred.stlouisfed.org/series/MORTGAGE30US",
                "as_of": d.isoformat(),
            }
        )

    dgs10 = fred_series("DGS10")
    for d in spread_sample(rng, sorted(dgs10), PER_MACRO_SERIES, WINDOW_START, WINDOW_END):
        items.append(
            {
                "family": "treasury_10y",
                "question": (
                    "What was the market yield on US Treasury securities at 10-year constant "
                    f"maturity on {long_date(d)}, as published in the Federal Reserve's H.15 "
                    "release? Give the yield in percent."
                ),
                "unit": "percent",
                "value": float(dgs10[d]),
                "tolerance": {"abs": 0.015},
                "source": "Federal Reserve H.15 via FRED series DGS10",
                "source_url": "https://fred.stlouisfed.org/series/DGS10",
                "as_of": d.isoformat(),
            }
        )

    fedfunds = fred_series("FEDFUNDS")
    for d in spread_sample(rng, sorted(fedfunds), PER_MACRO_SERIES, WINDOW_START, WINDOW_END):
        items.append(
            {
                "family": "fed_funds",
                "question": (
                    "What was the monthly average effective federal funds rate for "
                    f"{month_name(d)}, as published by the Federal Reserve? Give the rate in "
                    "percent."
                ),
                "unit": "percent",
                "value": float(fedfunds[d]),
                "tolerance": {"abs": 0.005},
                "source": "Federal Reserve H.15 via FRED series FEDFUNDS",
                "source_url": "https://fred.stlouisfed.org/series/FEDFUNDS",
                "as_of": d.isoformat(),
            }
        )

    items.extend(cpi_questions(rng))
    return items


def bls_cpi() -> dict[dt.date, Decimal]:
    """CPI-U all items, not seasonally adjusted, straight from the BLS public API."""
    out: dict[dt.date, Decimal] = {}
    for start_year, end_year in ((2021, 2023), (2024, 2026)):
        body = json.loads(
            fetch(
                "https://api.bls.gov/publicAPI/v2/timeseries/data/CUUR0000SA0"
                f"?startyear={start_year}&endyear={end_year}"
            )
        )
        if body.get("status") != "REQUEST_SUCCEEDED":
            raise RuntimeError(f"BLS API: {body.get('status')} {body.get('message')}")
        for row in body["Results"]["series"][0]["data"]:
            period = row["period"]
            if not period.startswith("M") or period == "M13" or row["value"] in ("-", ""):
                continue
            out[dt.date(int(row["year"]), int(period[1:]), 1)] = Decimal(row["value"])
    return out


def cpi_index() -> tuple[dict[dt.date, Decimal], str, str]:
    """BLS first; FRED's CPIAUCNS mirror of the same BLS index if the BLS API refuses.

    The anonymous BLS API has a small daily quota, and download.bls.gov refuses clients that do
    not put a contact email in the User-Agent, which this script does not send.
    """
    mirror = fred_series("CPIAUCNS")
    try:
        index = bls_cpi()
    except Exception as error:  # noqa: BLE001 - any refusal falls back to the mirror
        print(f"BLS API unavailable ({error}); using FRED's CPIAUCNS mirror of BLS CPI-U")
        return (
            mirror,
            "BLS CPI-U all items NSA, via FRED mirror CPIAUCNS (12-month change computed from the index)",
            "https://fred.stlouisfed.org/series/CPIAUCNS",
        )
    for month, value in index.items():
        if month in mirror and mirror[month] != value:
            raise RuntimeError(f"BLS and FRED disagree on CPI-U for {month}: {value} vs {mirror[month]}")
    return (
        index,
        "BLS CPI-U series CUUR0000SA0 (12-month change computed from the index)",
        "https://data.bls.gov/timeseries/CUUR0000SA0",
    )


def cpi_questions(rng: random.Random) -> list[dict]:
    index, source, source_url = cpi_index()
    eligible: list[dt.date] = []
    changes: dict[dt.date, Decimal] = {}
    for month in sorted(index):
        prior = dt.date(month.year - 1, month.month, 1)
        if prior not in index or not (WINDOW_START <= month <= WINDOW_END):
            continue
        change = (index[month] / index[prior] - 1) * 100
        # Leave out months whose change sits on a rounding boundary.
        if abs((change * 10) % 1 - Decimal("0.5")) < Decimal("0.05"):
            continue
        changes[month] = change.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        eligible.append(month)
    items = []
    for month in spread_sample(rng, eligible, PER_MACRO_SERIES, WINDOW_START, WINDOW_END):
        items.append(
            {
                "family": "cpi_12m",
                "question": (
                    "By what percentage did the Consumer Price Index for All Urban Consumers "
                    "(CPI-U, all items, not seasonally adjusted) increase over the 12 months "
                    f"ending {month_name(month)}, as published by the Bureau of Labor Statistics? "
                    "Give the answer in percent, to one decimal place."
                ),
                "unit": "percent",
                "value": float(changes[month]),
                "tolerance": {"abs": 0.05},
                "source": source,
                "source_url": source_url,
                "as_of": month.isoformat(),
            }
        )
    return items


def annual_facts(facts: dict, tag: str) -> dict[dt.date, dict]:
    """Annual 10-K values of ``tag`` by period end, as first reported."""
    series = facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", [])
    best: dict[dt.date, dict] = {}
    for item in series:
        if item.get("form") != "10-K" or "start" not in item:
            continue
        start, end = dt.date.fromisoformat(item["start"]), dt.date.fromisoformat(item["end"])
        if not 340 <= (end - start).days <= 380:
            continue
        current = best.get(end)
        if current is None or item["filed"] < current["filed"]:
            best[end] = item
    return best


def tenk_questions(rng: random.Random) -> list[dict]:
    candidates: list[dict] = []
    for ticker, cik, name in COMPANIES:
        facts = json.loads(fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"))
        time.sleep(0.25)  # stay well inside SEC's fair-access rate
        revenue_by_end: dict[dt.date, dict] = {}
        for tag in REVENUE_TAGS:
            for end, item in annual_facts(facts, tag).items():
                if end not in revenue_by_end or item["val"] > revenue_by_end[end]["val"]:
                    revenue_by_end[end] = {**item, "tag": tag}
        income_by_end = {
            end: {**item, "tag": NET_INCOME_TAG}
            for end, item in annual_facts(facts, NET_INCOME_TAG).items()
        }
        for metric, table in (("revenue", revenue_by_end), ("net_income", income_by_end)):
            for end, item in table.items():
                if not (WINDOW_START <= end <= WINDOW_END) or item["val"] <= 0:
                    continue
                candidates.append(
                    {**item, "ticker": ticker, "cik": cik, "name": name, "metric": metric, "end": end}
                )
    rng.shuffle(candidates)
    picked: list[dict] = []
    used: set[str] = set()
    for candidate in candidates:  # one question per company
        if candidate["ticker"] in used:
            continue
        used.add(candidate["ticker"])
        picked.append(candidate)
        if len(picked) == TENK_QUESTIONS:
            break
    items = []
    for c in picked:
        accession = c["accn"]
        what = (
            "total revenue"
            if c["metric"] == "revenue"
            else "net income attributable to its shareholders"
        )
        items.append(
            {
                "family": f"tenk_{c['metric']}",
                "question": (
                    f"What {what} did {c['name']} ({c['ticker']}) report for its fiscal year "
                    f"ended {long_date(c['end'])}, according to its annual report on Form 10-K? "
                    "Give the answer in millions of US dollars."
                ),
                "unit": "USD millions",
                "value": c["val"] / 1_000_000,
                "tolerance": {"rel": 0.005},
                "source": f"SEC XBRL company facts, us-gaap:{c['tag']}, 10-K filed {c['filed']}",
                "source_url": (
                    f"https://www.sec.gov/Archives/edgar/data/{c['cik']}/"
                    f"{accession.replace('-', '')}/{accession}-index.htm"
                ),
                "as_of": c["end"].isoformat(),
            }
        )
    return items


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    rng = random.Random(SEED)
    items = macro_questions(rng) + tenk_questions(rng)
    # Stratified split: within each family, alternate search and held-out after a seeded shuffle.
    by_family: dict[str, list[dict]] = {}
    for item in items:
        by_family.setdefault(item["family"], []).append(item)
    questions, key = [], []
    for family in sorted(by_family):
        group = by_family[family]
        rng.shuffle(group)
        for i, item in enumerate(group):
            qid = f"{family}-{i + 1:02d}"
            split = "search" if i % 2 == 0 else "holdout"
            questions.append(
                {"id": qid, "family": family, "split": split, "question": item["question"],
                 "unit": item["unit"]}
            )
            key.append(
                {"id": qid, "value": item["value"], "tolerance": item["tolerance"],
                 "source": item["source"], "source_url": item["source_url"],
                 "as_of": item["as_of"]}
            )
    questions_path = STUDY / "questions.json"
    key_path = STUDY / "key" / "answer_key.json"
    key_path.parent.mkdir(exist_ok=True)
    questions_path.write_text(json.dumps(questions, indent=2) + "\n")
    key_path.write_text(json.dumps(key, indent=2) + "\n")
    retrieved = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    (STUDY / "key" / "provenance.json").write_text(
        json.dumps({"retrieved_at": retrieved, "seed": SEED,
                    "window": [WINDOW_START.isoformat(), WINDOW_END.isoformat()],
                    "questions_sha256": sha256(questions_path), "key_sha256": sha256(key_path)},
                   indent=2) + "\n"
    )
    counts: dict[str, dict[str, int]] = {}
    for q in questions:
        counts.setdefault(q["family"], {"search": 0, "holdout": 0})[q["split"]] += 1
    print(json.dumps({"questions": len(questions), "by_family": counts}, indent=2))


if __name__ == "__main__":
    main()
