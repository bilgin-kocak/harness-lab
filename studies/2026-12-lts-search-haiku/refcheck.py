"""Pre-build each candidate's formal-conjectures module and check its merged LTS proof ($0).

For the candidates given, this script

1. builds each problem's module once, in batches (one ``lake build <module>...`` at a time) in the
   checker's own environment (otherwise the check would build it inside its time limit), and
   records the seconds and the disk added;
2. then checks the merged proof of each problem at the LTS pin with the adapter's own
   :class:`CheckScriptRunner` and :func:`judge`, ``--workers`` checks at a time (as in the
   study), and records the verdict, the check's seconds, its peak memory, check.sh's
   ``check times`` line and the proof's polarity.

It writes ``refcheck.json``: per problem the proof's SHA-256 and size, never its text. The
proofs come from LTS (downloaded, so untrusted): they sit in their own directory, named by git
blob id (fetch_refs.py), and reach Lean only through ``tools/check.sh``, as model output does,
in the same scrubbed environment (no keys). Run this with ``python -I``. The output is rewritten
after each step, so a stopped run resumes; a problem already checked is not checked again.

A machine fault is never turned into an exclusion. A check that ends without a verdict of LTS's
checker (no verdict, an error, a stuck check, an LTS ``fault``) is kept only as a ``faults`` entry
and runs again on the next invocation; a failed module build is built again once (a second
failure is the module's, and excludes the problem). A proof that Lean ran out of time or memory
on, or that LTS rejected, is the proof's weight: that is a result. As in the adapter's final
check (and LTS's batch checker), a rejection only because Lean was killed by a signal is checked
once more, alone.

Stops (exit 3) when the machine, not the proofs, looks wrong in this invocation: a stuck check,
more than 5% of builds failing, more than 10% of checks ending without a verdict, or less than
MIN_FREE_GB of free disk. Holds the study's ``.lock`` (the one the study commands and the
sentinel take), so two timing-sensitive runs never overlap.

Usage::

    python -I refcheck.py --proofs <dir of <blob id>.lean> [--candidates candidates.json]
        [--timeout 300] [--memory-mb 5000] [--workers 2]
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from harnesslab.domains.lean.toolchain import find_lake
from harnesslab.domains.lean_lts.checker import CheckScriptRunner, check_environment
from harnesslab.domains.lean_lts.verifier import judge, lean_was_killed
from harnesslab.domains.lean_lts.workspace import (
    default_fc_dir,
    default_lts_root,
    inspect_workspace,
    sha256_file,
)

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "snapshot.json"
REFS = HERE / "refs.json"
OUT = HERE / "refcheck.json"
FORMAT = "harnesslab-lean-lts-refcheck/1"
BUILD_TIMEOUT_S = 1200  # check.sh's own limit for building the imported module
MIN_FREE_GB = 2.0  # each built module adds about 7 MB
MAX_BUILD_FAIL = 0.05
MAX_NO_VERDICT = 0.10
BUILD_BATCH = 24
LINE_COMMENT = re.compile(r"--[^\n]*")
BLOCK_COMMENT = re.compile(r"/-.*?-/", re.S)


def tree_bytes(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def free_gb(path: Path) -> float:
    return shutil.disk_usage(path).free / 2**30


def short_reference(text: str) -> bool:
    """At most 5 lines of code after the imports (comments and blank lines left out): a flag
    for statements that may be trivial or misformalized, used in a sensitivity analysis only."""
    body = BLOCK_COMMENT.sub("", text)
    lines = [LINE_COMMENT.sub("", line).strip() for line in body.splitlines()]
    code = [line for line in lines if line and not line.startswith("import ")]
    return len(code) <= 5


def build_module(module: str | list[str], *, fc_dir: Path, lake: Path) -> dict[str, Any]:
    """``lake build <module>...`` as check.sh runs it (same environment, stdin closed)."""
    modules = [module] if isinstance(module, str) else list(module)
    before = tree_bytes(fc_dir / ".lake" / "build")
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [str(lake), "build", *modules],
            cwd=fc_dir,
            env=check_environment(lake, fc_dir),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=BUILD_TIMEOUT_S,
            start_new_session=True,
        )
        rc: int | None = proc.returncode
        tail = (proc.stdout + proc.stderr)[-800:]
    except subprocess.TimeoutExpired:
        rc, tail = None, f"timed out after {BUILD_TIMEOUT_S} s"
    return {
        "ok": rc == 0,
        "returncode": rc,
        "seconds": round(time.monotonic() - start, 2),
        "disk_added_bytes": tree_bytes(fc_dir / ".lake" / "build") - before,
        "log_tail": "" if rc == 0 else tail,
    }


def lap(times: str, name: str) -> float | None:
    for part in times.replace("check times:", "").split():
        key, _, value = part.partition("=")
        if key == name:
            try:
                return float(value)
            except ValueError:
                return None
    return None


def save(out: dict[str, Any]) -> None:
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(OUT)


def machine_fault(check: dict[str, Any]) -> bool:
    """A check that ended without a verdict of LTS's checker: the machine's, not the proof's."""
    return check.get("outcome") in ("no_verdict", "error", "stuck") or (
        check.get("lts_verdict") == "fault"
    )


def environment_trouble(out: dict[str, Any], mine: set[str]) -> str:
    """Trouble among the records built or checked in this invocation (``mine``)."""
    records = [r for pid, r in out["problems"].items() if pid in mine]
    builds = [r for r in records if "build" in r]
    failed = sum(not r["build"]["ok"] for r in builds)
    if len(builds) >= 20 and failed > MAX_BUILD_FAIL * len(builds):
        return f"{failed} of {len(builds)} module builds failed"
    checks = [r["check"] for r in records if "check" in r]
    # a timeout or a memory kill is the proof's weight, not the machine's fault
    faults = sum(machine_fault(c) for c in checks)
    if len(checks) >= 20 and faults > MAX_NO_VERDICT * len(checks):
        return f"{faults} of {len(checks)} checks ended without a proper verdict"
    if any(c["outcome"] == "stuck" for c in checks):
        return "a check got stuck"
    return ""


async def check_all(
    todo: list[str],
    out: dict[str, Any],
    *,
    entries: dict[str, Any],
    refs: dict[str, Any],
    proofs: Path,
    runner: CheckScriptRunner,
    timeout_s: float,
    memory_mb: float,
    fc_dir: Path,
    mine: set[str],
) -> str:
    """Check ``todo`` with the runner's workers busy; returns why it stopped early, if it did."""
    stop = ""

    async def one(pid: str) -> None:
        nonlocal stop
        if stop:
            return
        if free_gb(fc_dir) < MIN_FREE_GB:
            stop = f"less than {MIN_FREE_GB} GB free"
            return
        raw = (proofs / f"{refs[pid]['blob']}.lean").read_bytes()
        if hashlib.sha256(raw).hexdigest() != refs[pid]["sha256"]:
            stop = f"{pid}: the proof file does not match refs.json"
            return
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            out["problems"][pid]["check"] = {"status": "unverifiable", "outcome": "not utf-8"}
            return
        run = await runner.check(pid, text, timeout_s=timeout_s)
        first = None
        if lean_was_killed(run):  # as the adapter's final check does: once more, alone
            first = run
            run = await runner.check(pid, text, timeout_s=timeout_s, exclusive=True)
        status, reason, details = judge(
            entries[pid], run, timeout_s=timeout_s, memory_cap_mb=memory_mb
        )
        mine.add(pid)
        record = out["problems"][pid]
        record["short_reference"] = short_reference(text)
        record["check"] = {
            "status": status.value,
            "reason": reason[:300],
            "outcome": run.outcome,
            "lts_verdict": details.get("lts_verdict"),
            "polarity": details.get("polarity"),
            "check_seconds": round(run.duration_s, 2),
            "wait_seconds": round(run.wait_s, 2),
            "peak_rss_mb": run.peak_rss_mb,
            "check_times": run.times,
            "build_lap_s": lap(run.times, "build"),
            "lean_lap_s": lap(run.times, "lean"),
        }
        if first is not None:
            record["check"]["solo_retry"] = {
                "first_reason": str((first.verdict or {}).get("reason"))[:300],
                "first_check_seconds": round(first.duration_s, 2),
                "first_peak_rss_mb": first.peak_rss_mb,
            }
        save(out)
        c = record["check"]
        print(
            f"check\t{pid}\t{c['status']}\t{c['check_seconds']}s\t{c['peak_rss_mb']}MB"
            f"\tbuild lap {c['build_lap_s']}",
            flush=True,
        )
        trouble = environment_trouble(out, mine)
        if trouble:
            stop = trouble

    # at most ``workers`` checks run at once (the runner's slots); a few more wait in line
    pending: set[asyncio.Task[None]] = set()
    for pid in todo:
        while len(pending) >= 2 * runner.workers:
            _done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        if stop:
            break
        pending.add(asyncio.ensure_future(one(pid)))
    if pending:
        await asyncio.wait(pending)
    return stop


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--proofs", type=Path, required=True, help="directory of <blob id>.lean")
    ap.add_argument("--candidates", type=Path, default=HERE / "candidates.json")
    ap.add_argument(
        "--lts-root",
        type=Path,
        default=Path(os.environ.get("HARNESSLAB_LTS_ROOT") or default_lts_root()),
    )
    ap.add_argument(
        "--fc-dir", type=Path, default=Path(os.environ.get("HARNESSLAB_LTS_FC") or default_fc_dir())
    )
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--memory-mb", type=float, default=5000.0)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args(argv)

    info = inspect_workspace(args.lts_root, args.fc_dir)
    if not info.ok:
        print("workspace not as pinned:", *info.problems, sep="\n  ", file=sys.stderr)
        return 2
    lock = (HERE / ".lock").open("a+")  # the study store's lock: no study command runs meanwhile
    try:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("the study is locked (a study command, sentinel or refcheck runs)", file=sys.stderr)
        return 2
    lake = find_lake(None)
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    entries = {p["id"]: p for p in snapshot["problems"]}
    refs = json.loads(REFS.read_text(encoding="utf-8"))["proofs"]
    candidates = json.loads(args.candidates.read_text(encoding="utf-8"))
    limits = {"timeout_s": args.timeout, "memory_cap_mb": args.memory_mb, "workers": args.workers}
    if OUT.exists():
        out = json.loads(OUT.read_text(encoding="utf-8"))
        if out["limits"] != limits or out["snapshot_sha256"] != sha256_file(SNAPSHOT):
            print("refcheck.json was made with other limits or another snapshot", file=sys.stderr)
            return 2
    else:
        out = {
            "format": FORMAT,
            "snapshot_sha256": sha256_file(SNAPSHOT),
            "refs_sha256": sha256_file(REFS),
            "lts_commit": snapshot["lts_commit"],
            "fc_commit": snapshot["fc_commit"],
            "limits": limits,
            "problems": {},
        }

    # Machine faults of earlier invocations run again: their checks become ``faults`` entries,
    # a first failed build becomes a ``build_failures`` entry (a second failure stands).
    for record in out["problems"].values():
        if "check" in record and machine_fault(record["check"]):
            record.setdefault("faults", []).append(record.pop("check"))
        build = record.get("build")
        if build is not None and not build["ok"] and not record.get("build_failures"):
            record["build_failures"] = [record.pop("build")]
    mine: set[str] = set()

    # 1. builds, one at a time, before any check runs
    # Lake's start-up takes about 9 s a call, so modules are built in batches of BUILD_BATCH
    # (one `lake build m1 m2 ...`); a batch that fails is built again one module at a time, so a
    # failure is pinned on its module. A module built alone records its own seconds and disk.
    todo = [pid for pid in candidates if "build" not in out["problems"].get(pid, {})]
    for start in range(0, len(todo), BUILD_BATCH):
        if free_gb(args.fc_dir) < MIN_FREE_GB:
            print(f"stopped: less than {MIN_FREE_GB} GB free", file=sys.stderr)
            save(out)
            return 3
        batch = todo[start : start + BUILD_BATCH]
        modules = list(dict.fromkeys(entries[pid]["module"] for pid in batch))
        together = build_module(modules, fc_dir=args.fc_dir, lake=lake)
        for pid in batch:
            mine.add(pid)
            entry = entries[pid]
            record = out["problems"].setdefault(pid, {})
            record.update(
                module=entry["module"],
                file=entry["file"],
                proof_blob=refs[pid]["blob"],
                proof_sha256=refs[pid]["sha256"],
                proof_bytes=refs[pid]["bytes"],
            )
            if together["ok"]:
                record["build"] = {
                    "ok": True,
                    "returncode": 0,
                    "batch_size": len(modules),
                    "batch_seconds": together["seconds"],
                    "batch_disk_added_bytes": together["disk_added_bytes"],
                }
            else:
                record["build"] = build_module(entry["module"], fc_dir=args.fc_dir, lake=lake)
            b = record["build"]
            print(f"build\t{pid}\t{'ok' if b['ok'] else 'FAILED'}", flush=True)
        save(out)
        print(
            f"batch of {len(modules)}: {'ok' if together['ok'] else 'failed, built one by one'} "
            f"in {together['seconds']} s, {together['disk_added_bytes'] / 2**20:.1f} MB",
            flush=True,
        )
        trouble = environment_trouble(out, mine)
        if trouble:
            print(f"stopped: {trouble}", file=sys.stderr)
            return 3

    # 2. reference checks, the runner's workers busy
    todo = [
        pid
        for pid in candidates
        if out["problems"][pid]["build"]["ok"] and "check" not in out["problems"][pid]
    ]
    runner = CheckScriptRunner(
        args.lts_root, args.fc_dir, lake=lake, workers=args.workers, memory_cap_mb=args.memory_mb
    )
    stop = asyncio.run(
        check_all(
            todo,
            out,
            entries=entries,
            refs=refs,
            proofs=args.proofs,
            runner=runner,
            timeout_s=args.timeout,
            memory_mb=args.memory_mb,
            fc_dir=args.fc_dir,
            mine=mine,
        )
    )
    save(out)
    if stop:
        print(f"stopped: {stop}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
