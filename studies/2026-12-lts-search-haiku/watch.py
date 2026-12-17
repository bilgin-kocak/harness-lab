"""The supervisor's watchdog: should the running phase stop now? ($0, reads only)

``run_phase.sh`` calls it once a minute while a phase runs, and once after it ends. It prints
one line per reason to stop and exits 10 if there is any, else exits 0 silently. Reasons:

* ``oom``: the kernel killed a process since the phase started (``oom_kill`` in /proc/vmstat
  went past ``--oom-base``);
* ``disk``: under 2 GB free on the filesystem that holds the study or formal-conjectures;
* ``cap``: the study's charges reach ``--cap-usd`` (the total the owner approved so far, below
  the spec's own $140 cap). Charges are the records' ``charged_usd`` plus the full reservation
  of every cell that started and wrote no record, which the protocol's budget charges for good
  (a re-run gets a new reservation). With ``--settled`` (no run in progress: before and after a
  run) every such reservation counts. During a run those of the run itself are still in flight,
  so the supervisor passes ``--base-usd``: the dangling total it measured before the run
  (``--dangling-usd``);
* ``served model``: a call in the phase's records was served by another model than
  ``--model`` (the attempt ends with no file; one is enough to stop);
* ``build lap``: a final check of the phase spent more than 30 s in ``lake build`` (the module
  was not prebuilt; the sentinel and the reference checks assume it is).

Served model and build lap look only at records after the first ``--after`` of the phase (the
supervisor passes the count when it starts), so a record the owner has seen does not block a
supervisor the owner started again. Records are only ever appended.

Exit codes: 0 no reason, 10 a reason to stop (printed), anything else a crash of the watchdog
itself, which the supervisor tells apart from an objection. Records hold model output, so run
it with ``python -I``; a line caught mid-append (even inside a multi-byte character) is skipped.

Usage::

    python -I watch.py --phase smoke --model claude-haiku-5-5 --cap-usd 2 --oom-base 0 \\
        --fc-dir <formal-conjectures checkout> [--settled | --base-usd 3.0]
    python -I watch.py --oom-now        # print the kernel's oom_kill counter
    python -I watch.py --dangling-usd   # print the reservations of cells with no record
    python -I watch.py --count-records dev   # print the number of records of a phase
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PHASES = ("smoke", "dev", "held_out")
MIN_FREE_BYTES = 2 * 10**9
MAX_BUILD_LAP_S = 30.0
OBJECTION = 10
CRASH = 4
BUILD_LAP = re.compile(r"\bbuild=([0-9]+(?:\.[0-9]+)?)")


def records(phase: str, name: str = "attempts.jsonl") -> list[dict]:
    path = HERE / phase / name
    if not path.exists():
        return []
    rows = []
    for line in path.read_bytes().split(b"\n"):
        if line.strip():
            try:
                rows.append(json.loads(line.decode("utf-8")))
            except ValueError:  # UnicodeDecodeError is a ValueError too
                continue  # a line being written; the next run reads it whole
    return rows


def oom_kills() -> int:
    for line in Path("/proc/vmstat").read_text().splitlines():
        name, _, value = line.partition(" ")
        if name == "oom_kill":
            return int(value)
    return 0


def dangling_usd() -> float:
    """The reservations of cells that started and wrote no record (charged in full)."""
    total = 0.0
    for p in PHASES:
        recorded = {r.get("reservation_id") for r in records(p)}
        total += sum(
            float(e.get("usd") or 0.0)
            for e in records(p, "reservations.jsonl")
            if e.get("id") not in recorded
        )
    return total


def reasons(args: argparse.Namespace) -> list[str]:
    out = []
    kills = oom_kills()
    if kills > args.oom_base:
        out.append(f"oom: the kernel killed {kills - args.oom_base} process(es) in this phase")
    for where in (HERE, args.fc_dir):
        free = shutil.disk_usage(where).free
        if free < MIN_FREE_BYTES:
            out.append(f"disk: {free / 1e9:.2f} GB free at {where}")
    spent = sum(float(r.get("charged_usd") or 0.0) for p in PHASES for r in records(p))
    spent += dangling_usd() if args.settled else args.base_usd
    if spent >= args.cap_usd:
        out.append(f"cap: ${spent:.4f} charged, the approved total is ${args.cap_usd:g}")
    phase_dir = (
        "smoke" if args.phase == "smoke" else "held_out" if args.phase == "heldout" else "dev"
    )
    for r in records(phase_dir)[args.after :]:
        cell = f"{r.get('task_id')} {str(r.get('config_hash'))[:8]} rep {r.get('repetition')}"
        details = (r.get("attempt") or {}).get("details") or {}
        served = {c.get("model") for c in details.get("calls") or [] if c.get("model")}
        if served - {args.model}:
            out.append(f"served model: {cell} was served {sorted(served - {args.model})}")
        times = str(((r.get("verdict") or {}).get("details") or {}).get("check_times") or "")
        lap = BUILD_LAP.search(times)
        if lap and float(lap.group(1)) > MAX_BUILD_LAP_S:
            out.append(f"build lap: {cell} final check built for {lap.group(1)} s")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--phase", required=True, choices=("smoke", "grid", "confirm", "heldout"))
    ap.add_argument("--model", required=True)
    ap.add_argument("--cap-usd", type=float, required=True)
    ap.add_argument("--oom-base", type=int, required=True)
    ap.add_argument("--fc-dir", type=Path, required=True)
    ap.add_argument(
        "--after",
        type=int,
        default=0,
        help="served model and build lap: skip the phase's first N records (--count-records)",
    )
    when = ap.add_mutually_exclusive_group()
    when.add_argument("--settled", action="store_true", help="no run in progress")
    when.add_argument(
        "--base-usd",
        type=float,
        default=0.0,
        help="during a run: the dangling reservations measured before it (--dangling-usd)",
    )
    args = ap.parse_args(argv)
    found = reasons(args)
    for line in found:
        print(line)
    return OBJECTION if found else 0


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--oom-now"]:
            print(oom_kills())
            sys.exit(0)
        if sys.argv[1:] == ["--dangling-usd"]:
            print(f"{dangling_usd():.6f}")
            sys.exit(0)
        if sys.argv[1:2] == ["--count-records"] and len(sys.argv) == 3 and sys.argv[2] in PHASES:
            print(len(records(sys.argv[2])))
            sys.exit(0)
        sys.exit(main())
    except Exception as exc:  # a crash, not an objection: the supervisor tells them apart
        print(f"watch.py crashed: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(CRASH)
