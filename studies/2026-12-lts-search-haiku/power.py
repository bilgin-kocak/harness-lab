"""The simulation behind REGISTRATION.md section 9: what the registered design can detect.

A model of the study, not of Lean: each problem has a per-round chance ``p`` of an accepted file,
drawn from a Beta distribution with mean ``base`` (most problems near 0, a few easy). A
configuration's attempt makes up to ``retries * (1 + feedback_rounds)`` file rounds and stops at
the first accepted one. Every round, feedback or fresh, counts as one independent draw (the
"feedback round worth one fresh try" assumption); planning adds one call per try and changes
nothing else. Cost is counted in calls, a planning call at PLAN_COST of a prove call.

Each simulated study runs the registered procedure: the 12-configuration grid on 48 dev problems
(1 repetition), the confirm stage (3 best feasible plus the baseline, 2 more repetitions), the
stop rules as analyze.py applies them at gate G2 (S2 first: fewer than 5 dev problems accepted
by any configuration in any repetition, grid and confirm; then S1: the baseline would be
frozen), the freeze (pass_rate, cost cap 3.0x, tie tolerance 0.02, ranked on 3 repetitions),
then the frozen configuration and the baseline on 240 held-out problems x 2 repetitions, H1's
exact sign-flip test (lattice 2) and its 90% bootstrap interval for the 3-point equivalence
reading.

Usage (power_output.md was made with the defaults)::

    python power.py [--sims 400] [--seed 20261218]

It prints one table row per scenario. Numbers are planning figures, not results.
"""

from __future__ import annotations

import argparse
import random
import statistics
import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from harnesslab.study.stats import sign_flip_test  # noqa: E402

DEV_N, HELD_N = 48, 240
CAP, TIE = 3.0, 0.02
PLAN_COST = 0.6
CONFIGS = [
    {"planning": p, "feedback_rounds": f, "retries": r}
    for p, f, r in product((False, True), (0, 1, 3), (1, 2))
]
BASELINE = {"planning": False, "feedback_rounds": 1, "retries": 1}
CONCENTRATION = 0.6  # Beta(a, b) with a + b = 0.6: strongly bimodal problem difficulty


def attempt(p: float, cfg: dict, rng: random.Random, null: bool) -> tuple[bool, float]:
    """One attempt: (accepted, calls used)."""
    rounds_per_try = 1 + cfg["feedback_rounds"]
    calls = 0.0
    first = True
    for _try in range(cfg["retries"]):
        if cfg["planning"]:
            calls += PLAN_COST
        for _round in range(rounds_per_try):
            calls += 1
            # under the null only the first round can succeed: later rounds cost and add nothing
            if (first or not null) and rng.random() < p:
                return True, calls
            first = False
    return False, calls


def problems(n: int, base: float, rng: random.Random) -> list[float]:
    a = base * CONCENTRATION
    b = (1 - base) * CONCENTRATION
    return [rng.betavariate(a, b) for _ in range(n)]


def run_cells(ps: list[float], cfg: dict, reps: int, rng: random.Random, null: bool):
    return [[attempt(p, cfg, rng, null) for _ in range(reps)] for p in ps]


def summary(cells) -> tuple[float, float, float]:
    """(mean per-problem rate, mean calls per attempt, calls per accepted attempt)."""
    rates = [statistics.fmean(ok for ok, _ in row) for row in cells]
    flat = [c for row in cells for c in row]
    calls = statistics.fmean(c for _, c in flat)
    passes = sum(ok for ok, _ in flat)
    return statistics.fmean(rates), calls, (sum(c for _, c in flat) / passes if passes else 1e9)


def choose(stats: dict[int, tuple[float, float, float]], base_index: int) -> list[int]:
    """Configurations ordered by the registered objective (feasible only)."""
    base_cost = stats[base_index][1]
    feasible = [i for i, s in stats.items() if s[1] <= CAP * base_cost + 1e-12]
    best = max(stats[i][0] for i in feasible)
    top = [i for i in feasible if stats[i][0] >= best - TIE - 1e-12]
    rest = [i for i in feasible if i not in top]
    top.sort(key=lambda i: (stats[i][2], -stats[i][0]))
    rest.sort(key=lambda i: (-stats[i][0], stats[i][2]))
    return top + rest


def boot_interval(d: list[float], rng: random.Random, level: float, n: int = 1000):
    means = sorted(statistics.fmean(rng.choices(d, k=len(d))) for _ in range(n))
    a = (1 - level) / 2
    return means[int(a * n)], means[min(n - 1, int((1 - a) * n))]


def one_study(base: float, null: bool, rng: random.Random) -> dict:
    dev = problems(DEV_N, base, rng)
    held = problems(HELD_N, base, rng)
    b = CONFIGS.index(BASELINE)
    grid = {i: run_cells(dev, c, 1, rng, null) for i, c in enumerate(CONFIGS)}
    order = choose({i: summary(cells) for i, cells in grid.items()}, b)
    confirmed = list(dict.fromkeys(order[:3] + [b]))
    for i in confirmed:
        more = run_cells(dev, CONFIGS[i], 2, rng, null)
        grid[i] = [row + extra for row, extra in zip(grid[i], more, strict=True)]
    # gate G2: S2 over every dev attempt of both stages, before S1
    if sum(any(ok for i in grid for ok, _ in grid[i][t]) for t in range(DEV_N)) < 5:
        return {"reading": "S2 floor"}
    frozen = choose({i: summary(grid[i]) for i in confirmed}, b)[0]
    if frozen == b:
        return {"reading": "S1 baseline kept"}
    f_cells = run_cells(held, CONFIGS[frozen], 2, rng, null)
    b_cells = run_cells(held, BASELINE, 2, rng, null)
    d = [
        statistics.fmean(ok for ok, _ in fr) - statistics.fmean(ok for ok, _ in br)
        for fr, br in zip(f_cells, b_cells, strict=True)
    ]
    p = sign_flip_test(d, lattice=2)
    p = 1.0 if p is None else p
    est = statistics.fmean(d)
    lo90, hi90 = boot_interval(d, rng, 0.90)
    lo95, hi95 = boot_interval(d, rng, 0.95)
    if p < 0.05:
        reading = "holds up" if est > 0 else "reversed"
    elif -0.03 < lo90 and hi90 < 0.03:
        reading = "no difference >= 3 points"
    else:
        reading = "inconclusive"
    return {"reading": reading, "delta": est, "half_width": (hi95 - lo95) / 2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sims", type=int, default=400)
    ap.add_argument("--seed", type=int, default=20261218)
    args = ap.parse_args(argv)
    rng = random.Random(args.seed)
    readings = ("S2 floor", "S1 baseline kept", "holds up", "no difference >= 3 points",
                "inconclusive", "reversed")  # fmt: skip
    print("| scenario | base rate per round | " + " | ".join(readings)
          + " | mean Delta_H | mean 95% half-width |")  # fmt: skip
    print("|" + "---|" * (len(readings) + 4))
    for null, base in [(False, x) for x in (0.02, 0.04, 0.08, 0.15, 0.25, 0.40)] + [
        (True, 0.08),
        (True, 0.25),
    ]:
        runs = [one_study(base, null, rng) for _ in range(args.sims)]
        share = {r: sum(x["reading"] == r for x in runs) / len(runs) for r in readings}
        tested = [x for x in runs if "delta" in x]
        delta = statistics.fmean(x["delta"] for x in tested) if tested else float("nan")
        half = statistics.fmean(x["half_width"] for x in tested) if tested else float("nan")
        name = "null (rounds add nothing)" if null else "rounds = fresh tries"
        print(f"| {name} | {base:.2f} | " + " | ".join(f"{share[r]:.2f}" for r in readings)
              + f" | {100 * delta:+.1f} pt | {100 * half:.1f} pt |")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
