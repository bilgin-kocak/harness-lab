"""Self-test of analyze.py on SYNTHETIC records (made up here; no model was called).

It writes fake study directories under a temporary folder (split.json, freeze.json, dev and
held-out records in the store's format), runs analyze.py on each and checks its readings:

* a large true gain of the frozen configuration reads HOLDS UP;
* arms that agree on every cell read NO DIFFERENCE OF 3 POINTS OR MORE (p = 1);
* a frozen baseline reads S1, and a dev set with almost no acceptance reads S2 with no freeze;
* before the freeze, S2 not applying, the gate refuses while a dev stage has no plan and allows
  the freeze once every planned cell has a record;
* a frozen 1-round configuration (round 1 decided by the final check) gets its first-call parity
  from the final check and no rescue entries;
* records with harness errors, unverifiable verdicts and missing cells (in one arm or both) are
  handled as registered.

Usage::

    python studies/2026-12-lts-search-haiku/selftest_analyze.py

Nothing here is a result. Exit status 0 when every check passes.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import analyze  # noqa: E402

KINDS = ["known"] * 193 + ["open"] * 24 + ["warmup"] * 23
DEV_KINDS = ["known"] * 39 + ["open"] * 5 + ["warmup"] * 4
BASE = {"planning": False, "feedback_rounds": 1, "retries": 1}
FROZEN = {"planning": False, "feedback_rounds": 3, "retries": 1}
ONE_CALL = {"planning": False, "feedback_rounds": 0, "retries": 1}
OTHERS = [
    {"planning": p, "feedback_rounds": f, "retries": r}
    for p in (False, True)
    for f in (0, 1, 3)
    for r in (1, 2)
]


def chash(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


def item(i: str, kind: str, rng: random.Random) -> dict:
    return {
        "id": i,
        "sha256": "0" * 64,
        "kind": kind,
        "lean_flag": rng.random() < 0.25,
        "source": rng.choice(["Erdős Problems", "Wikipedia", "OEIS"]),
        "ref_bytes": rng.randint(300, 60000),
        "ref_polarity_contradicts_catalogue": rng.random() < 0.02,
        "ref_short": rng.random() < 0.05,
    }


def record(task: str, cfg: dict, rep: int, ok: bool, rng: random.Random, **extra) -> dict:
    calls = 1 + cfg["feedback_rounds"] + cfg["planning"]
    used = 1 if ok and rng.random() < 0.5 else calls
    first_ok = ok and used == 1
    first = {"try": 1, "round": 1, "outcome": "file" if ok or rng.random() < 0.9 else "no_file"}
    if not (cfg["feedback_rounds"] == 0 and cfg["retries"] == 1) and first["outcome"] == "file":
        # as the prover: every round but the attempt's last is checked in the loop
        first["inloop"] = {
            "outcome": "verdict",
            "verdict": "accepted" if first_ok else "rejected",
            "reason": "kernel accepted" if first_ok else "compiler reported errors",
        }
    rounds = [first]
    unverifiable = extra.pop("unverifiable", False)
    return {
        "task_id": task,
        "config_hash": chash(cfg),
        "repetition": rep,
        "harness_error": extra.pop("harness_error", None),
        "started_at": f"2026-12-20T{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:00Z",
        "charged_usd": 0.006 * used,
        "metrics": {
            "verified": ok and not unverifiable,
            "unverifiable": unverifiable,
            "disproof": False,
            "cost_usd": 0.006 * used,
            "llm_calls": used,
            "check_seconds": 40.0 * (used - 1),
            "verify_seconds": 45.0,
            "refusals": 0,
            "max_tokens_stops": int(rng.random() < 0.1),
        },
        "attempt": {
            "status": "completed",
            "details": {
                "config": cfg,
                "rounds": rounds,
                "calls": [
                    {"kind": "prove", "model": analyze.MODEL, "cost_usd": 0.006}
                    for _ in range(used)
                ],
            },
        },
        "verdict": {"details": {"check_times": "check times: build=9.40 lean=30.00 total=41.0"}},
        **extra,
    }


def write_study(
    root: Path,
    *,
    gain: float,
    base_p: float,
    frozen: dict,
    seed: int,
    freeze: bool = True,
    plans: bool = False,
    confirm_decision: str = "run",
    drop_dev_cell: bool = False,
) -> Path:
    rng = random.Random(seed)
    held = [item(f"H{i}", k, rng) for i, k in enumerate(KINDS)]
    dev = [item(f"D{i}", k, rng) for i, k in enumerate(DEV_KINDS)]
    (root / "split.json").write_text(json.dumps({"dev": dev, "held_out": held}), "utf-8")
    if freeze:
        data = {
            "baseline": {"config": BASE, "config_hash": chash(BASE)},
            "frozen": {
                "config": frozen,
                "config_hash": chash(frozen),
                "same_as_baseline": frozen == BASE,
            },
            "held_out_spec": {"repetitions": 2},
        }
        (root / "freeze.json").write_text(json.dumps(data), "utf-8")
    easy = {t["id"]: rng.random() < base_p * 3 for t in dev + held}
    lines = []
    for cfg in OTHERS:
        reps = 3 if cfg in (BASE, frozen) else 1
        bonus = gain if cfg == frozen and cfg != BASE else 0.0
        for t in dev:
            for k in range(reps):
                p = (0.3 + bonus) if easy[t["id"]] else 0.0
                lines.append(record(t["id"], cfg, k, rng.random() < p, rng))
    if drop_dev_cell:  # one planned confirm cell (the baseline's last repetition) never recorded
        last = next(
            i
            for i, x in enumerate(lines)
            if x["task_id"] == dev[0]["id"]
            and x["config_hash"] == chash(BASE)
            and x["repetition"] == 2
        )
        del lines[last]
    (root / "dev").mkdir()
    (root / "dev" / "attempts.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in lines), "utf-8"
    )
    if plans:  # the stage plans the protocol writes (grid: 1 repetition; confirm: 2 more)
        (root / "dev" / "plans").mkdir()
        ids = [t["id"] for t in dev]

        def entry(cfg: dict) -> dict:
            return {"values": cfg, "label": "", "config_hash": chash(cfg)}

        # the header the protocol writes (protocol._new_plan): "decision": "run" for a stage
        # with cells, "nothing_to_run" or "skipped" for one without
        grid = {"stage": "grid", "phase": "dev", "kind": "grid", "decision": "run"}
        grid |= {"tasks": ids, "configs": [entry(c) for c in OTHERS], "repetitions": 1}
        confirm = {"stage": "confirm", "phase": "dev", "kind": "confirm"}
        confirm |= {
            "decision": confirm_decision,
            "tasks": ids,
            "configs": [entry(BASE), entry(frozen)],
            "repetitions": 2,
            "repetition_starts": {f"{chash(c)}|{t}": 1 for c in (BASE, frozen) for t in ids},
        }
        for name, plan in (("grid", grid), ("confirm", confirm)):
            plan.setdefault("repetition_starts", {})
            (root / "dev" / "plans" / f"{name}.json").write_text(json.dumps(plan), "utf-8")
    lines = []
    if freeze and frozen != BASE:
        for cfg, bonus in ((BASE, 0.0), (frozen, gain)):
            for t in held:
                for k in range(2):
                    if t["id"] == "H5" and k == 1 and cfg == frozen:
                        continue  # a missing cell
                    if t["id"] == "H6" and k == 1:
                        continue  # the same repetition missing in both arms: 2 cells
                    p = (0.3 + bonus) if easy[t["id"]] else 0.0
                    # one draw per problem and repetition, shared by both arms: with no gain the
                    # arms agree on every cell, so H1's difference is exactly 0
                    draw = random.Random(f"{seed}:{t['id']}:{k}").random()
                    odd = t["id"] == "H9" and k == 0 and cfg == frozen
                    lines.append(record(t["id"], cfg, k, draw < p, rng, unverifiable=odd))
        bad = record("H7", BASE, 0, False, rng, harness_error="unavailable: synthetic")
        lines.insert(0, bad)
    (root / "held_out").mkdir()
    (root / "held_out" / "attempts.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in lines), "utf-8"
    )
    return root


def run(root: Path, code: int = 0) -> dict:
    out = root / "analysis.json"
    assert analyze.main(["--study-dir", str(root), "--out", str(out)]) == code
    return json.loads(out.read_text("utf-8"))


def gate(root: Path) -> tuple[int, bool]:
    """The pre-freeze gate's exit status, and whether it wrote anything."""
    out = root / "analysis.json"
    code = analyze.main(["--study-dir", str(root), "--out", str(out)])
    return code, out.exists()


def main() -> int:
    analyze.BOOT = 1000  # faster; the registered run uses 10,000
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        cases = {
            "gain": dict(gain=0.4, base_p=0.15, frozen=FROZEN, seed=1),
            "null": dict(gain=0.0, base_p=0.15, frozen=FROZEN, seed=2),
            "s1": dict(gain=0.0, base_p=0.15, frozen=BASE, seed=3),
            "s2": dict(gain=0.0, base_p=0.0, frozen=FROZEN, seed=4, freeze=False),
            "one_call": dict(gain=0.4, base_p=0.15, frozen=ONE_CALL, seed=5),
        }
        results = {}
        for name, kw in cases.items():
            (base / name).mkdir()
            # S2 before any freeze: the result is written and the gate exits 2 (no freeze)
            results[name] = run(write_study(base / name, **kw), code=2 if name == "s2" else 0)
        g, n, o = results["gain"], results["null"], results["one_call"]
        gates = {}
        gate_cases = {
            "no_plans": dict(plans=False),
            "plans": dict(plans=True),
            "confirm_skipped": dict(plans=True, confirm_decision="skipped"),
            "cell_missing": dict(plans=True, drop_dev_cell=True),
        }
        for name, kw in gate_cases.items():
            (base / name).mkdir()
            root = write_study(
                base / name, gain=0.0, base_p=0.15, frozen=FROZEN, seed=6, freeze=False, **kw
            )
            gates[name] = gate(root)
        checks = {
            "gain reads HOLDS UP": g["hypotheses"]["H1"]["reading"] == "HOLDS UP",
            "gain meets the criterion": g["hypotheses"]["criterion"]["success"] is True,
            "identical arms read no difference": n["hypotheses"]["H1"]["reading"]
            == "NO DIFFERENCE OF 3 POINTS OR MORE",
            "identical arms: p = 1": n["hypotheses"]["H1"]["sign_flip_p"] == 1.0,
            "missing cells counted (1 + 2)": g["integrity"]["missing_cells"] == 3,
            "unmatched repetitions counted": g["integrity"]["unmatched_repetitions"] == 2,
            "harness error counted": g["integrity"]["baseline"]["harness_error_records"] == 1,
            "dev table has 12 configurations": len(g["dev_table"]) == 12,
            "S1 read": results["s1"]["reading"].startswith("S1"),
            "S2 read without a freeze": results["s2"]["reading"].startswith("S2")
            and results["s2"]["frozen"] is None
            and "dev_cost" in results["s2"],
            "gate refuses without stage plans": gates["no_plans"] == (1, False),
            "gate allows a complete search": gates["plans"] == (0, False),
            "gate refuses a skipped confirm stage": gates["confirm_skipped"] == (1, False),
            "gate refuses a missing dev cell": gates["cell_missing"] == (1, False),
            "missing cells listed": len(g["integrity"]["missing_cell_list"]) == 3
            and g["integrity"]["missing_cells_by_arm"] == {"frozen": 2, "baseline": 1},
            "records without a match, by arm": g["integrity"]["records_without_a_match"]
            == {"frozen": 0, "baseline": 1},
            "no problem left out of H1": g["integrity"]["problems_left_out_of_H1"] == [],
            "1-round frozen: parity from the final check": o["parity_rescue_disproofs"][
                "first_call_parity"
            ]["frozen"]
            > 0,
            "1-round frozen: no rescue entries": o["parity_rescue_disproofs"][
                "rescue_after_failed_round1"
            ]["frozen"]
            == {},
            "H3 reports undefined resamples": "undefined_resamples" in g["hypotheses"]["H3"],
            "sensitivity 1 has a reading": "reading"
            in g["sensitivity"]["unverifiable_attempts_dropped"],
            "E4 present": g["single_call_E4"]["attempts"] > 0,
            "H3 has a reading": bool(g["hypotheses"]["H3"]["reading"]),
            "sensitivity complete cases": g["sensitivity"]["complete_cases"]["n_problems"] == 238,
            "unverifiable counted": g["integrity"]["frozen"]["unverifiable"] == 1,
            "problem with unverifiable dropped": g["sensitivity"][
                "problems_with_unverifiable_dropped"
            ]["n_problems"]
            == 239,
        }
        for name, ok in checks.items():
            print(("ok    " if ok else "FAIL  ") + name)
            if not ok:
                failures.append(name)
        print("null H1:", n["hypotheses"]["H1"]["reading"], "| gain H1:", g["hypotheses"]["H1"])
    print("SYNTHETIC records only: these numbers are not results.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
