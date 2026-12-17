"""The registered analysis of the lean-lts search study (REGISTRATION.md, sections 2 and 8).

Written and committed before any paid call. Usage::

    python studies/2026-12-lts-search-haiku/analyze.py [--study-dir DIR] [--out FILE]

Reads ``freeze.json``, ``split.json`` and the dev and held-out records, prints a summary and
writes the full output to ``<study-dir>/analysis.json`` (or ``--out``). It calls nothing and
changes nothing else.

**Before the freeze** (gate G2, no ``freeze.json`` yet) it checks the stop rule S2 over every dev
record. Under S2 it writes the registered S2 result (the dev table and its cost); the freeze is
not run. Otherwise it checks that the grid and confirm stages have a valid record for every
planned cell, prints whether the freeze may run, and writes nothing.

**Arms** (from the freeze): ``baseline`` (planning off, 1 feedback round, 1 try) and ``frozen``
(the configuration the registered search froze).

**Unit.** A problem's accepted rate in an arm: its accepted attempts over the repetitions that
have a valid record in both arms (2 on a complete run). An attempt is accepted when the final
check of its file by LTS's checker passed (``metrics.verified``); unverifiable counts as not
accepted. The registered results are this script's output; the protocol's own report is
descriptive.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from harnesslab.study.stats import exact_sign_test, sign_flip_test  # noqa: E402
from harnesslab.study.store import StudyStore  # noqa: E402

MODEL = "claude-haiku-5-5"
SEED = 20261218
BOOT = 10_000
ALPHA = 0.05
SESOI = 0.03  # 3 points of the accepted rate
CPA_MARGIN = 1.2  # H3: no difference of 20% or more
LATTICE = 2  # rates over 1 or 2 repetitions are multiples of 1/2: the sign-flip p is exact
FLOOR_DEV_PROBLEMS = 5  # stop rule S2
DEV_STAGES = ("grid", "confirm")  # the dev stages of study.yaml
STRATA = ("known", "open", "warmup")
TOL = 1e-9


# --------------------------------------------------------------------------- record fields


def accepted(r: dict) -> bool:
    return bool((r.get("metrics") or {}).get("verified"))


def unverifiable(r: dict) -> bool:
    return bool((r.get("metrics") or {}).get("unverifiable"))


def details(r: dict) -> dict:
    return (r.get("attempt") or {}).get("details") or {}


def vdetails(r: dict) -> dict:
    return (r.get("verdict") or {}).get("details") or {}


def charged(r: dict) -> float:
    if r.get("charged_usd") is not None:
        return float(r["charged_usd"])
    return float((r.get("metrics") or {}).get("cost_usd") or 0.0)


def lean_seconds(r: dict) -> float:
    """In-loop plus final check seconds (time waiting for a Lean slot excluded)."""
    m = r.get("metrics") or {}
    return float(m.get("check_seconds") or 0.0) + float(m.get("verify_seconds") or 0.0)


def round1(r: dict) -> dict:
    rounds = details(r).get("rounds") or []
    return rounds[0] if rounds else {}


def round1_is_last(r: dict) -> bool:
    """Round 1 is the attempt's last round (no feedback round, one try): the prover never
    checks it in the loop, and the final check decides it."""
    cfg = details(r).get("config") or {}
    return int(cfg.get("feedback_rounds", 1)) == 0 and int(cfg.get("retries", 1)) == 1


def round1_accepted(r: dict) -> bool:
    """Round 1's file was accepted: in the loop (and the attempt's final check passed), or, when
    round 1 is the attempt's last round, by the final check."""
    first = round1(r)
    if "inloop" in first:
        return (first["inloop"] or {}).get("verdict") == "accepted" and accepted(r)
    return round1_is_last(r) and first.get("outcome") == "file" and accepted(r)


def round1_class(r: dict) -> str:
    """Why round 1 did not pass in the loop, from check.sh's reason (its log is not kept)."""
    first = round1(r)
    if first.get("outcome") != "file":
        return f"no file ({first.get('outcome', 'none')})"
    if "inloop" not in first:
        return "cut by a cap before its check"
    inloop = first["inloop"] or {}
    if inloop.get("outcome") in ("timeout", "memory"):
        return inloop["outcome"]
    if inloop.get("outcome") != "verdict" or inloop.get("verdict") not in ("rejected", "accepted"):
        return "no verdict"
    reason = str(inloop.get("reason") or "").lower()
    if reason.startswith("lint"):
        return "lint"
    if "statement guard" in reason:
        return "statement guard"
    if reason.startswith("timeout"):
        return "timeout"
    if ": killed)" in reason:
        return "killed"
    if reason.startswith("does not compile") or reason.startswith("compiler reported errors"):
        return "does not compile"
    if "axiom" in reason:
        return "axioms"
    return "other rejection"


def first_call_cost(r: dict) -> float:
    calls = details(r).get("calls") or []
    prove = [c for c in calls if c.get("kind") == "prove"]
    return float(prove[0].get("cost_usd") or 0.0) if prove else 0.0


def served_mismatch(r: dict) -> bool:
    return any(
        c.get("model") not in (None, MODEL) for c in details(r).get("calls") or []
    ) or "ServedModelMismatch" in str((r.get("attempt") or {}).get("error") or "")


def build_lap(r: dict) -> float | None:
    for part in str(vdetails(r).get("check_times") or "").replace("check times:", "").split():
        key, _, value = part.partition("=")
        if key == "build":
            try:
                return float(value)
            except ValueError:
                return None
    return None


# --------------------------------------------------------------------------- statistics


def p_sign_flip(d: list[float]) -> float:
    p = sign_flip_test(d, lattice=LATTICE)
    return 1.0 if p is None else p


def percentile(values: list[float], level: float) -> list[float]:
    values = sorted(values)
    k = round((1.0 - level) / 2.0 * len(values))  # draws left out in each tail (rounded: 0.05 *
    # 10,000 is 499.99... in floating point)
    lo = values[min(k, len(values) - 1)]
    hi = values[max(0, len(values) - 1 - k)]
    return [lo, hi]


def stratified_resample(by_stratum: dict[str, list[str]], rng: random.Random) -> list[str]:
    out: list[str] = []
    for ids in by_stratum.values():
        out.extend(rng.choices(ids, k=len(ids)))
    return out


def boot(by_stratum: dict[str, list[str]], stat, levels: tuple[float, ...], seed: int) -> dict:
    """Percentile intervals of ``stat(sample)`` over problems resampled within strata."""
    rng = random.Random(seed)
    draws = [stat(stratified_resample(by_stratum, rng)) for _ in range(BOOT)]
    finite = [x for x in draws if x is not None and not math.isnan(x)]
    out = {"resamples": BOOT, "undefined_resamples": BOOT - len(finite)}
    for level in levels:
        out[f"ci{round(level * 100, 1):g}"] = percentile(finite, level) if finite else None
    return out


# --------------------------------------------------------------------------- data


BASELINE = {"planning": False, "feedback_rounds": 1, "retries": 1}


class Data:
    def __init__(self, study_dir: Path) -> None:
        path = study_dir / "freeze.json"
        self.freeze = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        self.split = json.loads((study_dir / "split.json").read_text(encoding="utf-8"))
        self.item = {e["id"]: e for e in self.split["dev"] + self.split["held_out"]}
        self.held = [e["id"] for e in self.split["held_out"]]
        self.dev = [e["id"] for e in self.split["dev"]]
        self.store = StudyStore(study_dir)
        self.dev_records = self.store.effective("dev")
        self.dev_all = self.store.records("dev")
        f = self.freeze
        if f is None:  # before the freeze (G2): the baseline is found by its configuration
            base = {
                r["config_hash"] for r in self.dev_records if details(r).get("config") == BASELINE
            }
            self.base_hash = base.pop() if len(base) == 1 else None
            self.frozen_hash, self.frozen_config, self.same, self.reps = None, {}, False, 0
        else:
            self.base_hash = f["baseline"]["config_hash"]
            self.frozen_hash = f["frozen"]["config_hash"]
            self.frozen_config = f["frozen"]["config"]
            self.same = bool(f["frozen"].get("same_as_baseline"))
            self.reps = int(f["held_out_spec"]["repetitions"])
        held = f is not None and not self.same
        self.held_all = self.store.records("held_out") if held else []
        self.records = self.store.effective("held_out") if held else []
        arm_of = {self.frozen_hash: "frozen", self.base_hash: "baseline"}
        self.cell = {
            (arm_of[r["config_hash"]], r["task_id"], int(r["repetition"])): r
            for r in self.records
            if r["config_hash"] in arm_of
        }
        self.common = {
            t: [k for k in range(self.reps) if all((a, t, k) in self.cell for a in self.arms)]
            for t in self.held
        }
        self.usable = [t for t in self.held if self.common[t]]
        self.complete = [t for t in self.held if len(self.common[t]) == self.reps]

    arms = ("frozen", "baseline")

    def att(self, arm: str, task: str) -> list[dict]:
        return [self.cell[(arm, task, k)] for k in self.common[task]]

    def rate(self, arm: str, task: str, value=accepted) -> float:
        return statistics.fmean(value(r) for r in self.att(arm, task))

    def strata(self, ids: list[str]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for t in ids:
            out.setdefault(self.item[t]["kind"], []).append(t)
        return out

    def dev_cells(self) -> dict[tuple[str, str], list[dict]]:
        cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for r in self.dev_records:
            cells[(r["config_hash"], r["task_id"])].append(r)
        return cells


def dev_delta(d: Data) -> tuple[dict[str, float], list[str]]:
    """Per dev problem: frozen minus baseline rate over the dev records both have."""
    cells = d.dev_cells()
    out: dict[str, float] = {}
    for t in d.dev:
        fr = {int(r["repetition"]): accepted(r) for r in cells.get((d.frozen_hash, t), [])}
        br = {int(r["repetition"]): accepted(r) for r in cells.get((d.base_hash, t), [])}
        common = sorted(set(fr) & set(br))
        if common:
            out[t] = statistics.fmean(fr[k] for k in common) - statistics.fmean(
                br[k] for k in common
            )
    return out, sorted(out)


def cpa(d: Data, arm: str, sample: list[str]) -> float | None:
    cost = sum(charged(r) for t in sample for r in d.att(arm, t))
    wins = sum(accepted(r) for t in sample for r in d.att(arm, t))
    return cost / wins if wins else None


def cpa_ratio(d: Data, sample: list[str]) -> float | None:
    f, b = cpa(d, "frozen", sample), cpa(d, "baseline", sample)
    if f is None or b is None or b <= 0:
        return None
    return f / b


def cpa_ratio_draw(d: Data, sample: list[str]) -> float | None:
    """The ratio in a bootstrap resample: infinite when only the frozen arm has no accepted
    attempt, 0 when only the baseline has none, undefined when neither has one."""
    f, b = cpa(d, "frozen", sample), cpa(d, "baseline", sample)
    if f is None and b is None:
        return None
    if f is None:
        return math.inf
    if b is None:
        return 0.0
    return f / b if b > 0 else None


# --------------------------------------------------------------------------- hypotheses


def problem_diffs(d: Data, ids: list[str], value=accepted, keep=None) -> dict[str, float]:
    """Per problem: frozen minus baseline rate over the matched repetitions; with ``keep``, only
    the repetitions where both arms' records pass it (a problem with none is left out)."""
    out = {}
    for t in ids:
        pairs = list(zip(d.att("frozen", t), d.att("baseline", t), strict=True))
        if keep is not None:
            pairs = [(f, b) for f, b in pairs if keep(f) and keep(b)]
        if pairs:
            out[t] = statistics.fmean(value(f) for f, _ in pairs) - statistics.fmean(
                value(b) for _, b in pairs
            )
    return out


def h1(
    d: Data,
    value=accepted,
    sample: list[str] | None = None,
    stratified: bool = True,
    keep=None,
) -> dict:
    ids = sample if sample is not None else d.usable
    diffs = problem_diffs(d, ids, value, keep)
    if not diffs:
        return {"n_problems": 0, "reading": "not estimable"}
    est = statistics.fmean(diffs.values())
    p = p_sign_flip(list(diffs.values()))
    groups = d.strata(list(diffs)) if stratified else {"all": list(diffs)}
    ci = boot(groups, lambda s: statistics.fmean(diffs[t] for t in s), (0.95, 0.90), SEED)
    lo90, hi90 = ci["ci90"]
    if p < ALPHA:
        reading = "HOLDS UP" if est > 0 else "REVERSED"
    elif -SESOI < lo90 and hi90 < SESOI:
        reading = "NO DIFFERENCE OF 3 POINTS OR MORE"
    else:
        reading = "INCONCLUSIVE"
    up = sum(v > TOL for v in diffs.values())
    down = sum(v < -TOL for v in diffs.values())
    return {
        "n_problems": len(diffs),
        "estimate": est,
        "sign_flip_p": p,
        **ci,
        "problems_up": up,
        "problems_down": down,
        "reading": reading,
    }


def hypotheses(d: Data) -> dict:
    out: dict[str, Any] = {"H1": h1(d)}
    # H1 beside: attempt-level McNemar, baseline headroom, gain per extra call
    wins = losses = 0
    for t in d.usable:
        for fr, br in zip(d.att("frozen", t), d.att("baseline", t), strict=True):
            wins += accepted(fr) and not accepted(br)
            losses += accepted(br) and not accepted(fr)
    calls = {
        a: statistics.fmean(
            float((r.get("metrics") or {}).get("llm_calls") or 0)
            for t in d.usable
            for r in d.att(a, t)
        )
        for a in d.arms
    }
    base_rate = statistics.fmean(d.rate("baseline", t) for t in d.usable)
    extra = calls["frozen"] - calls["baseline"]
    out["H1_beside"] = {
        "mcnemar_frozen_only": wins,
        "mcnemar_baseline_only": losses,
        "mcnemar_exact_p": exact_sign_test(wins, losses),
        "baseline_unaccepted_share": 1 - base_rate,
        "mean_calls_per_attempt": calls,
        "delta_per_extra_mean_call": (out["H1"]["estimate"] / extra) if extra > TOL else None,
    }

    # H2: shrinkage, dev and held-out resampled independently
    dev_d, dev_ids = dev_delta(d)
    held_d = {t: d.rate("frozen", t) - d.rate("baseline", t) for t in d.usable}
    if dev_d and held_d:
        delta_dev = statistics.fmean(dev_d.values())
        rng = random.Random(SEED + 2)
        draws = []
        hs, ds = d.strata(list(held_d)), d.strata(dev_ids)
        for _ in range(BOOT):
            h = statistics.fmean(held_d[t] for t in stratified_resample(hs, rng))
            v = statistics.fmean(dev_d[t] for t in stratified_resample(ds, rng))
            draws.append(h - v)
        ci = percentile(draws, 0.975)
        shrink = out["H1"]["estimate"] - delta_dev
        reading = (
            "SMALLER ON HELD-OUT THAN ON DEV"
            if ci[1] < 0
            else "LARGER ON HELD-OUT THAN ON DEV"
            if ci[0] > 0
            else "CONSISTENT WITH DEV"
        )
        out["H2"] = {
            "delta_dev": delta_dev,
            "delta_held_out": out["H1"]["estimate"],
            "estimate": shrink,
            "ci97.5": ci,
            "ratio_held_out_to_dev": (out["H1"]["estimate"] / delta_dev)
            if abs(delta_dev) > TOL
            else None,
            "n_dev_problems": len(dev_ids),
            "reading": reading,
        }
    else:
        out["H2"] = {"reading": "not estimable"}

    # H3: cost per accepted proof, frozen over baseline
    ratio = cpa_ratio(d, d.usable)
    if ratio is None:
        out["H3"] = {"reading": "NOT ESTIMABLE (an arm has no accepted attempt)"}
    else:
        h3_boot = boot(d.strata(d.usable), lambda s: cpa_ratio_draw(d, s), (0.975,), SEED + 3)
        ci = h3_boot["ci97.5"]
        if ci is None:
            reading = "INCONCLUSIVE"
        elif ci[0] > 1:
            reading = "DEARER PER ACCEPTED PROOF"
        elif ci[1] < 1:
            reading = "CHEAPER PER ACCEPTED PROOF"
        elif 1 / CPA_MARGIN < ci[0] and ci[1] < CPA_MARGIN:
            reading = "NO DIFFERENCE OF 20% OR MORE"
        else:
            reading = "INCONCLUSIVE"
        out["H3"] = {
            "cpa_frozen_usd": cpa(d, "frozen", d.usable),
            "cpa_baseline_usd": cpa(d, "baseline", d.usable),
            "estimate": ratio,
            "ci97.5": ci,
            "undefined_resamples": h3_boot["undefined_resamples"],
            "reading": reading,
        }

    # success criterion: depends on how the frozen configuration won on dev (section 2)
    cells = d.dev_cells()

    def dev_rate(h: str) -> float:
        rates = [
            statistics.fmean(accepted(r) for r in cells[(h, t)]) for t in d.dev if (h, t) in cells
        ]
        return statistics.fmean(rates) if rates else float("nan")

    won_on_cost = dev_rate(d.frozen_hash) <= dev_rate(d.base_hash) + TOL
    out["criterion"] = {
        "frozen_won_on_cost_only": won_on_cost,
        "success": (
            out["H1"]["reading"] == "NO DIFFERENCE OF 3 POINTS OR MORE"
            and out["H3"]["reading"] == "CHEAPER PER ACCEPTED PROOF"
        )
        if won_on_cost
        else out["H1"]["reading"] == "HOLDS UP",
    }
    return out


# --------------------------------------------------------------------------- descriptive


def dev_table(d: Data) -> list[dict]:
    by_cfg: dict[str, list[dict]] = defaultdict(list)
    for r in d.dev_records:
        by_cfg[r["config_hash"]].append(r)
    base_cost = (
        statistics.fmean(charged(r) for r in by_cfg.get(d.base_hash, []))
        if by_cfg.get(d.base_hash)
        else None
    )
    rows = []
    for h, recs in by_cfg.items():
        cfg = details(recs[0]).get("config") or {}
        tasks = sorted({r["task_id"] for r in recs})
        per_task = [statistics.fmean(accepted(r) for r in recs if r["task_id"] == t) for t in tasks]
        wins = sum(accepted(r) for r in recs)
        cost = sum(charged(r) for r in recs)
        rounds = [x for r in recs for x in details(r).get("rounds") or []]
        rows.append(
            {
                "config": cfg,
                "config_hash": h,
                "frozen": h == d.frozen_hash,
                "baseline": h == d.base_hash,
                "records": len(recs),
                "repetitions_max": 1 + max(int(r["repetition"]) for r in recs),
                "accepted_rate": statistics.fmean(per_task),
                "cost_per_attempt_usd": cost / len(recs),
                "cost_ratio_to_baseline": (cost / len(recs)) / base_cost if base_cost else None,
                "cpa_usd": cost / wins if wins else None,
                "lean_seconds_per_accepted": sum(lean_seconds(r) for r in recs) / wins
                if wins
                else None,
                "calls_per_attempt": statistics.fmean(
                    float((r.get("metrics") or {}).get("llm_calls") or 0) for r in recs
                ),
                "unverifiable": sum(unverifiable(r) for r in recs),
                "refusals": sum(int((r.get("metrics") or {}).get("refusals") or 0) for r in recs),
                "no_file_rounds": sum(x.get("outcome") not in ("file", None) for x in rounds),
                "max_tokens_stops": sum(
                    int((r.get("metrics") or {}).get("max_tokens_stops") or 0) for r in recs
                ),
            }
        )
    rows.sort(key=lambda x: (-x["accepted_rate"], x["cost_per_attempt_usd"]))
    return rows


def knob_effects(d: Data) -> dict:
    """Exploratory: mean dev accepted rate by knob level, over the grid's repetition 0."""
    out: dict[str, dict[str, float]] = {}
    grid = [r for r in d.dev_records if int(r["repetition"]) == 0]
    for knob in ("planning", "feedback_rounds", "retries"):
        levels: dict[str, list[bool]] = defaultdict(list)
        for r in grid:
            levels[str((details(r).get("config") or {}).get(knob))].append(accepted(r))
        out[knob] = {k: statistics.fmean(v) for k, v in sorted(levels.items())}
    return out


def single_call(d: Data) -> dict:
    """E4: round 1 of the baseline on held-out, which is one call checked in the loop."""
    recs = [r for t in d.usable for r in d.att("baseline", t)]
    wins = sum(round1_accepted(r) for r in recs)
    cost = sum(first_call_cost(r) for r in recs)
    return {
        "attempts": len(recs),
        "accepted": wins,
        "rate": wins / len(recs) if recs else None,
        "cost_per_accepted_usd": cost / wins if wins else None,
    }


def subgroups(d: Data) -> dict:
    out: dict[str, Any] = {}
    sizes = sorted(d.item[t]["ref_bytes"] for t in d.usable)
    cut = [sizes[len(sizes) // 3], sizes[2 * len(sizes) // 3]] if sizes else [0, 0]

    def tercile(t: str) -> str:
        b = d.item[t]["ref_bytes"]
        return "short" if b <= cut[0] else "middle" if b <= cut[1] else "long"

    keys = {
        "kind": lambda t: d.item[t]["kind"],
        "lean_flag": lambda t: str(d.item[t]["lean_flag"]),
        "source": lambda t: "Erdős" if d.item[t]["source"].startswith("Erd") else "other",
        "reference_size_tercile": tercile,
    }
    for name, key in keys.items():
        groups: dict[str, list[str]] = defaultdict(list)
        for t in d.usable:
            groups[key(t)].append(t)
        out[name] = {
            g: {
                "n": len(ids),
                "frozen_rate": statistics.fmean(d.rate("frozen", t) for t in ids),
                "baseline_rate": statistics.fmean(d.rate("baseline", t) for t in ids),
                "delta": statistics.fmean(d.rate("frozen", t) - d.rate("baseline", t) for t in ids),
            }
            for g, ids in sorted(groups.items())
        }
    out["reference_size_cuts_bytes"] = cut
    return out


def parity_and_rescue(d: Data) -> dict:
    out: dict[str, Any] = {}
    if not d.frozen_config.get("planning"):
        out["first_call_parity"] = {
            a: statistics.fmean(round1_accepted(r) for t in d.usable for r in d.att(a, t))
            for a in d.arms
        }
        # round 1 of a 1-round attempt is decided by the final check (3,300 s), not in the loop
        out["first_call_parity_final_check_only"] = {
            a: all(round1_is_last(r) for t in d.usable for r in d.att(a, t)) for a in d.arms
        }
    rescue: dict[str, dict[str, list[bool]]] = {a: defaultdict(list) for a in d.arms}
    for a in d.arms:
        for t in d.usable:
            for r in d.att(a, t):
                if (round1(r).get("inloop") or {}).get("verdict") == "accepted":
                    continue
                if round1_is_last(r):  # no later round could rescue it
                    continue
                rescue[a][round1_class(r)].append(accepted(r))
    out["rescue_after_failed_round1"] = {
        a: {k: {"n": len(v), "accepted": sum(v)} for k, v in sorted(rescue[a].items())}
        for a in d.arms
    }
    out["disproofs"] = {
        a: sum(
            bool((r.get("metrics") or {}).get("disproof")) for t in d.usable for r in d.att(a, t)
        )
        for a in d.arms
    }
    return out


def drift(d: Data) -> dict:
    recs = sorted(d.records, key=lambda r: str(r.get("started_at") or ""))
    q = max(1, math.ceil(len(recs) / 4))
    out = {}
    for i in range(0, len(recs), q):
        part = recs[i : i + q]
        out[f"quarter_{i // q + 1}"] = {
            a: (
                statistics.fmean(accepted(r) for r in part if r["config_hash"] == h)
                if any(r["config_hash"] == h for r in part)
                else None
            )
            for a, h in (("frozen", d.frozen_hash), ("baseline", d.base_hash))
        }
    return out


def integrity(d: Data) -> dict:
    out: dict[str, Any] = {}
    for a, h in (("frozen", d.frozen_hash), ("baseline", d.base_hash)):
        recs = [r for r in d.records if r["config_hash"] == h]
        every = [r for r in d.held_all if r["config_hash"] == h]
        statuses = Counter((r.get("attempt") or {}).get("status") for r in recs)
        laps = [x for x in (build_lap(r) for r in recs) if x is not None]
        out[a] = {
            "valid_records": len(recs),
            "harness_error_records": sum(bool(r.get("harness_error")) for r in every),
            "statuses": dict(statuses),
            "unverifiable": sum(unverifiable(r) for r in recs),
            "refusals": sum(int((r.get("metrics") or {}).get("refusals") or 0) for r in recs),
            "max_tokens_stops": sum(
                int((r.get("metrics") or {}).get("max_tokens_stops") or 0) for r in recs
            ),
            "served_model_mismatch": sum(served_mismatch(r) for r in recs),
            "capped": statuses.get("capped", 0),
            "capped_and_accepted": sum(
                (r.get("attempt") or {}).get("status") == "capped" and accepted(r) for r in recs
            ),
            "worst_case_exceeded": sum(bool(details(r).get("worst_case_exceeded")) for r in recs),
            "solo_retries": sum("solo_retry" in vdetails(r) for r in recs),
            "final_build_lap_over_30s": sum(x > 30 for x in laps),
            "final_build_lap_max_s": max(laps) if laps else None,
        }
    out["usable_problems"] = len(d.usable)
    out["complete_problems"] = len(d.complete)
    missing = [
        {"arm": a, "task_id": t, "repetition": k}
        for a in d.arms
        for t in d.held
        for k in range(d.reps)
        if (a, t, k) not in d.cell
    ]
    out["missing_cells"] = len(missing)
    out["missing_cells_by_arm"] = dict(Counter(m["arm"] for m in missing))
    out["missing_cell_list"] = missing
    out["problems_left_out_of_H1"] = [t for t in d.held if not d.common[t]]
    # records whose repetition has no valid record in the other arm (left out of H1)
    out["records_without_a_match"] = {
        a: sum(
            (a, t, k) in d.cell and (o, t, k) not in d.cell for t in d.held for k in range(d.reps)
        )
        for a, o in (("frozen", "baseline"), ("baseline", "frozen"))
    }
    # (problem, repetition) slots without a valid record in both arms
    out["unmatched_repetitions"] = sum(d.reps - len(d.common[t]) for t in d.held)
    return out


def sensitivity(d: Data) -> dict:
    out = {}
    # a repetition is dropped in both arms when either arm's attempt is unverifiable
    out["unverifiable_attempts_dropped"] = h1(d, keep=lambda r: not unverifiable(r))
    clean = [t for t in d.usable if not any(unverifiable(r) for a in d.arms for r in d.att(a, t))]
    out["problems_with_unverifiable_dropped"] = h1(d, sample=clean)
    out["complete_cases"] = h1(d, sample=d.complete)
    out["no_lean_flag"] = h1(d, sample=[t for t in d.usable if not d.item[t]["lean_flag"]])
    out["no_polarity_or_short_flags"] = h1(
        d,
        sample=[
            t
            for t in d.usable
            if not d.item[t].get("ref_polarity_contradicts_catalogue")
            and not d.item[t].get("ref_short")
        ],
    )
    out["unstratified_bootstrap"] = h1(d, stratified=False)
    for v in out.values():
        if isinstance(v, dict):
            v.pop("resamples", None)
    return out


def cost(d: Data) -> dict:
    out = {}
    for a in d.arms:
        recs = [r for t in d.usable for r in d.att(a, t)]
        wins = sum(accepted(r) for r in recs)
        total = sum(charged(r) for r in recs)
        lean = sum(lean_seconds(r) for r in recs)
        out[a] = {
            "attempts": len(recs),
            "accepted": wins,
            "charged_usd": total,
            "cost_per_attempt_usd": total / len(recs) if recs else None,
            "cpa_usd": total / wins if wins else None,
            "lean_seconds_per_accepted": lean / wins if wins else None,
            "lean_seconds_per_attempt": lean / len(recs) if recs else None,
        }
    out["held_out_charged_usd_all_records"] = sum(charged(r) for r in d.held_all)
    out["dev_charged_usd_all_records"] = sum(charged(r) for r in d.dev_all)
    out |= interrupted(d)
    return out


def interrupted(d: Data) -> dict:
    """Cells that started and wrote no record: the protocol charges each its full reservation
    (an upper bound on what it spent), reported apart from the records' charges."""
    out = {}
    for phase in ("smoke", "dev", "held_out"):
        dangling = d.store.dangling_reservations(phase)
        out[f"{phase}_interrupted_cells"] = len(dangling)
        out[f"{phase}_interrupted_reserved_usd"] = sum(float(e.get("usd") or 0) for e in dangling)
    return out


def unrecorded_dev_cells(d: Data) -> dict[str, int | None]:
    """Per dev stage: planned cells without a valid record (None: the stage has no plan)."""
    done = {(r["task_id"], r["config_hash"], int(r["repetition"])) for r in d.dev_records}
    out: dict[str, int | None] = {}
    for stage in DEV_STAGES:
        plan = d.store.read_plan("dev", stage)
        # the protocol writes "decision": "run" in a plan with cells; "nothing_to_run" and
        # "skipped" mean the stage ran none, which this registration does not allow
        if plan is None or plan.get("decision", "run") != "run":
            out[stage] = None
            continue
        n = 0
        for c in plan["configs"]:
            for t in plan["tasks"]:
                start = int(plan["repetition_starts"].get(f"{c['config_hash']}|{t}", 0))
                for k in range(start, start + int(plan["repetitions"])):
                    n += (t, c["config_hash"], k) not in done
        out[stage] = n
    return out


def stop_rules(d: Data) -> dict:
    cells = d.dev_cells()
    ever = {t for (_h, t), recs in cells.items() if any(accepted(r) for r in recs)}
    return {
        "S1_baseline_frozen": d.same,
        "S2_dev_problems_ever_accepted": len(ever),
        "S2_floor": len(ever) < FLOOR_DEV_PROBLEMS,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--study-dir", type=Path, default=HERE)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    d = Data(args.study_dir)
    rules = stop_rules(d)
    if d.freeze is None and not rules["S2_floor"]:  # gate G2: may the freeze run?
        missing = unrecorded_dev_cells(d)
        ever = rules["S2_dev_problems_ever_accepted"]
        print(f"S2 does not apply: {ever} of {len(d.dev)} dev problems were ever accepted.")
        print(f"planned dev cells without a valid record, by stage: {missing}")
        if d.base_hash is None or any(n != 0 for n in missing.values()):
            print("THE FREEZE MAY NOT RUN: a stage has no plan or unrecorded cells, or no baseline")
            return 1
        print("every planned dev cell has a valid record: the freeze may run. Nothing written.")
        return 0
    result: dict[str, Any] = {
        "study": "2026-12-lts-search-haiku",
        "frozen": d.freeze["frozen"] if d.freeze else None,
        "stop_rules": rules,
        "dev_table": dev_table(d),
        "dev_knob_effects_exploratory": knob_effects(d),
    }
    if rules["S2_floor"]:  # checked first: under S2 there is no freeze to read
        result["reading"] = (
            f"S2: floor on dev ({rules['S2_dev_problems_ever_accepted']} of {len(d.dev)} dev "
            "problems ever accepted). The held-out phase was not run."
        )
        result["dev_cost"] = {
            "dev_charged_usd_all_records": sum(charged(r) for r in d.dev_all),
            **interrupted(d),
        }
        # S2 is a floor: cells the run never recorded are reported beside it
        result["unrecorded_dev_cells"] = unrecorded_dev_cells(d)
    elif d.same:
        result["reading"] = (
            "S1: the search kept the baseline: no configuration beat it by more than 2 points at "
            "<= 3x its cost. The held-out phase was not run."
        )
    elif not d.usable:
        result["reading"] = "no held-out records"
    else:
        result |= {
            "hypotheses": hypotheses(d),
            "single_call_E4": single_call(d),
            "subgroups": subgroups(d),
            "parity_rescue_disproofs": parity_and_rescue(d),
            "drift": drift(d),
            "integrity": integrity(d),
            "sensitivity": sensitivity(d),
            "cost": cost(d),
        }
    out = args.out or (args.study_dir / "analysis.json")
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if "hypotheses" in result:
        hy = result["hypotheses"]
        h = hy["H1"]
        print(
            f"H1: {h['reading']} (delta {100 * h['estimate']:+.1f} points, p = "
            f"{h['sign_flip_p']:.4f}, 95% CI {[round(100 * x, 1) for x in h['ci95']]})"
        )
        print(f"H2: {hy['H2']['reading']}")
        print(f"H3: {hy['H3']['reading']}")
        print(f"criterion met: {hy['criterion']['success']}")
    else:
        print(result["reading"])
    print(f"written: {out}")
    if rules["S2_floor"] and d.freeze is None:  # gate G2 under S2: the study ends here
        print("THE FREEZE MAY NOT RUN: S2 applies (REGISTRATION.md 8.8); the study ends here")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
