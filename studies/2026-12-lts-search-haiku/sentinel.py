"""The sentinel: is the checker still the one the reference checks measured? ($0)

Run before every paid phase, after it, and on every resume (RUNBOOK.md). Two checks:

1. ``lake build --no-build`` over every study module (dev, held-out and the self-check controls'
   modules) must succeed: no module would be rebuilt inside a check's time limit.
2. The merged LTS proofs of SENTINEL_N dev problems (the first in split order) are checked again
   with the adapter's own runner at the reference-check limits, two at a time. Each must pass
   again, in at most twice its refcheck.json time plus SLACK_S. A faster check is fine: it must
   still pass LTS's checker, and the reference times were taken on a loaded machine.

   First, the first WARMUP of them are checked once, untimed (they must pass): after a quiet
   spell the file cache has dropped Mathlib's .olean files, and the first checks then read them
   from disk (seen on 2026-12-17: the first two checks took 3.5 times their reference time, and
   the same checks a minute later 1.1 to 1.3 times). A paid run starts right after the sentinel,
   with the cache warm.

Exit 0 when both hold, 1 otherwise; 2 if the study's ``.lock`` is held (a study command or a
reference check runs, and its checks would distort these timings). Writes nothing but
``sentinel_log.txt`` (one line a run).

Usage::

    python -I sentinel.py --proofs <dir of <blob id>.lean>
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from harnesslab.domains.lean.toolchain import find_lake
from harnesslab.domains.lean_lts.checker import CheckScriptRunner, check_environment
from harnesslab.domains.lean_lts.verifier import judge
from harnesslab.domains.lean_lts.workspace import (
    CONTROL_PROOFS,
    default_fc_dir,
    default_lts_root,
    inspect_workspace,
)

HERE = Path(__file__).resolve().parent
SENTINEL_N = 10
WARMUP = 2
HIGH, SLACK_S = 2.0, 10.0


async def recheck(ids, entries, refs, proofs, runner, timeout_s, memory_mb):
    async def one(pid):
        text = (proofs / f"{refs[pid]['blob']}.lean").read_text(encoding="utf-8")
        run = await runner.check(pid, text, timeout_s=timeout_s)
        status, reason, _ = judge(entries[pid], run, timeout_s=timeout_s, memory_cap_mb=memory_mb)
        return pid, status.value, round(run.duration_s, 2), reason[:200]

    return await asyncio.gather(*(one(pid) for pid in ids))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--proofs", type=Path, required=True)
    ap.add_argument(
        "--lts-root",
        type=Path,
        default=Path(os.environ.get("HARNESSLAB_LTS_ROOT") or default_lts_root()),
    )
    ap.add_argument(
        "--fc-dir", type=Path, default=Path(os.environ.get("HARNESSLAB_LTS_FC") or default_fc_dir())
    )
    args = ap.parse_args(argv)
    lock = (HERE / ".lock").open("a+")  # the study store's lock, also held by refcheck.py
    try:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"{HERE / '.lock'} is held: a study command or reference check runs", file=sys.stderr)
        return 2
    problems: list[str] = []
    info = inspect_workspace(args.lts_root, args.fc_dir)
    if not info.ok:
        problems += [f"workspace: {p}" for p in info.problems]
    snapshot = json.loads((HERE / "snapshot.json").read_text(encoding="utf-8"))
    entries = {p["id"]: p for p in snapshot["problems"]}
    split = json.loads((HERE / "split.json").read_text(encoding="utf-8"))
    refcheck = json.loads((HERE / "refcheck.json").read_text(encoding="utf-8"))
    refs = json.loads((HERE / "refs.json").read_text(encoding="utf-8"))["proofs"]
    lake = find_lake(None)

    ids = [e["id"] for e in split["dev"] + split["held_out"]] + list(CONTROL_PROOFS)
    modules = sorted({entries[i]["module"] for i in ids})
    start = time.monotonic()
    proc = subprocess.run(
        [str(lake), "build", "--no-build", *modules],
        cwd=args.fc_dir,
        env=check_environment(lake, args.fc_dir),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=1200,
        start_new_session=True,
    )
    no_build = {
        "modules": len(modules),
        "returncode": proc.returncode,
        "seconds": round(time.monotonic() - start, 1),
    }
    if proc.returncode != 0:
        problems.append(f"lake build --no-build failed: {(proc.stdout + proc.stderr)[-500:]}")

    limits = refcheck["limits"]
    runner = CheckScriptRunner(
        args.lts_root,
        args.fc_dir,
        lake=lake,
        workers=int(limits["workers"]),
        memory_cap_mb=float(limits["memory_cap_mb"]),
    )
    sample = [e["id"] for e in split["dev"]][:SENTINEL_N]
    warm = asyncio.run(
        recheck(
            sample[:WARMUP],
            entries,
            refs,
            args.proofs,
            runner,
            float(limits["timeout_s"]),
            float(limits["memory_cap_mb"]),
        )
    )
    warmup = [{"id": pid, "status": status, "seconds": seconds} for pid, status, seconds, _ in warm]
    problems += [f"warm-up {w['id']}: {w['status']}" for w in warmup if w["status"] != "pass"]
    rows = asyncio.run(
        recheck(
            sample,
            entries,
            refs,
            args.proofs,
            runner,
            float(limits["timeout_s"]),
            float(limits["memory_cap_mb"]),
        )
    )
    checks = []
    for pid, status, seconds, reason in rows:
        then = float(refcheck["problems"][pid]["check"]["check_seconds"])
        ratio = seconds / then if then else None
        ok = status == "pass" and seconds <= HIGH * then + SLACK_S
        checks.append({"id": pid, "status": status, "seconds": seconds, "refcheck_seconds": then,
                       "ratio": round(ratio, 2) if ratio else None, "ok": ok})  # fmt: skip
        if not ok:
            problems.append(f"{pid}: {status} in {seconds} s (refcheck {then} s): {reason}")
    entry = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ok": not problems,
        "no_build": no_build,
        "warmup": warmup,
        "rechecks": checks,
        "problems": problems,
    }
    with (HERE / "sentinel_log.txt").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    for c in checks:
        print(f"{'ok ' if c['ok'] else 'BAD'} {c['id']}: {c['status']} {c['seconds']} s "
              f"(refcheck {c['refcheck_seconds']} s, x{c['ratio']})")  # fmt: skip
    print(f"lake build --no-build over {len(modules)} modules: rc {proc.returncode}")
    print("SENTINEL OK" if not problems else "SENTINEL FAILED:\n  " + "\n  ".join(problems))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
