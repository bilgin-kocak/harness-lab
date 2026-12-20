#!/usr/bin/env python3
"""Write the study's records without any text: ids, hashes, numbers and fixed labels only.

Usage::

    python3 -I studies/2026-12-lts-search-haiku/release/redact_records.py <study dir> <new empty dir>

Written after the held-out phase, for the release (``REGISTRATION.md`` sections 15 and 17: the
ids, hashes and numbers and the analysis are released; prompts, problem texts, model output and
transcripts are not). For each phase (``smoke``, ``dev``, ``held_out``) it reads
``attempts.jsonl`` and ``reservations.jsonl`` and writes the same files, record for record and in
the same order, keeping only the fields of ``SCHEMA``:

- dropped: the model's files (``rounds[].file``, ``output.file``), its plans (``plans[].text``),
  the checker's log tail and LTS's own reason (``log_tail``, ``lts_reason``), the declaration and
  imports the checker reported (``decl``, ``imports``) and the API's request ids;
- replaced by a fixed label: the checker's short reasons (``verdict.reason`` and each in-loop
  ``reason``), which can quote the model's file. The label keeps exactly the class
  ``analyze.py`` reads from the reason (its failure classes for E3).

It fails closed: a field not in ``SCHEMA`` stops it, and so does any value the rule of its field
does not allow (``allowed``). A string must be one of its field's labels (``FIELD_LABELS``), or
be what its field holds: a problem id in ``task_id``, a hash of 32 or 64 hex digits in a hash
field, a timestamp in a ``*_at`` field, the config label, the checker's ``check times`` line, or
the fixed acceptance and memory texts in a reason, all with ASCII digits of bounded length. A
number must be an int in its field's range (``INT_RANGES``), or a finite float only in a field
that holds seconds, dollars or megabytes (``FLOAT_FIELDS``); a boolean only in a field that holds
one (``BOOL_FIELDS``); a list must be one the schema names, no longer than ``LIST_BOUNDS``, its
labels unrepeated where ``UNIQUE_LISTS`` says; and fields that are always null (``error``,
``harness_error``, ``refusal_category``) must stay null. What is left can still hold data: a
float keeps full double precision (several bytes), a hash field 32 bytes, an int up to its range,
and the order of list items a few bits. That is acceptable only because the harness's own code
writes these values; none comes from the model's text. The registered
``analyze.py``, run on the redacted records, gives a byte-identical ``analysis.json``; the
release builder checks that.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

PHASES = ("smoke", "dev", "held_out")

# A schema node is: KEEP (keep the scalar as is, checked by allowed() under its field's rule), a
# dict of sub-schemas, a one-element list (each item has that schema), DROP, EMPTY (an empty object
# or list, kept; any content stops the script), NONE (must be null), KEEP_STR (KEEP for a string
# only), or a callable (replaces the value).
KEEP = "keep"
DROP = "drop"
EMPTY = "empty"  # always empty in these records; kept only while it stays empty
NONE = "none"  # always null in these records; kept only while it stays null
KEEP_STR = "keep_str"  # like KEEP, but only a string

# The checker's acceptance text (src/harnesslab/domains/lean_lts/verifier.py, ACCEPTED_REASON;
# LTS's tools/check.sh prints it as a literal) and its memory-cap text.
ACCEPTED_REASON = "kernel accepted; axioms within propext, Classical.choice, Quot.sound"
MEMORY_CAP = re.compile(r"the check went over the memory cap of [0-9]{1,6} MB")


def class_label(reason: Any) -> str:
    """A checker's reason as the fixed label of its class.

    The fixed texts of an acceptance and of the memory cap are kept as they are (they hold no
    model or problem text). Any other reason becomes the label of the class ``analyze.py``'s
    ``round1_class`` gives it, tested in the same order; each label falls in its own class again.
    """
    text = str(reason or "")
    if text == ACCEPTED_REASON or MEMORY_CAP.fullmatch(text):
        return text
    low = text.lower()
    if low.startswith("lint"):
        return "lint"
    if "statement guard" in low:
        return "statement guard"
    if low.startswith("timeout"):
        return "timeout"
    if ": killed)" in low:
        return "lean: killed)"
    if low.startswith("does not compile") or low.startswith("compiler reported errors"):
        return "does not compile"
    if "axiom" in low:
        return "axiom"
    if low.startswith("no file produced"):
        return "no file produced"
    return "other rejection"


verdict_label = class_label  # the final check's reason: the same labels


USAGE = {
    "cache_creation_input_tokens": KEEP,
    "cache_read_input_tokens": KEEP,
    "input_tokens": KEEP,
    "output_tokens": KEEP,
}
CONFIG = {"feedback_rounds": KEEP, "planning": KEEP, "retries": KEEP}
ATTEMPT_SCHEMA: dict[str, Any] = {
    "adapter": {"name": KEEP, "version": KEEP},
    "attempt": {
        "config_hash": KEEP,
        "details": {
            "api_errors": KEEP,
            "api_seconds": KEEP,
            "calls": [
                {
                    "cost_usd": KEEP,
                    "input_bound_tokens": KEEP,
                    "kind": KEEP,
                    "latency_s": KEEP,
                    "model": KEEP,
                    "refusal_category": NONE,
                    "request_id": DROP,
                    "round": KEEP,
                    "stop_reason": KEEP,
                    "try": KEEP,
                    "usage": USAGE,
                    "worst_case_usd": KEEP,
                }
            ],
            "check_seconds": KEEP,
            "check_wait_seconds": KEEP,
            "config": CONFIG,
            "context_limit_tokens": KEEP,
            "limits": {
                "cost_limit_usd": KEEP,
                "inloop_timeout_s": KEEP,
                "max_attempt_seconds": KEEP,
                "max_calls_per_attempt": KEEP,
            },
            "max_tokens": KEEP,
            "max_tokens_stops": KEEP,
            "model": KEEP,
            "other_stops": EMPTY,
            "phase": KEEP,
            "plans": [{"chars": KEEP, "sha256": KEEP, "stop_reason": KEEP, "text": DROP, "try": KEEP}],
            "refusals": {"categories": EMPTY, "count": KEEP},
            "rounds": [
                {
                    "dropped": EMPTY,
                    "file": DROP,
                    "file_sha256": KEEP,
                    "inloop": {
                        "check_seconds": KEEP,
                        "outcome": KEEP,
                        "reason": class_label,
                        "verdict": KEEP,
                        "wait_seconds": KEEP,
                    },
                    "kept": [KEEP_STR],
                    "outcome": KEEP,
                    "prompt_tokens_estimate": KEEP,
                    "round": KEEP,
                    "stop_reason": KEEP,
                    "try": KEEP,
                }
            ],
            "seed": KEEP,
            "stop": KEEP,
            "worst_case_exceeded": KEEP,
        },
        "error": NONE,
        "output": {
            "file": DROP,
            "file_sha256": KEEP,
            "inloop_passed": KEEP,
            "rounds_used": KEEP,
            "tries_used": KEEP,
        },
        "repetition": KEEP,
        "status": KEEP,
        "task_id": KEEP,
        "usage": {
            "cache_read_tokens": KEEP,
            "cache_write_tokens": KEEP,
            "cost_usd": KEEP,
            "input_tokens": KEEP,
            "llm_calls": KEEP,
            "output_tokens": KEEP,
        },
        "wall_time_s": KEEP,
    },
    "cell_seconds": KEEP,
    "charged_usd": KEEP,
    "config": CONFIG,
    "config_hash": KEEP,
    "config_label": KEEP,
    "finished_at": KEEP,
    "freeze_sha256": KEEP,
    "harness_error": NONE,
    "metrics": {
        k: KEEP
        for k in (
            "cache_read_tokens", "cache_write_tokens", "check_seconds", "cost_usd", "disproof",
            "input_tokens", "llm_calls", "max_tokens_stops", "output_tokens", "refusals",
            "rounds_used", "tries_used", "unverifiable", "verified", "verify_peak_rss_mb",
            "verify_seconds", "wall_time_s",
        )
    },
    "options_sha256": KEEP,
    "phase": KEEP,
    "provenance_sha256": KEEP,
    "repetition": KEEP,
    "reservation_id": KEEP,
    "reserved_usd": KEEP,
    "seed": KEEP,
    "stage": KEEP,
    "started_at": KEEP,
    "task_hash": KEEP,
    "task_id": KEEP,
    "task_tags": [KEEP_STR],
    "verdict": {
        "checker": KEEP,
        "details": {
            "check_seconds": KEEP,
            "check_times": KEEP,
            "consistency": KEEP,
            "decl": DROP,
            "file_present": KEEP,
            "file_sha256": KEEP,
            "imports": DROP,
            "kind": KEEP,
            "log_tail": DROP,
            "lts_reason": DROP,
            "lts_verdict": KEEP,
            "outcome": KEEP,
            "peak_rss_mb": KEEP,
            "polarity": KEEP,
            "returncode": KEEP,
            "task_sha256": KEEP,
            "theorem": KEEP,
            "wait_seconds": KEEP,
        },
        "duration_s": KEEP,
        "reason": verdict_label,
        "status": KEEP,
    },
}
RESERVATION_SCHEMA: dict[str, Any] = {
    "config_hash": KEEP,
    "id": KEEP,
    "repetition": KEEP,
    "stage": KEEP,
    "started_at": KEEP,
    "task_id": KEEP,
    "usd": KEEP,
}

# The labels each field may hold (the class labels in "reason" come from class_label). A string
# in any other field must match that field's pattern below; nothing else passes.
REASON_LABELS = {
    "lint", "statement guard", "timeout", "lean: killed)", "does not compile", "axiom",
    "no file produced", "other rejection",
}
FIELD_LABELS: dict[str, set[str]] = {
    "checker": {"lefttosolve tools/check.sh @ 0b985ef97b04"},
    "config_label": {"baseline"},
    "consistency": {"ok"},
    "kept": {"plan", "attempt 1", "attempt 2", "attempt 3"},
    "kind": {"known", "open", "warmup", "plan", "prove"},
    "lts_verdict": {"accepted", "rejected"},
    "model": {"claude-haiku-5-5"},
    "name": {"lean-lts"},
    "outcome": {"file", "no_file", "max_tokens", "memory", "timeout", "verdict"},
    "phase": {"smoke", "dev", "held_out"},
    "polarity": {"proof", "disproof"},
    "reason": REASON_LABELS,
    "stage": {"smoke", "grid", "confirm", "held_out"},
    "status": {"completed", "pass", "fail", "unverifiable"},
    "stop": {"exhausted", "inloop_pass", "capped"},
    "stop_reason": {"end_turn", "max_tokens"},
    "task_tags": {"smoke", "dev", "held_out", "known", "open", "warmup", "solved_on_lts"},
    "theorem": {"OMA.solution", "OMA.disproof"},
    "verdict": {"accepted", "rejected"},
    "version": {"1"},
}
VOCAB = set().union(*FIELD_LABELS.values())
# ASCII digits and bounded lengths only, so that no string can carry a long number.
HASH = re.compile(r"[0-9a-f]{32}|[0-9a-f]{64}")
TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:[+-][0-9]{2}:[0-9]{2}|Z)"
)
CONFIG_LABEL = re.compile(r"(?:grid|smoke):planning=(?:true|false),feedback_rounds=[0-9],retries=[0-9]")
# check.sh's own timing line, its keys in its order; empty when no check ran (the memory cap)
_T = r"[0-9]{1,4}\.[0-9]{2}"
CHECK_TIMES = re.compile(
    rf"(?:check times: lint={_T}(?: prepare={_T} build={_T} lean={_T} audit={_T})? total={_T})?"
)
HASH_FIELDS = {"id", "reservation_id", "sha256"}  # plus every field ending in _sha256 or _hash
# Integer ranges, from the registered design where it sets one (half-open: lo <= x < hi).
INT_RANGES = {
    "seed": (0, 2**32),
    "returncode": (-128, 256),
    "round": (0, 5),
    "try": (1, 3),
    "tries_used": (0, 3),
    "retries": (1, 3),
    "feedback_rounds": (0, 4),
    "repetition": (0, 3),
    "rounds_used": (0, 9),
    "llm_calls": (0, 13),
    "api_errors": (0, 13),
    "count": (0, 13),
    "refusals": (0, 13),
    "max_tokens_stops": (0, 13),
}
INT_RANGE = (0, 10**7)  # other counts, tokens and sizes
FLOAT_RANGE = (0.0, 1e5)  # seconds, dollars, megabytes
# The only fields that may hold a float (they may also hold an int in INT_RANGE), and the only
# fields that may hold a boolean.
FLOAT_FIELDS = {
    "api_seconds",
    "cell_seconds",
    "charged_usd",
    "check_seconds",
    "check_wait_seconds",
    "cost_limit_usd",
    "cost_usd",
    "duration_s",
    "inloop_timeout_s",
    "latency_s",
    "max_attempt_seconds",
    "peak_rss_mb",
    "reserved_usd",
    "usd",
    "verify_peak_rss_mb",
    "verify_seconds",
    "wait_seconds",
    "wall_time_s",
    "worst_case_usd",
}
BOOL_FIELDS = {
    "disproof",
    "file_present",
    "inloop_passed",
    "planning",
    "unverifiable",
    "verified",
    "worst_case_exceeded",
}
# The longest each list may be (calls: the cap of 12 calls; rounds: 2 tries of 4 rounds), and the
# lists whose items may not repeat. Any other list stops the script.
LIST_BOUNDS = {"calls": 12, "plans": 2, "rounds": 8, "kept": 4, "task_tags": 4}
UNIQUE_LISTS = {"kept", "task_tags"}


def allowed(value: Any, ids: set[str], field: str = "") -> bool:
    """Whether ``value`` may stand in ``field`` (the key that holds it; list items take the list's key).

    Strings: the field's labels (``FIELD_LABELS``), or what its pattern allows. Numbers: ints in
    the field's range; finite floats only in ``FLOAT_FIELDS``. Booleans only in ``BOOL_FIELDS``.
    Null passes.
    """
    if value is None:
        return True
    if isinstance(value, bool):
        return field in BOOL_FIELDS
    if isinstance(value, int):
        lo, hi = INT_RANGES.get(field, INT_RANGE)
        return lo <= value < hi
    if isinstance(value, float):
        return field in FLOAT_FIELDS and math.isfinite(value) and FLOAT_RANGE[0] <= value < FLOAT_RANGE[1]
    if not isinstance(value, str):
        return False
    if value in FIELD_LABELS.get(field, ()):
        return True
    if field == "task_id":
        return value in ids
    if field in HASH_FIELDS or field.endswith(("_sha256", "_hash")):
        return HASH.fullmatch(value) is not None
    if field.endswith("_at"):
        return TIMESTAMP.fullmatch(value) is not None
    if field == "config_label":
        return CONFIG_LABEL.fullmatch(value) is not None
    if field == "check_times":
        return CHECK_TIMES.fullmatch(value) is not None
    if field == "reason":
        return value == ACCEPTED_REASON or MEMORY_CAP.fullmatch(value) is not None
    return False


def redact(value: Any, schema: Any, where: str, ids: set[str], field: str = "") -> Any:
    if callable(schema):
        out = schema(value)
        if not allowed(out, ids, field):
            raise ValueError(f"{where}: label {out!r} is not allowed")
        return out
    if isinstance(schema, dict):
        if not isinstance(value, dict):
            raise ValueError(f"{where}: expected an object")
        unknown = sorted(set(value) - set(schema))
        if unknown:
            raise ValueError(f"{where}: fields not in the schema: {unknown}")
        return {
            k: redact(v, schema[k], f"{where}.{k}", ids, k)
            for k, v in value.items()
            if schema[k] != DROP
        }
    if isinstance(schema, list):
        if not isinstance(value, list):
            raise ValueError(f"{where}: expected a list")
        if field not in LIST_BOUNDS or len(value) > LIST_BOUNDS[field]:
            raise ValueError(f"{where}: a list this field does not allow, or too long")
        items = [redact(v, schema[0], f"{where}[]", ids, field) for v in value]
        if field in UNIQUE_LISTS and len(set(items)) != len(items):
            raise ValueError(f"{where}: repeated items")
        return items
    if schema == EMPTY:
        if value not in ({}, []):
            raise ValueError(f"{where}: expected an empty object or list")
        return value
    if schema == NONE:
        if value is not None:
            raise ValueError(f"{where}: expected null")
        return value
    if schema == KEEP_STR and not isinstance(value, str):
        raise ValueError(f"{where}: expected a string")
    if schema not in (KEEP, KEEP_STR):
        raise ValueError(f"{where}: bad schema node")
    if isinstance(value, (dict, list)):
        raise ValueError(f"{where}: a structure where the schema keeps a scalar")
    if not allowed(value, ids, field):
        raise ValueError(f"{where}: a value this field does not allow")
    return value


def problem_ids(study: Path) -> set[str]:
    split = json.loads((study / "split.json").read_text(encoding="utf-8"))
    ids = {e["id"] for e in split["dev"] + split["held_out"]}
    ids |= set(split["smoke"].values())
    return ids


def lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    study, out = Path(sys.argv[1]), Path(sys.argv[2])
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    ids = problem_ids(study)
    for phase in PHASES:
        for name, schema in (("attempts", ATTEMPT_SCHEMA), ("reservations", RESERVATION_SCHEMA)):
            src = study / phase / f"{name}.jsonl"
            records = lines(src)
            redacted = [
                redact(r, schema, f"{phase}/{name}.jsonl:{i + 1}", ids) for i, r in enumerate(records)
            ]
            dst = out / phase / f"{name}.jsonl"
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(
                "".join(
                    json.dumps(r, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
                    for r in redacted
                ),
                encoding="utf-8",
            )
            print(f"{phase}/{name}.jsonl: {len(redacted)} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
