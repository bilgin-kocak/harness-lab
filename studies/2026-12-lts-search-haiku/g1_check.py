"""G1 checks on the smoke records (REGISTRATION.md section 10). Prints ids and numbers only.

Usage: python -I studies/2026-12-lts-search-haiku/g1_check.py studies/2026-12-lts-search-haiku \
    [<phase directory> <stage>]  (default: smoke smoke; the search: dev grid, dev confirm;
    held-out: held_out held_out, planned from freeze.json and split.json)

Written after the registration, for gate G1; it only reads the records and the stage plan. Per
record it checks that the configuration matches the plan, that no attempt used more rounds than
its configuration allows, that an attempt that ran out ("exhausted") used every try and round,
and that planning calls match tries; it counts refusals, max_tokens stops, served models, round
outcomes and the final checks' build laps.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

S = Path(sys.argv[1])
PHASE, STAGE = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("smoke", "smoke")
MODEL = "claude-haiku-5-5"
BUILD_LAP = re.compile(r"\bbuild=([0-9]+(?:\.[0-9]+)?)")


def rows(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_bytes().split(b"\n") if x.strip()]


plan_file = S / PHASE / "plans" / f"{STAGE}.json"
if plan_file.exists():
    plan = json.loads(plan_file.read_text())
else:
    # The held-out phase writes no plan file: its plan is the freeze's two configurations on the
    # split's held-out problems.
    freeze = json.loads((S / "freeze.json").read_text())
    split = json.loads((S / "split.json").read_text())
    plan = {
        "configs": [
            {"config_hash": freeze[k]["config_hash"], "values": freeze[k]["config"]}
            for k in ("frozen", "baseline")
        ],
        "tasks": [e["id"] for e in split[PHASE]],
        "repetitions": int(freeze["held_out_spec"]["repetitions"]),
    }
recs = [r for r in rows(S / PHASE / "attempts.jsonl") if r.get("stage") == STAGE]
res = rows(S / PHASE / "reservations.jsonl")
values = {c["config_hash"]: c["values"] for c in plan.get("configs", [])}
print(
    f"records {len(recs)}, reservations {len(res)}, planned configs {len(values)}, "
    f"planned tasks {len(plan.get('tasks', []))}"
)
problems: list[str] = []
cells = Counter((r["task_id"], r["config_hash"], r["repetition"]) for r in recs)
print("duplicate cells:", sum(1 for n in cells.values() if n > 1))
print("harness errors:", sum(1 for r in recs if r.get("harness_error")))
status = Counter((r.get("attempt") or {}).get("status") for r in recs)
verdicts = Counter((r.get("verdict") or {}).get("status") for r in recs)
print("attempt status:", dict(status))
print("verdicts:", dict(verdicts))
stops = Counter(((r.get("attempt") or {}).get("details") or {}).get("stop") for r in recs)
print("stop reasons:", dict(stops))
refusals = maxtok = 0
laps = []
served = Counter()
outcomes = Counter()
for r in recs:
    a = r.get("attempt") or {}
    d = a.get("details") or {}
    o = a.get("output") or {}
    cfg = d.get("config") or {}
    want = values.get(r["config_hash"])
    if want is not None and {k: cfg.get(k) for k in want} != want:
        problems.append(f"{r['task_id']} {r['config_hash'][:8]}: config {cfg} != plan {want}")
    p, f, t = (
        bool(cfg.get("planning")),
        int(cfg.get("feedback_rounds", 0)),
        int(cfg.get("retries", 0)),
    )
    calls = d.get("calls") or []
    plans = sum(1 for c in calls if c.get("kind") == "plan")
    rounds = d.get("rounds") or []
    tries, used = o.get("tries_used"), o.get("rounds_used")
    max_rounds = t * (1 + f)
    if used is not None and used > max_rounds:
        problems.append(f"{r['task_id']} {r['config_hash'][:8]}: {used} rounds > {max_rounds}")
    if d.get("stop") == "exhausted" and (used != max_rounds or tries != t):
        problems.append(
            f"{r['task_id']} {r['config_hash'][:8]}: exhausted with {tries} tries, {used} rounds"
            f" (want {t}, {max_rounds})"
        )
    if p and tries is not None and plans != tries:
        problems.append(f"{r['task_id']} {r['config_hash'][:8]}: {plans} plan calls, {tries} tries")
    if not p and plans:
        problems.append(f"{r['task_id']} {r['config_hash'][:8]}: plan calls without planning")
    refusals += int((d.get("refusals") or {}).get("count", 0))
    maxtok += int(d.get("max_tokens_stops", 0))
    for c in calls:
        served[c.get("model")] += 1
    for y in rounds:
        outcomes[y.get("outcome")] += 1
    times = str(((r.get("verdict") or {}).get("details") or {}).get("check_times") or "")
    m = BUILD_LAP.search(times)
    if m:
        laps.append(float(m.group(1)))
    elif (r.get("verdict") or {}).get("details", {}).get("outcome") not in (None, "no_file"):
        problems.append(f"{r['task_id']} {r['config_hash'][:8]}: no build lap in check_times")
print("refusals:", refusals, " max_tokens stops:", maxtok)
print("served models (calls):", dict(served))
print("round outcomes:", dict(outcomes))
if laps:
    print(
        f"final-check build laps: n {len(laps)}, max {max(laps):.1f} s, over 30 s: "
        f"{sum(x > 30 for x in laps)}"
    )
done = {
    (r["task_id"], r["config_hash"], r["repetition"]) for r in recs if not r.get("harness_error")
}
n_reps = int(plan.get("repetitions", 1))
starts = plan.get("repetition_starts") or {}
planned = {
    (t_, h, k)
    for t_ in plan.get("tasks", [])
    for h in values
    for k in range(int(starts.get(f"{h}|{t_}", 0)), int(starts.get(f"{h}|{t_}", 0)) + n_reps)
}
print("planned cells without a valid record:", len(planned - done))
print("problems:", len(problems))
for x in problems:
    print("  -", x)
