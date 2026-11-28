"""Three practice questions for pipeline checks, outside the study's question set.

Dry runs use only these, so no study question is seen before the protocol is frozen.
"""

from __future__ import annotations

import datetime as dt
import json

from build_questions import STUDY, annual_facts, fetch, fred_series, long_date

PRACTICE_DATE_MORTGAGE = dt.date(2024, 1, 4)
PRACTICE_DATE_DGS10 = dt.date(2023, 11, 1)


def main() -> None:
    questions = json.loads((STUDY / "questions.json").read_text())
    taken = {q["question"] for q in questions}
    mortgage = fred_series("MORTGAGE30US")[PRACTICE_DATE_MORTGAGE]
    dgs10 = fred_series("DGS10")[PRACTICE_DATE_DGS10]
    tesla = json.loads(fetch("https://data.sec.gov/api/xbrl/companyfacts/CIK0001318605.json"))
    revenue_2023 = annual_facts(tesla, "Revenues")[dt.date(2023, 12, 31)]
    items = [
        ("practice-mortgage",
         "What was the average 30-year fixed mortgage rate in Freddie Mac's Primary Mortgage "
         f"Market Survey released on {long_date(PRACTICE_DATE_MORTGAGE)}? Give the rate in percent.",
         "percent", float(mortgage), {"abs": 0.005}, "FRED MORTGAGE30US"),
        ("practice-treasury",
         "What was the market yield on US Treasury securities at 10-year constant maturity on "
         f"{long_date(PRACTICE_DATE_DGS10)}, as published in the Federal Reserve's H.15 release? "
         "Give the yield in percent.",
         "percent", float(dgs10), {"abs": 0.015}, "FRED DGS10"),
        ("practice-tenk",
         "What total revenue did Tesla, Inc. (TSLA) report for its fiscal year ended December 31, "
         "2023, according to its annual report on Form 10-K? Give the answer in millions of US "
         "dollars.",
         "USD millions", revenue_2023["val"] / 1e6, {"rel": 0.005}, "SEC XBRL us-gaap:Revenues"),
    ]
    practice, key = [], []
    for qid, question, unit, value, tolerance, source in items:
        assert question not in taken
        practice.append({"id": qid, "family": "practice", "split": "practice",
                         "question": question, "unit": unit})
        key.append({"id": qid, "value": value, "tolerance": tolerance, "source": source})
    (STUDY / "practice.json").write_text(json.dumps(practice, indent=2) + "\n")
    (STUDY / "key" / "practice_key.json").write_text(json.dumps(key, indent=2) + "\n")
    print(json.dumps(key, indent=2))


if __name__ == "__main__":
    main()
