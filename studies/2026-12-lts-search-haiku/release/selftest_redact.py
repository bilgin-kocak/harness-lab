"""Self-test of ``redact_records.py`` on SYNTHETIC records (made up here; no real record is read).

Usage (repository root, the project's environment)::

    python studies/2026-12-lts-search-haiku/release/selftest_redact.py

It checks that:

1. text fields are dropped and no planted text survives (the files, plans, logs, LTS's reason,
   declarations, imports and request ids);
2. the script fails closed: an unknown field, a free-text string in a kept field, and content in a
   field kept only while empty each stop it;
3. each class label falls in the same class of the registered ``analyze.py``'s ``round1_class``
   as the reason it replaces, and the fixed acceptance and memory texts are kept verbatim;
4. ``main`` writes the records in the same order and fails on a non-empty output folder.

It prints one line per check and exits 1 if any fails.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(HERE))

import redact_records as rr  # noqa: E402

PLANT = "SYNTHETIC-PLANTED-TEXT theorem foo : 1 = 1 := by rfl"
IDS = {"SyntheticProblem.a_1"}


def load_analyze():
    spec = importlib.util.spec_from_file_location("analyze_registered", STUDY / "analyze.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic_attempt(reason: str = "does not compile: " + PLANT) -> dict:
    """A made-up attempt record in the store's shape; every text field carries PLANT."""
    return {
        "task_id": "SyntheticProblem.a_1",
        "phase": "held_out",
        "stage": "held_out",
        "repetition": 0,
        "started_at": "2026-12-19T10:00:00+00:00",
        "config_label": "grid:planning=true,feedback_rounds=1,retries=1",
        "config": {"planning": True, "feedback_rounds": 1, "retries": 1},
        "attempt": {
            "task_id": "SyntheticProblem.a_1",
            "status": "completed",
            "details": {
                "calls": [{"kind": "prove", "model": "claude-haiku-5-5", "request_id": "req_" + PLANT}],
                "plans": [{"chars": 10, "sha256": "ab" * 32, "stop_reason": "end_turn", "text": PLANT, "try": 1}],
                "other_stops": {},
                "refusals": {"categories": {}, "count": 0},
                "rounds": [
                    {
                        "round": 1,
                        "try": 1,
                        "outcome": "file",
                        "file": PLANT,
                        "file_sha256": "cd" * 32,
                        "dropped": [],
                        "kept": [],
                        "inloop": {"outcome": "verdict", "verdict": "rejected", "reason": reason},
                    }
                ],
            },
            "output": {"file": PLANT, "file_sha256": "cd" * 32, "inloop_passed": False},
        },
        "metrics": {"verified": False, "unverifiable": False, "cost_usd": 0.01},
        "verdict": {
            "status": "rejected",
            "checker": "lefttosolve tools/check.sh @ 0b985ef97b04",
            "reason": reason,
            "details": {
                "decl": PLANT,
                "imports": PLANT,
                "log_tail": PLANT,
                "lts_reason": PLANT,
                "check_times": "check times: lint=1.5 build=20.25",
                "outcome": "verdict",
            },
        },
    }


def raises(fn) -> bool:
    try:
        fn()
    except ValueError:
        return True
    return False


def main() -> int:
    results: list[tuple[str, bool]] = []
    analyze = load_analyze()
    schema = rr.ATTEMPT_SCHEMA

    out = rr.redact(synthetic_attempt(), schema, "synthetic", IDS)
    text = json.dumps(out)
    results.append(("planted text is gone from the redacted record", "SYNTHETIC-PLANTED" not in text))
    dropped = {"file", "text", "log_tail", "lts_reason", "request_id", "decl", "imports"}
    keys: set[str] = set()

    def walk(x: object) -> None:
        if isinstance(x, dict):
            keys.update(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(out)
    results.append(("no dropped field is left", not (keys & dropped)))
    results.append(("numbers and hashes are kept", out["attempt"]["output"]["file_sha256"] == "cd" * 32))

    bad = synthetic_attempt()
    bad["attempt"]["details"]["new_field"] = 1
    results.append(("an unknown field stops it", raises(lambda: rr.redact(bad, schema, "x", IDS))))
    bad = synthetic_attempt()
    bad["task_id"] = "a free text that is no id"
    results.append(("a free-text string in a kept field stops it", raises(lambda: rr.redact(bad, schema, "x", IDS))))
    bad = synthetic_attempt()
    bad["attempt"]["details"]["other_stops"] = {"refusal": 1}
    results.append(("content in a field kept only while empty stops it", raises(lambda: rr.redact(bad, schema, "x", IDS))))
    bad = synthetic_attempt()
    bad["attempt"]["details"]["plans"][0]["chars"] = {"nested": PLANT}
    results.append(("a structure where a scalar is kept stops it", raises(lambda: rr.redact(bad, schema, "x", IDS))))

    reasons = [
        "lint: forbidden token " + PLANT,
        "Lint failed",
        "the statement guard changed the theorem " + PLANT,
        "timeout after 300 s",
        "lake build failed (lean: killed)",
        "does not compile: " + PLANT,
        "compiler reported errors at line 3",
        "uses the axiom sorryAx",
        "no file produced",
        "something else " + PLANT,
        "",
        "kernel accepted; axioms within propext, Classical.choice, Quot.sound",
        "the check went over the memory cap of 6144 MB",
    ]
    same = True
    for reason in reasons:
        original = analyze.round1_class(synthetic_attempt(reason))
        label = rr.class_label(reason)
        relabelled = analyze.round1_class(synthetic_attempt(label))
        if original != relabelled or not rr.allowed(label, IDS):
            same = False
            print(f"  class differs or label not allowed: {reason!r} -> {label!r}: {original} vs {relabelled}")
    results.append(("each label falls in the reason's class of round1_class", same))
    results.append(
        (
            "the acceptance and memory-cap texts are kept verbatim",
            rr.class_label(reasons[-2]) == reasons[-2] and rr.class_label(reasons[-1]) == reasons[-1],
        )
    )

    with tempfile.TemporaryDirectory(prefix="selftest-redact-") as tmp:
        study = Path(tmp) / "study"
        (study).mkdir()
        (study / "split.json").write_text(
            json.dumps({"smoke": {"warmup": "SyntheticProblem.a_1"}, "dev": [], "held_out": []}), encoding="utf-8"
        )
        records = []
        for i in range(3):
            r = copy.deepcopy(synthetic_attempt())
            r["repetition"] = i
            records.append(r)
        reservation = {"id": "ef" * 16, "task_id": "SyntheticProblem.a_1", "repetition": 0, "stage": "smoke",
                       "started_at": "2026-12-19T10:00:00Z", "usd": 0.5, "config_hash": "12" * 32}
        for phase in rr.PHASES:
            (study / phase).mkdir()
            (study / phase / "attempts.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
            (study / phase / "reservations.jsonl").write_text(json.dumps(reservation) + "\n", encoding="utf-8")
        dest = Path(tmp) / "out"
        run = subprocess.run([sys.executable, "-I", str(HERE / "redact_records.py"), str(study), str(dest)],
                             capture_output=True, text=True)
        written = [json.loads(x) for x in (dest / "held_out" / "attempts.jsonl").read_text().splitlines()]
        results.append(("main writes every phase, record for record, in order",
                        run.returncode == 0 and [r["repetition"] for r in written] == [0, 1, 2]))
        again = subprocess.run([sys.executable, "-I", str(HERE / "redact_records.py"), str(study), str(dest)],
                               capture_output=True, text=True)
        results.append(("main refuses a non-empty output folder", again.returncode != 0))

    for name, ok in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    failed = sum(not ok for _, ok in results)
    print(f"{len(results) - failed}/{len(results)} checks passed (synthetic records)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
