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
* killing means every process of the session, not one process group: check.sh starts Lake and
  Lean under GNU ``timeout``, which puts them in process groups of their own. A check returns
  only once its session is empty, so a killed check leaves no compiler running. If a process
  survives 30 seconds of kills, the check is ``stuck`` and the runner is marked broken (the
  adapter then stops the study);
* at most ``workers`` checks at a time for the whole adapter, and an ``exclusive`` check that
  runs alone (LTS checks a file whose Lean was killed again, alone);
* a scrubbed environment: ``PATH`` and the few variables Lean, Lake and git need, plus
  ``OMA_FC``. No API keys, tokens or proxy settings reach a process that compiles model output.

A check killed by either limit has no verdict; :mod:`.verifier` decides what that means.
:class:`FakeCheckRunner` returns scripted verdicts for tests. The runner needs Linux (``/proc``).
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
REAP_S = 30.0  # how long to keep killing a session until it is empty


@dataclass
class CheckRun:
    """One run of ``tools/check.sh``.

    ``outcome``: ``verdict`` (check.sh wrote a verdict), ``timeout`` or ``memory`` (killed by a
    limit here), ``no_verdict`` (it exited without one), ``error`` (it could not start), ``stuck``
    (a process of its session survived every kill).
    """

    outcome: str
    verdict: dict[str, Any] | None = None
    returncode: int | None = None
    duration_s: float = 0.0
    wait_s: float = 0.0
    peak_rss_mb: float | None = None  # None: not measured
    stderr_tail: str = ""
    times: str = ""  # check.sh's own "check times: ..." line
    error: str = ""


class CheckRunner(Protocol):
    """Checks one file as ``proofs/<problem_id>.lean``."""

    async def check(
        self, problem_id: str, text: str, *, timeout_s: float, exclusive: bool = False
    ) -> CheckRun: ...


def _session_of(pid_dir: str) -> tuple[int, bytes] | None:
    """``(session id, state)`` of one ``/proc`` entry, or ``None`` if it is gone or unreadable."""
    try:
        with open(f"/proc/{pid_dir}/stat", "rb") as handle:
            stat = handle.read()
    except OSError:
        return None
    # after the command name, which may hold spaces and ')': state ppid pgrp session ...
    fields = stat[stat.rfind(b")") + 2 :].split()
    try:
        return int(fields[3]), fields[0]
    except (IndexError, ValueError):
        return None


STDERR_KEEP = 4 * 2**20  # the end of check.sh's stderr that is read back


def session_pids(sid: int) -> list[int]:
    """The live processes of session ``sid`` (zombies hold no memory and are left out)."""
    pids = []
    for entry in os.scandir("/proc"):
        if entry.name.isdigit():
            found = _session_of(entry.name)
            if found is not None and found[0] == sid and found[1] not in (b"Z", b"X"):
                pids.append(int(entry.name))
    return pids


def _kill_session(sid: int) -> None:
    """SIGKILL every process of session ``sid``, whatever its process group."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(sid, signal.SIGKILL)
    for pid in session_pids(sid):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, signal.SIGKILL)


async def reap_session(sid: int, *, within_s: float = REAP_S) -> bool:
    """Kill session ``sid`` until no live process is left; ``False`` if some survived
    ``within_s`` seconds. The session id stays reserved while any member lives, so it cannot
    name another session meanwhile."""
    deadline = time.monotonic() + within_s
    while True:
        _kill_session(sid)
        if not session_pids(sid):
            return True
        if time.monotonic() > deadline:
            return False
        await asyncio.sleep(0.05)


def session_rss_bytes(sid: int) -> int | None:
    """Anonymous resident memory (``RssAnon + RssShmem``) of every process in session ``sid``;
    ``None`` without ``/proc``.

    File-backed pages are left out: Lean maps Mathlib's ``.olean`` files, and each process that
    maps them would count those shared, reclaimable pages again (a plain RSS sum read 8 GB for a
    check whose processes held far less of their own).
    """
    if not Path("/proc").is_dir():
        return None
    total = 0
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        found = _session_of(entry.name)
        if found is None or found[0] != sid:
            continue
        try:
            with open(f"/proc/{entry.name}/status", "rb") as handle:
                status = handle.read()
        except OSError:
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
    ``timeout`` and ``memory``, prefixed ``stuck:`` when a process of the session survived
    ``REAP_S`` seconds of kills. The whole session is killed on a limit, on cancellation and
    after a normal exit, and the call returns once it is empty (or stuck).
    """
    start = time.monotonic()
    # Output goes to a file, not a pipe: asyncio's wait() returns only once every pipe is closed,
    # so a process that survives the kills and still holds one would keep this call from returning.
    with tempfile.TemporaryFile() as errors:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(cwd),
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=errors,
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
            await asyncio.wait_for(proc.wait(), timeout=timeout_s)
        except TimeoutError:
            how = "timeout"
            _kill_session(proc.pid)
        except BaseException:
            _kill_session(proc.pid)
            with contextlib.suppress(BaseException):
                await asyncio.shield(reap_session(proc.pid, within_s=REAP_S))
            raise
        finally:
            watcher.cancel()
            with contextlib.suppress(BaseException):
                await watcher
        # a session member left behind (check.sh exited, a child did not) goes too
        emptied = await reap_session(proc.pid, within_s=REAP_S)
        if proc.returncode is None:  # killed above: collect its status, if it died
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(proc.wait(), timeout=REAP_S)
        size = errors.seek(0, os.SEEK_END)
        errors.seek(max(0, size - STDERR_KEEP))
        err = errors.read()
    if capped:
        how = "memory"
    if not emptied:
        how = f"stuck:{how}"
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
        if not Path("/proc/self/stat").exists():
            raise RuntimeError(
                "the LTS checker runner needs Linux: its memory cap and its kills read /proc"
            )
        self.lts_root = lts_root.resolve()
        self.fc_dir = fc_dir.resolve()
        self.lake = lake
        self.workers = workers
        self.memory_cap_mb = memory_cap_mb
        self.tmp_root = tmp_root
        self._env = check_environment(lake, self.fc_dir)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._changed: asyncio.Condition | None = None
        self._exclusive_waiting = 0
        self.broken: str | None = None  # set when a check got stuck
        self.running = 0  # checks running now (tests read it)
        self.max_running = 0
        self._alone = False  # an exclusive check is running

    def _condition(self) -> asyncio.Condition:
        loop = asyncio.get_running_loop()
        if self._changed is None or self._loop is not loop:
            self._loop, self._changed = loop, asyncio.Condition()
        return self._changed

    @contextlib.asynccontextmanager
    async def _slot(self, exclusive: bool) -> Any:
        """One of the ``workers`` slots, or the whole runner for an exclusive check.

        An exclusive check waits until nothing runs and holds no slot meanwhile; while one waits,
        no new check starts, so it is not overtaken."""
        changed = self._condition()
        async with changed:
            if exclusive:
                self._exclusive_waiting += 1
                try:
                    await changed.wait_for(lambda: self.running == 0)
                finally:
                    self._exclusive_waiting -= 1
                    changed.notify_all()
                self._alone = True
            else:
                await changed.wait_for(
                    lambda: (
                        not self._alone
                        and self.running < self.workers
                        and self._exclusive_waiting == 0
                    )
                )
            self.running += 1
            self.max_running = max(self.max_running, self.running)
        try:
            yield
        finally:
            async with changed:
                self.running -= 1
                if exclusive:
                    self._alone = False
                changed.notify_all()

    async def check(
        self, problem_id: str, text: str, *, timeout_s: float, exclusive: bool = False
    ) -> CheckRun:
        if not PROBLEM_ID.fullmatch(problem_id):
            return CheckRun(outcome="error", error=f"unsafe problem id {problem_id!r}")
        queued = time.monotonic()
        async with self._slot(exclusive):
            wait_s = time.monotonic() - queued
            if self.broken:  # a check got stuck earlier: start nothing more on this machine
                return CheckRun(outcome="stuck", wait_s=wait_s, error=self.broken)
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
        error = ""
        if how.startswith("stuck:"):
            # the machine is not fit for verdicts: the adapter stops the study
            error = f"after {how[6:]}: a process of the check survived {REAP_S:g} s of kills"
            self.broken = error
            outcome = "stuck"
        elif how != "exited":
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
            error=error,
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
        self.broken: str | None = None  # set, as by the real runner, by a "stuck" outcome

    async def check(
        self, problem_id: str, text: str, *, timeout_s: float, exclusive: bool = False
    ) -> CheckRun:
        self.requests.append(
            {"problem_id": problem_id, "text": text, "timeout_s": timeout_s, "exclusive": exclusive}
        )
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
        if item.outcome == "stuck":
            self.broken = item.error or "a process of the check survived every kill"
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
