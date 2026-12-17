"""Project the study's cost and Lean time from its own records (no API call; gates G1 and G2).

Usage::

    python studies/2026-12-lts-search-haiku/project_cost.py [--phase smoke|dev] [--json FILE]

For each of the 12 configurations it prints what was measured in the chosen phase (attempts,
cost per attempt, calls, output tokens per call, Lean seconds per attempt, wall time, refusals,
max_tokens stops, rounds without a file, unverifiable verdicts) and then projects the remaining
paid phases:

* grid: 12 configurations x 48 dev problems x 1 repetition;
* confirm: the 3 dearest feasible configurations (pessimistic) or the 3 cheapest (optimistic) plus
  the baseline x 48 x 2 more repetitions;
* held-out: the frozen configuration and the baseline x 240 x 2, for every feasible frozen
  configuration (feasible: cost per attempt at most 3x the baseline's).

Central figures use each configuration's mean over the measured problems. Pessimistic figures use
its dearest measured problem (after smoke: the known problem chosen to use every round) times
1.25. Hours are Lean seconds over 2 workers plus 10%, or the mean wall time per cell over the
spec's parallelism, whichever is larger. Nothing here is a result.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from harnesslab.study.spec import load_study_spec  # noqa: E402
from harnesslab.study.store import StudyStore  # noqa: E402

DEV_N, HELD_N = 48, 240
CAP_MULTIPLE = 3.0
WORKERS = 2
PESSIMISM = 1.25
BASELINE = {"planning": False, "feedback_rounds": 1, "retries": 1}


def charged(r: dict) -> float:
    if r.get("charged_usd") is not None:
        return float(r["charged_usd"])
    return float((r.get("metrics") or {}).get("cost_usd") or 0.0)


def key(cfg: dict) -> str:
    return f"P{int(bool(cfg.get('planning')))} F{cfg.get('feedback_rounds')} R{cfg.get('retries')}"


def measure(records: list[dict]) -> dict[str, dict]:
    by: dict[str, list[dict]] = defaultdict(list)
    configs: dict[str, dict] = {}
    for r in records:
        cfg = ((r.get("attempt") or {}).get("details") or {}).get("config") or {}
        by[key(cfg)].append(r)
        configs[key(cfg)] = cfg
    out = {}
    for k, recs in sorted(by.items()):
        m = [r.get("metrics") or {} for r in recs]
        calls = sum(float(x.get("llm_calls") or 0) for x in m)
        per_task: dict[str, list[float]] = defaultdict(list)
        lean_task: dict[str, list[float]] = defaultdict(list)
        for r, x in zip(recs, m, strict=True):
            per_task[r["task_id"]].append(charged(r))
            lean_task[r["task_id"]].append(
                float(x.get("check_seconds") or 0) + float(x.get("verify_seconds") or 0)
            )
        rounds = [
            y
            for r in recs
            for y in ((r.get("attempt") or {}).get("details") or {}).get("rounds") or []
        ]
        out[k] = {
            "config": configs[k],
            "attempts": len(recs),
            "accepted": sum(bool(x.get("verified")) for x in m),
            "cost_per_attempt": statistics.fmean(charged(r) for r in recs),
            "cost_per_attempt_worst_problem": max(statistics.fmean(v) for v in per_task.values()),
            "calls_per_attempt": calls / len(recs),
            "output_tokens_per_call": sum(float(x.get("output_tokens") or 0) for x in m) / calls
            if calls
            else 0.0,
            "lean_s_per_attempt": statistics.fmean(sum(v) / len(v) for v in lean_task.values()),
            "lean_s_per_attempt_worst_problem": max(sum(v) / len(v) for v in lean_task.values()),
            "wall_s_per_attempt": statistics.fmean(float(x.get("wall_time_s") or 0) for x in m),
            "refusals": sum(int(x.get("refusals") or 0) for x in m),
            "max_tokens_stops": sum(int(x.get("max_tokens_stops") or 0) for x in m),
            "rounds_without_file": sum(y.get("outcome") not in ("file", None) for y in rounds),
            "unverifiable": sum(bool(x.get("unverifiable")) for x in m),
            "harness_errors": sum(bool(r.get("harness_error")) for r in recs),
        }
    return out


def project(meas: dict[str, dict], parallelism: int) -> dict:
    base = meas.get(key(BASELINE))
    if base is None:
        raise SystemExit("no baseline records in this phase")
    feasible = [
        k
        for k, v in meas.items()
        if v["cost_per_attempt"] <= CAP_MULTIPLE * base["cost_per_attempt"]
    ]

    def cost(k: str, pess: bool) -> float:
        v = meas[k]
        return v["cost_per_attempt_worst_problem"] * PESSIMISM if pess else v["cost_per_attempt"]

    def lean(k: str, pess: bool) -> float:
        v = meas[k]
        return (
            v["lean_s_per_attempt_worst_problem"] * PESSIMISM if pess else v["lean_s_per_attempt"]
        )

    def hours(cells: list[tuple[str, int]], pess: bool) -> float:
        lean_s = sum(lean(k, pess) * n for k, n in cells) / WORKERS * 1.1
        wall_s = sum(meas[k]["wall_s_per_attempt"] * n for k, n in cells) / parallelism
        return max(lean_s, wall_s) / 3600

    out: dict = {"feasible": feasible}
    for pess in (False, True):
        tag = "pessimistic" if pess else "central"
        grid = [(k, DEV_N) for k in meas]
        others = sorted((k for k in feasible if k != key(BASELINE)), key=lambda k: cost(k, pess))
        top = (others[-3:] if pess else others[:3]) + [key(BASELINE)]
        confirm = [(k, DEV_N * 2) for k in top]
        held = {
            k: [(k, HELD_N * 2), (key(BASELINE), HELD_N * 2)]
            for k in feasible
            if k != key(BASELINE)
        }
        out[tag] = {
            "grid_usd": sum(cost(k, pess) * n for k, n in grid),
            "grid_hours": hours(grid, pess),
            "confirm_usd": sum(cost(k, pess) * n for k, n in confirm),
            "confirm_hours": hours(confirm, pess),
            "held_out_usd_by_frozen": {
                k: sum(cost(c, pess) * n for c, n in cells) for k, cells in held.items()
            },
            "held_out_hours_by_frozen": {k: hours(cells, pess) for k, cells in held.items()},
        }
        h = out[tag]
        worst = max(h["held_out_usd_by_frozen"].values(), default=0.0)
        worst_h = max(h["held_out_hours_by_frozen"].values(), default=0.0)
        h["total_usd_worst_frozen"] = h["grid_usd"] + h["confirm_usd"] + worst
        h["total_hours_worst_frozen"] = h["grid_hours"] + h["confirm_hours"] + worst_h
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--phase", choices=("smoke", "dev"), default="smoke")
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args(argv)
    spec = load_study_spec(HERE / "study.yaml")
    store = StudyStore(HERE)
    records = store.effective(args.phase)
    all_records = store.records(args.phase)
    if not records:
        print(f"no {args.phase} records")
        return 1
    meas = measure(records)
    proj = project(meas, spec.parallelism)
    spent = {p: sum(charged(r) for r in store.records(p)) for p in ("smoke", "dev", "held_out")}
    print(f"measured ({args.phase}: {len(records)} valid records, "
          f"{len(all_records) - len(records)} harness-error records)")  # fmt: skip
    print("| config | n | accepted | $/attempt | $/attempt worst | calls | out tok/call | "
          "Lean s/attempt | wall s | refusals | max_tokens | no-file rounds | unverifiable |")  # fmt: skip
    print("|" + "---|" * 13)
    for k, v in meas.items():
        print(
            f"| {k} | {v['attempts']} | {v['accepted']} | {v['cost_per_attempt']:.4f} | "
            f"{v['cost_per_attempt_worst_problem']:.4f} | {v['calls_per_attempt']:.2f} | "
            f"{v['output_tokens_per_call']:.0f} | {v['lean_s_per_attempt']:.0f} | "
            f"{v['wall_s_per_attempt']:.0f} | {v['refusals']} | {v['max_tokens_stops']} | "
            f"{v['rounds_without_file']} | {v['unverifiable']} |"
        )
    print(f"\nfeasible (<= {CAP_MULTIPLE}x the baseline's cost per attempt): {proj['feasible']}")
    for tag in ("central", "pessimistic"):
        h = proj[tag]
        print(f"\n{tag}: grid ${h['grid_usd']:.2f} ({h['grid_hours']:.1f} h), confirm "
              f"${h['confirm_usd']:.2f} ({h['confirm_hours']:.1f} h)")  # fmt: skip
        for k, usd in sorted(h["held_out_usd_by_frozen"].items(), key=lambda x: x[1]):
            print(f"  held-out if {k} is frozen: ${usd:.2f} "
                  f"({h['held_out_hours_by_frozen'][k]:.1f} h)")  # fmt: skip
        print(f"  total, dearest frozen: ${h['total_usd_worst_frozen']:.2f}, "
              f"{h['total_hours_worst_frozen']:.1f} h")  # fmt: skip
    budget = spec.budget
    print(
        f"\nspent so far: ${sum(spent.values()):.4f} {spent}; cap ${budget.max_cost_usd}, "
        f"held-out reserve ${budget.held_out_reserve_usd}"
    )
    if args.json:
        args.json.write_text(json.dumps({"measured": meas, "projection": proj, "spent": spent},
                                        indent=1) + "\n", encoding="utf-8")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
