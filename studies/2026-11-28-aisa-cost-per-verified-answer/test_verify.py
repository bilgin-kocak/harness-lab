"""Unit tests for the checker: uv run pytest studies/2026-11-28-aisa-cost-per-verified-answer"""

import pytest
from verify import parse, within

MILLIONS = "USD millions"
PERCENT = "percent"


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [
        ("Revenue was large.\nANSWER: 391035", MILLIONS, 391035.0),
        ("ANSWER: 391,035", MILLIONS, 391035.0),
        ("ANSWER: $391.035 billion", MILLIONS, 391035.0),
        ("ANSWER: 391035 million", MILLIONS, 391035.0),
        ("ANSWER: 391035000000", MILLIONS, 391035.0),
        ("ANSWER: 2526.7", MILLIONS, 2526.7),
        ("**ANSWER:** 4.29", PERCENT, 4.29),
        ("ANSWER: 6.62%", PERCENT, 6.62),
        ("ANSWER: 3.0 percent", PERCENT, 3.0),
        ("first ANSWER: 1\nthen ANSWER: 2.9", PERCENT, 2.9),
    ],
)
def test_parse_numbers(text, unit, expected):
    status, value, _ = parse(text, unit)
    assert status == "answered"
    assert value == pytest.approx(expected)


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("ANSWER: unknown", "abstained"),
        ("ANSWER: N/A", "abstained"),
        ("The rate was 6.62%.", "no_answer"),
        ("", "no_answer"),
        (None, "no_answer"),
    ],
)
def test_parse_non_answers(text, status):
    assert parse(text, PERCENT)[0] == status


def test_tolerances():
    revenue = {"value": 391035.0, "tolerance": {"rel": 0.005}}
    assert within(391000.0, revenue)
    assert within(389100.0, revenue)
    assert not within(385000.0, revenue)
    rate = {"value": 6.62, "tolerance": {"abs": 0.005}}
    assert within(6.62, rate)
    assert not within(6.63, rate)
    yield_10y = {"value": 4.24, "tolerance": {"abs": 0.015}}
    assert within(4.236, yield_10y)
    assert not within(4.26, yield_10y)
