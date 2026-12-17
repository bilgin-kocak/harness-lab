"""Runs Left to Solve's own checker, ``tools/check.sh``, on one file, the way its CI does.

Each check gets a fresh directory that looks like an LTS checkout: ``tools/`` and ``data/`` are
symbolic links to the pinned checkout and ``proofs/<id>.lean`` holds the file to check, so two
checks never share a submission path. ``check.sh`` then lints the file (``tools/lint.py``),
builds the imported formal-conjectures module, compiles the file with the statement guard and a
secret marker before ``#print axioms``, and writes its verdict JSON. Nothing in that sequence is
reimplemented here.

What this module adds is resource control, which ``check.sh`` leaves to the machine it runs on:

* a wall-clock limit on the whole check (``check.sh`` itself allows 20 minutes for the build and
  30 for the file);
* a memory cap: the anonymous resident memory of every process in the check's session is summed
  every half second, and the whole session is killed when it exceeds the cap (LTS checks run on GitHub
  runners; here several attempts share one machine);
* at most ``workers`` checks at a time for the whole adapter;
* a scrubbed environment: ``PATH`` and the few variables Lean, Lake and git need, plus
  ``OMA_FC``. No API keys, tokens or proxy settings reach a process that compiles model output.

A check killed by either limit has no verdict; :mod:`.verifier` decides what that means.
:class:`FakeCheckRunner` returns scripted verdicts for tests.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import signal
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

# What lint.py accepts in a file name (letters, digits, _ . ' -), without the quote: the id is
# also part of a path that check.sh passes around.
PROBLEM_ID = re.compile(r"[A-Za-z0-9_.\-]+")
# check.sh writes the checkout's path into a Python one-liner; keep it to safe characters.
_SAFE_PATH = re.compile(r"[A-Za-z0-9_./\-]+")
_ENV_KEEP = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "ELAN_HOME")
POLL_S = 0.5


@dataclass
class CheckRun:
    """One run of ``tools/check.sh``.

    ``outcome``: ``verdict`` (check.sh wrote a verdict), ``timeout`` or ``memory`` (killed by a
    limit here), ``no_verdict`` (it exited without one), ``error`` (it could not start).
    """

    outcome: str
    verdict: dict[str, Any] | None = None
    returncode: int | None = None
    duration_s: float = 0.0
    wait_s: float = 0.0
    peak_rss_mb: float | None = None  # None: not measured (no /proc)
    stderr_tail: str = ""
    times: str = ""  # check.sh's own "check times: ..." line
    error: str = ""


class CheckRunner(Protocol):
    """Checks one file as ``proofs/<problem_id>.lean``."""

    async def check(self, problem_id: str, text: str, *, timeout_s: float) -> CheckRun: ...


def _kill_session(pid: int) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pid, signal.SIGKILL)


def session_rss_bytes(sid: int) -> int | None:
    """Anonymous resident memory (``RssAnon + RssShmem``) of every process in session ``sid``;
    ``None`` without ``/proc``.

    File-backed pages are left out: Lean maps Mathlib's ``.olean`` files, and each process that
    maps them would count those shared, reclaimable pages again (a plain RSS sum read 8 GB for a
    check whose processes held far less of their own).
    """
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    total = 0
    for entry in os.scandir(proc):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/stat", "rb") as handle:
                stat = handle.read()
            fields = stat[stat.rfind(b")") + 2 :].split()
            # after the command name: state ppid pgrp session ... (session is field 6)
            if len(fields) < 4 or int(fields[3]) != sid:
                continue
            with open(f"/proc/{entry.name}/status", "rb") as handle:
                status = handle.read()
        except (OSError, ValueError):
            continue
        for line in status.split(b"\n"):
            if line.startswith((b"RssAnon:", b"RssShmem:")):
                total += int(line.split()[1]) * 1024
    return total


def check_environment(lake: Path, fc_dir: Path) -> dict[str, str]:
    env = {name: os.environ[name] for name in _ENV_KEEP if name in os.environ}
    env["PATH"] = os.pathsep.join([str(lake.parent), os.environ.get("PATH", "/usr/bin:/bin")])
    env["OMA_FC"] = str(fc_dir)
    return env


async def run_check_process(
    cmd: Sequence[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout_s: float,
    memory_cap_mb: float | None,
) -> tuple[str, int | None, str, float | None, float]:
    """Run ``cmd`` in its own session under both limits.

    Returns ``(how, returncode, stderr, peak_rss_mb, seconds)`` with ``how`` one of ``exited``,
    ``timeout`` and ``memory``. The whole session is killed on a limit or on cancellation.
    """
    start = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd),
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    peak: float | None = None
    capped = False

    async def watch() -> None:
        nonlocal peak, capped
        while True:
            rss = session_rss_bytes(proc.pid)
            if rss is None:
                return
            mb = rss / 2**20
            peak = mb if peak is None else max(peak, mb)
            if memory_cap_mb is not None and mb > memory_cap_mb:
                capped = True
                _kill_session(proc.pid)
                return
            await asyncio.sleep(POLL_S)

    watcher = asyncio.ensure_future(watch())
    how = "exited"
    try:
        _out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except TimeoutError:
        how = "timeout"
        _kill_session(proc.pid)
        err = b""
        with contextlib.suppress(Exception):
            await proc.wait()
    except BaseException:
        _kill_session(proc.pid)
        raise
    finally:
        watcher.cancel()
        with contextlib.suppress(BaseException):
            await watcher
    # a session member left behind (check.sh exited, a child did not) goes too
    _kill_session(proc.pid)
    if capped:
        how = "memory"
    stderr = err.decode("utf-8", errors="replace")
    return how, proc.returncode, stderr, peak, time.monotonic() - start


class CheckScriptRunner:
    """Runs the pinned ``tools/check.sh`` against the pinned formal-conjectures project."""

    def __init__(
        self,
        lts_root: Path,
        fc_dir: Path,
        *,
        lake: Path,
        workers: int,
        memory_cap_mb: float | None,
        tmp_root: Path | None = None,
    ) -> None:
        if workers < 1:
            raise ValueError("lean_workers must be at least 1")
        self.lts_root = lts_root.resolve()
        self.fc_dir = fc_dir.resolve()
        self.lake = lake
        self.workers = workers
        self.memory_cap_mb = memory_cap_mb
        self.tmp_root = tmp_root
        self._env = check_environment(lake, self.fc_dir)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._slots: asyncio.Semaphore | None = None

    def _semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        if self._slots is None or self._loop is not loop:
            self._loop, self._slots = loop, asyncio.Semaphore(self.workers)
        return self._slots

    async def check(self, problem_id: str, text: str, *, timeout_s: float) -> CheckRun:
        if not PROBLEM_ID.fullmatch(problem_id):
            return CheckRun(outcome="error", error=f"unsafe problem id {problem_id!r}")
        slots = self._semaphore()
        queued = time.monotonic()
        async with slots:
            wait_s = time.monotonic() - queued
            tmp = Path(tempfile.mkdtemp(prefix="harnesslab-lts-", dir=self.tmp_root))
            try:
                if not _SAFE_PATH.fullmatch(str(tmp)):
                    return CheckRun(outcome="error", wait_s=wait_s, error=f"unsafe path {tmp}")
                for name in ("tools", "data"):
                    (tmp / name).symlink_to(self.lts_root / name, target_is_directory=True)
                (tmp / "proofs").mkdir()
                (tmp / "proofs" / f"{problem_id}.lean").write_bytes(text.encode("utf-8"))
                verdict_path = tmp / "verdict.json"
                cmd = [
                    "bash",
                    str(tmp / "tools" / "check.sh"),
                    f"proofs/{problem_id}.lean",
                    str(verdict_path),
                ]
                try:
                    how, rc, stderr, peak, seconds = await run_check_process(
                        cmd,
                        cwd=tmp,
                        env=self._env,
                        timeout_s=timeout_s,
                        memory_cap_mb=self.memory_cap_mb,
                    )
                except OSError as exc:
                    return CheckRun(outcome="error", wait_s=wait_s, error=str(exc))
                verdict = _read_verdict(verdict_path) if how == "exited" else None
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        if how != "exited":
            outcome = how
        elif verdict is None:
            outcome = "no_verdict"
        else:
            outcome = "verdict"
        if outcome != "verdict":
            self._cleanup_after(stderr)
        return CheckRun(
            outcome=outcome,
            verdict=verdict,
            returncode=rc,
            duration_s=seconds,
            wait_s=wait_s,
            peak_rss_mb=None if peak is None else round(peak, 1),
            stderr_tail=stderr[-2000:],
            times=_times_line(stderr),
        )

    def _cleanup_after(self, stderr: str) -> None:
        """Remove what a killed check.sh left in formal-conjectures. Its files carry its pid
        (``$$``); a file whose process no longer runs belongs to no running check."""
        for path in self.fc_dir.glob("OMASubmission_*"):
            match = re.fullmatch(r"OMASubmission_(\d+)(\.lean|\.lean\.lines|\.stderr)", path.name)
            if match and not Path(f"/proc/{match.group(1)}").exists():
                with contextlib.suppress(OSError):
                    path.unlink()


def _read_verdict(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _times_line(stderr: str) -> str:
    lines = [line for line in stderr.splitlines() if line.startswith("check times:")]
    return lines[-1][:300] if lines else ""


# --------------------------------------------------------------------------- fakes for tests

FakeCheck = CheckRun | dict[str, Any] | Callable[[str, str], CheckRun | dict[str, Any]]


class FakeCheckRunner:
    """Answers checks from a script, in order, and records every request.

    An item is a :class:`CheckRun`, a verdict dict (wrapped as ``outcome="verdict"``), or a
    function of ``(problem_id, text)`` returning either. With ``default`` set, an empty script
    keeps answering with it.
    """

    def __init__(self, script: Sequence[FakeCheck] = (), *, default: FakeCheck | None = None):
        self._script = list(script)
        self.default = default
        self.requests: list[dict[str, Any]] = []

    async def check(self, problem_id: str, text: str, *, timeout_s: float) -> CheckRun:
        self.requests.append({"problem_id": problem_id, "text": text, "timeout_s": timeout_s})
        if self._script:
            item = self._script.pop(0)
        elif self.default is not None:
            item = self.default
        else:
            raise AssertionError("FakeCheckRunner: no scripted check left")
        if callable(item):
            item = item(problem_id, text)
        if isinstance(item, dict):
            return CheckRun(outcome="verdict", verdict=dict(item), returncode=0, duration_s=1.0)
        return item


def lts_verdict(
    entry: dict[str, Any],
    verdict: str,
    reason: str,
    *,
    polarity: str = "proof",
    log: str = "",
    errors: Sequence[str] = (),
) -> dict[str, Any]:
    """A verdict dict shaped like the one check.sh writes for a catalogue problem (tests)."""
    theorem = "OMA.disproof" if polarity == "disproof" else "OMA.solution"
    return {
        "file": f"proofs/{entry['id']}.lean",
        "type": "proof",
        "problem": entry["id"],
        "ok": not errors,
        "kind": entry.get("kind", "open"),
        "polarity": polarity,
        "theorem": theorem,
        "imports": entry["module"],
        "errors": list(errors),
        "target": f"type_of% @{entry['decl']}",
        "decl": entry["decl"],
        "verdict": verdict,
        "reason": reason,
        "log": log,
    }


__all__ = [
    "CheckRun",
    "CheckRunner",
    "CheckScriptRunner",
    "FakeCheckRunner",
    "check_environment",
    "lts_verdict",
    "run_check_process",
    "session_rss_bytes",
]
