"""Deterministic answer checker. No model grades anything.

Every reply must end with ``ANSWER: <number>`` or ``ANSWER: unknown``. The checker reads the last
such line, takes the number and an optional magnitude word ("391.0 billion"), converts it to the
unit the question asks for, and compares it with the hidden key within the key's tolerance:

* ``correct``: a number within tolerance;
* ``wrong``: a number outside tolerance;
* ``abstained``: an ANSWER line with no number ("unknown");
* ``no_answer``: no ANSWER line at all, or the run failed before replying.

One lenient rule, stated so it can be audited: for questions in USD millions, a bare number of
10 million or more is read as whole dollars and divided by a million (nobody reports $10 trillion
of revenue; they wrote dollars).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

STUDY = Path(__file__).resolve().parent
KEY_FILES = (STUDY / "key" / "answer_key.json", STUDY / "key" / "practice_key.json")

MAGNITUDE = {
    "thousand": 1e3,
    "k": 1e3,
    "million": 1e6,
    "millions": 1e6,
    "mn": 1e6,
    "mm": 1e6,
    "m": 1e6,
    "billion": 1e9,
    "billions": 1e9,
    "bn": 1e9,
    "b": 1e9,
    "trillion": 1e12,
    "tn": 1e12,
    "t": 1e12,
}
ANSWER_LINE = re.compile(r"ANSWER\s*\**\s*[:：]\s*(?P<rest>[^\n]*)", re.IGNORECASE)
NUMBER = re.compile(
    r"(?P<sign>[-−])?\s*\$?\s*"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"\s*(?P<mag>thousand|millions?|billions?|trillion|mn|mm|bn|tn|[kmbt])?(?![a-z])",
    re.IGNORECASE,
)


@lru_cache(maxsize=1)
def answer_key() -> dict[str, dict]:
    key: dict[str, dict] = {}
    for path in KEY_FILES:
        if path.exists():
            for item in json.loads(path.read_text()):
                key[item["id"]] = item
    return key


def parse(text: str | None, unit: str) -> tuple[str, float | None, str | None]:
    """Return (status, value in the question's unit, the ANSWER line's text)."""
    if not text:
        return "no_answer", None, None
    matches = list(ANSWER_LINE.finditer(text))
    if not matches:
        return "no_answer", None, None
    rest = matches[-1].group("rest").strip().strip("*").strip()
    number = NUMBER.search(rest)
    if number is None:
        return "abstained", None, rest
    value = float(number.group("num").replace(",", ""))
    if number.group("sign"):
        value = -value
    magnitude = (number.group("mag") or "").lower()
    if unit == "USD millions":
        if magnitude in MAGNITUDE:
            value = value * MAGNITUDE[magnitude] / 1e6
        elif abs(value) >= 1e7:
            value = value / 1e6
    return "answered", value, rest


def within(value: float, item: dict) -> bool:
    tolerance, target = item["tolerance"], item["value"]
    if "abs" in tolerance:
        return abs(value - target) <= tolerance["abs"] + 1e-9
    return abs(value - target) <= tolerance["rel"] * abs(target) + 1e-9


def check(question_id: str, unit: str, text: str | None) -> dict:
    status, value, line = parse(text, unit)
    if status != "answered":
        verdict = status
    else:
        verdict = "correct" if within(value, answer_key()[question_id]) else "wrong"
    return {"verdict": verdict, "parsed": value, "answer_line": line}
