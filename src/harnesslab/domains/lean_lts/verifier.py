"""The verdict: Left to Solve's own, read back and cross-checked against the frozen task.

A file passes only if ``tools/check.sh`` (run by :mod:`.checker`) wrote ``verdict: accepted``. Its
reason then says the kernel accepted the file and that the axioms are within ``propext``,
``Classical.choice`` and ``Quot.sound``; the statement guard has confirmed that the theorem has
exactly the catalogued type; lint has refused everything that could run code while the file
compiles. That is the verdict a pull request to LTS would get from the same checker at the same
commit.

The second check is ours: an accepted verdict must be about this task. Lint's view of the file
(problem id, kind of file, declaration, imported module, theorem and polarity) must match the
frozen task entry, and a value problem (``skipAxiomsOf``, which needs a person to judge the
answer) is never a pass here. A mismatch means the check was not the one we asked for, so the
attempt is unverifiable, not failed.

Mapping:

=====================  ==============  =====================================================
check.sh / limits      status          reason
=====================  ==============  =====================================================
accepted + consistent  PASS            the checker's reason; ``polarity`` proof or disproof
rejected               FAIL            the checker's reason (lint, compile error, axioms...)
rejected, Lean killed  UNVERIFIABLE    ``does not compile (exit N: killed)``: a signal (the
                                       kernel's out-of-memory killer...), not the file; LTS
                                       checks such files again, alone (``verify`` does too)
fault                  UNVERIFIABLE    infrastructure (could not build, out of memory...)
killed: time limit     UNVERIFIABLE    the outer limit, above check.sh's own 20 + 30 minutes
killed: memory cap     UNVERIFIABLE    over the cap set for this machine
no verdict / error     UNVERIFIABLE    check.sh wrote nothing, or could not start
stuck                  UNVERIFIABLE    a process of the check could not be killed
=====================  ==============  =====================================================

LTS's own limits stay LTS's verdicts: ``timeout: over 30 minutes`` (Lean's run inside check.sh)
is a rejection there, so it is a FAIL here.
"""

from __future__ import annotations

import re
from typing import Any

from harnesslab.study.contract import VerdictStatus

from . import prompts
from .checker import CheckRun
from .workspace import LTS_COMMIT

CHECKER = f"lefttosolve tools/check.sh @ {LTS_COMMIT[:12]}"
ACCEPTED_REASON = "kernel accepted; axioms within propext, Classical.choice, Quot.sound"
LOG_TAIL_CHARS = 4000
# check.sh's reason when Lean died from a signal; LTS does not charge it to the file
KILLED_REASON = re.compile(r"does not compile \(exit \d+: killed\)")


def lean_was_killed(run: CheckRun) -> bool:
    """Whether check.sh rejected the file only because Lean was killed by a signal."""
    verdict = run.verdict or {}
    return (
        run.outcome == "verdict"
        and verdict.get("verdict") == "rejected"
        and KILLED_REASON.fullmatch(str(verdict.get("reason", ""))) is not None
    )


def consistency_problems(entry: dict[str, Any], verdict: dict[str, Any]) -> list[str]:
    """Where an accepted verdict disagrees with the frozen task entry (empty when it agrees)."""
    problems: list[str] = []
    expected = {
        "problem": entry["id"],
        "type": "proof",
        "decl": entry["decl"],
        "imports": entry["module"],
        "target": f"type_of% @{entry['decl']}",
        "ok": True,
    }
    for key, want in expected.items():
        if verdict.get(key) != want:
            problems.append(f"{key} is {verdict.get(key)!r}, expected {want!r}")
    theorem, polarity = verdict.get("theorem"), verdict.get("polarity")
    if (theorem, polarity) not in (("OMA.solution", "proof"), ("OMA.disproof", "disproof")):
        problems.append(f"theorem {theorem!r} with polarity {polarity!r}")
    if verdict.get("skipAxiomsOf"):
        problems.append("a value problem (its answer needs a person's review)")
    if verdict.get("errors"):
        problems.append(f"lint errors {verdict.get('errors')!r}")
    if verdict.get("reason") != ACCEPTED_REASON:
        problems.append(f"reason {verdict.get('reason')!r}")
    return problems


def judge(
    entry: dict[str, Any], run: CheckRun, *, timeout_s: float, memory_cap_mb: float | None
) -> tuple[VerdictStatus, str, dict[str, Any]]:
    """``(status, reason, details)`` for one check of a file against one task entry."""
    details: dict[str, Any] = {
        "outcome": run.outcome,
        "returncode": run.returncode,
        "check_seconds": round(run.duration_s, 3),
        "wait_seconds": round(run.wait_s, 3),
        "peak_rss_mb": run.peak_rss_mb,
        "check_times": run.times,
    }
    if run.outcome == "timeout":
        return (
            VerdictStatus.UNVERIFIABLE,
            f"the check did not finish within {timeout_s:g} s",
            details,
        )
    if run.outcome == "memory":
        return (
            VerdictStatus.UNVERIFIABLE,
            f"the check went over the memory cap of {memory_cap_mb:g} MB",
            details,
        )
    if run.outcome == "error":
        return VerdictStatus.UNVERIFIABLE, f"the check could not start: {run.error}", details
    if run.outcome == "stuck":
        return (
            VerdictStatus.UNVERIFIABLE,
            "a process of the check survived every kill",
            details,
        )
    verdict = run.verdict
    if run.outcome != "verdict" or verdict is None:
        details["stderr_tail"] = run.stderr_tail[-1000:]
        return (
            VerdictStatus.UNVERIFIABLE,
            f"check.sh wrote no verdict (exit {run.returncode})",
            details,
        )
    value = verdict.get("verdict")
    reason = str(verdict.get("reason", ""))
    details["lts_verdict"] = value
    details["lts_reason"] = reason[:2000]
    details["log_tail"] = str(verdict.get("log", ""))[-LOG_TAIL_CHARS:]
    for key in ("theorem", "polarity", "kind", "decl", "imports"):
        if key in verdict:
            details[key] = verdict[key]
    if value == "rejected":
        if lean_was_killed(run):
            return (
                VerdictStatus.UNVERIFIABLE,
                f"Lean was killed, not judged: {reason}",
                details,
            )
        return VerdictStatus.FAIL, reason or "rejected", details
    if value == "fault":
        return VerdictStatus.UNVERIFIABLE, f"LTS checker fault: {reason}", details
    if value != "accepted":
        return VerdictStatus.UNVERIFIABLE, f"unknown verdict {value!r}", details
    problems = consistency_problems(entry, verdict)
    details["consistency"] = problems or "ok"
    if problems:
        return (
            VerdictStatus.UNVERIFIABLE,
            "accepted, but not as this task: " + "; ".join(problems),
            details,
        )
    return VerdictStatus.PASS, reason, details


def feedback_text(entry: dict[str, Any], run: CheckRun) -> str:
    """What the prover is shown after a failed in-loop check: the checker's reason and the end
    of its log, as a contributor would read them (texts in :mod:`.prompts`)."""
    status, reason, details = judge(entry, run, timeout_s=0, memory_cap_mb=None)
    if run.outcome == "timeout":
        reason = prompts.FEEDBACK_TIMEOUT
    elif run.outcome == "memory":
        reason = prompts.FEEDBACK_MEMORY
    text = prompts.FEEDBACK.format(
        verdict=details.get("lts_verdict") or status.value, reason=reason
    )
    log = str(details.get("log_tail") or "").strip()
    if log:
        text += prompts.FEEDBACK_LOG.format(log=log[-prompts.FEEDBACK_LOG_CHARS :])
    return text
