"""The system under test: an LLM prover in file mode.

It is the miniF2F prover of :mod:`harnesslab.domains.lean.prover` with three parts replaced:

* the model writes a **whole Lean file** (the last ```lean block of its reply), not a tactic
  block spliced into a fixed statement: LTS files carry their own helper lemmas;
* the in-loop check is **Left to Solve's checker** (:mod:`.checker`), and its feedback is the
  checker's reason and the end of its log;
* there are no tools (retrieval and tactic probes are not part of this version).

Everything that spends money is inherited unchanged: the per-call worst-case bound before every
call, charging the worst case for a call whose cost is unknown, the call, time and cost caps, the
served-model check (a mismatch invalidates the attempt), refusal and ``max_tokens`` counting, the
transcript. See the miniF2F prover's docstring for those rules.

One attempt is up to ``retries`` tries; a try is an optional planning call, then up to
``1 + feedback_rounds`` rounds. A round's file is checked in-loop unless it is the very last round
of the attempt; a pass ends the attempt with that file. The verifier checks the final file again.

Time spent waiting for a free checker slot (other attempts' checks) is not the attempt's: its
deadline moves by that wait, so whether an attempt is capped does not depend on the others.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from harnesslab.domains.lean.llm import LLMClient
from harnesslab.domains.lean.prover import (
    CapReached,
    Prover,
    ProverLimits,
    ProverOutcome,
    _RoundResult,
    _sha256,
    _State,
)
from harnesslab.study.contract import AttemptStatus

from . import prompts
from .checker import CheckRun, CheckRunner
from .verifier import feedback_text

_FENCE = re.compile(r"```[ \t]*lean4?[ \t]*\n(.*?)```", re.S | re.I)
MAX_FILE_CHARS = 512 * 1024  # lint's cap is 512 KiB


def extract_file(text: str) -> str | None:
    """The last ```lean block of ``text``, trimmed (``None`` if there is none or it is empty)."""
    blocks = _FENCE.findall(text.replace("\r\n", "\n"))
    if not blocks:
        return None
    body = blocks[-1].strip("\n")
    if not body.strip():
        return None
    return body + "\n"


@dataclass(frozen=True)
class FileProverConfig:
    planning: bool
    feedback_rounds: int
    retries: int

    KNOBS: ClassVar[tuple[str, ...]] = ("planning", "feedback_rounds", "retries")

    @classmethod
    def from_values(cls, values: Mapping[str, Any]) -> FileProverConfig:
        missing = [name for name in cls.KNOBS if name not in values]
        unknown = sorted(set(values) - set(cls.KNOBS))
        if missing or unknown:
            raise ValueError(f"config: missing knobs {missing}, unknown knobs {unknown}")
        config = cls(
            planning=values["planning"],
            feedback_rounds=values["feedback_rounds"],
            retries=values["retries"],
        )
        if not isinstance(config.planning, bool):
            raise ValueError("planning must be true or false")
        for name in ("feedback_rounds", "retries"):
            value = getattr(config, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer")
        if config.feedback_rounds < 0 or config.retries < 1:
            raise ValueError("retries must be positive, feedback_rounds >= 0")
        return config


class CheckerBroken(RuntimeError):
    """An in-loop check could not be stopped; the adapter makes the attempt unavailable."""


class FileProver(Prover):
    """The file-mode prover. ``problem`` is the task's data dict (see :mod:`.tasks`)."""

    def __init__(
        self,
        *,
        client: LLMClient,
        checker: CheckRunner,
        limits: ProverLimits,
        context_limit_tokens: int,
    ) -> None:
        # the inherited miniF2F checker is not used: in-loop checks go to ``check_runner``
        super().__init__(client=client, checker=None, limits=limits)  # type: ignore[arg-type]
        self.check_runner = checker
        self.context_limit_tokens = context_limit_tokens

    # ------------------------------------------------------------------ the loop

    async def _attempt(self, state: _State, problem: Any, config: Any) -> None:
        rounds_per_try = 1 + config.feedback_rounds
        for try_no in range(1, config.retries + 1):
            state.tries_used = try_no
            plan = await self._plan(state, problem, try_no) if config.planning else None
            notes: list[prompts.AttemptNote] = []
            for round_no in range(1, rounds_per_try + 1):
                state.rounds_used += 1
                result = await self._round(state, problem, config, try_no, round_no, plan, notes)
                if result.proof is None:
                    notes.append(prompts.AttemptNote(round_no, None, result.note))
                    continue
                state.last_proof, state.inloop_passed = result.proof, None
                if try_no == config.retries and round_no == rounds_per_try:
                    break  # the last round of the attempt: the verifier decides
                run = await self._check(state, problem, result.proof)
                passed = (
                    run.outcome == "verdict" and (run.verdict or {}).get("verdict") == "accepted"
                )
                state.rounds[-1]["inloop"] = {
                    "outcome": run.outcome,
                    "verdict": (run.verdict or {}).get("verdict"),
                    "reason": str((run.verdict or {}).get("reason", ""))[:500],
                    "check_seconds": round(run.duration_s, 3),
                    "wait_seconds": round(run.wait_s, 3),
                }
                state.inloop_passed = passed
                if passed:
                    state.stop = "inloop_pass"
                    return
                notes.append(
                    prompts.AttemptNote(round_no, result.proof, feedback_text(problem, run))
                )
        state.stop = "exhausted"

    async def _plan(self, state: _State, problem: Any, try_no: int) -> str | None:
        messages = [{"role": "user", "content": prompts.plan_text(problem)}]
        response = await self._call(
            state,
            kind="plan",
            where=(try_no, 0),
            system=prompts.PLANNER_SYSTEM,
            messages=messages,
            tools=[],
            continuation=None,
        )
        record: dict[str, Any] = {"try": try_no, "stop_reason": response.stop_reason}
        plan: str | None = None
        if response.stop_reason == "refusal":
            self._count_refusal(state, response)
        else:
            if response.stop_reason == "max_tokens":
                state.max_tokens_stops += 1
            plan = response.text.strip() or None
        if plan is not None:
            record.update(chars=len(plan), sha256=_sha256(plan), text=plan[:10_000])
        state.plans.append(record)
        return plan

    async def _round(
        self,
        state: _State,
        problem: Any,
        config: Any,
        try_no: int,
        round_no: int,
        plan: str | None,
        notes: list[prompts.AttemptNote],
    ) -> _RoundResult:
        prompt = prompts.build_round_prompt(
            problem=prompts.problem_text(problem),
            system=prompts.SYSTEM,
            plan=plan,
            attempts=notes,
            limit_tokens=self.context_limit_tokens,
        )
        record: dict[str, Any] = {
            "try": try_no,
            "round": round_no,
            "prompt_tokens_estimate": prompt.estimated_tokens,
            "kept": list(prompt.kept),
            "dropped": list(prompt.dropped),
        }
        state.rounds.append(record)
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt.text}]
        response = await self._call(
            state,
            kind="prove",
            where=(try_no, round_no),
            system=prompts.SYSTEM,
            messages=messages,
            tools=[],
            continuation=None,
        )
        record["stop_reason"] = response.stop_reason
        if response.stop_reason == "refusal":
            self._count_refusal(state, response)
            record["outcome"] = "refusal"
            category = response.stop_category or "unspecified"
            note = prompts.ROUND_NOTES["refusal"].format(category=category)
            return _RoundResult(None, "refusal", note)
        if response.stop_reason == "max_tokens":
            state.max_tokens_stops += 1
            record["outcome"] = "max_tokens"
            return _RoundResult(None, "max_tokens", prompts.ROUND_NOTES["max_tokens"])
        if response.stop_reason not in ("end_turn", "stop_sequence"):
            state.other_stops[str(response.stop_reason)] += 1
            record["outcome"] = f"stop:{response.stop_reason}"
            note = prompts.ROUND_NOTES["stop"].format(stop_reason=response.stop_reason)
            return _RoundResult(None, record["outcome"], note)
        file = extract_file(response.text)
        if file is None:
            record["outcome"] = "no_file"
            return _RoundResult(None, "no_file", prompts.ROUND_NOTES["no_file"])
        if len(file) > MAX_FILE_CHARS:
            record["outcome"] = "too_long"
            return _RoundResult(None, "too_long", prompts.ROUND_NOTES["too_long"])
        record.update(outcome="file", file=file[:20_000], file_sha256=_sha256(file))
        return _RoundResult(file, "file")

    async def _check(self, state: _State, problem: Any, file: str) -> CheckRun:
        remaining = state.remaining()
        if remaining <= 0:
            raise CapReached("time", f"{self.limits.max_attempt_seconds:g} s used")
        timeout = min(self.limits.inloop_timeout_s, remaining)
        run = await self.check_runner.check(problem["id"], file, timeout_s=timeout)
        if run.outcome == "stuck":
            raise CheckerBroken(run.error or "a process of the check survived every kill")
        state.deadline += run.wait_s  # the queue is other attempts' time, not this one's
        state.lean_seconds += run.duration_s
        state.lean_wait_seconds = getattr(state, "lean_wait_seconds", 0.0) + run.wait_s
        if run.outcome == "timeout" and timeout < self.limits.inloop_timeout_s:
            raise CapReached("time", f"{self.limits.max_attempt_seconds:g} s used")
        return run

    # ------------------------------------------------------------------ the result

    def _outcome(
        self,
        state: _State,
        config: Any,
        status: AttemptStatus,
        error: str | None,
        wall_time_s: float,
    ) -> ProverOutcome:
        file = state.last_proof
        output = {
            "file": file,
            "file_sha256": _sha256(file) if file is not None else None,
            "tries_used": state.tries_used,
            "rounds_used": state.rounds_used,
            "inloop_passed": state.inloop_passed,
        }
        details = {
            "config": {
                "planning": config.planning,
                "feedback_rounds": config.feedback_rounds,
                "retries": config.retries,
            },
            "model": self.model,
            "max_tokens": self.max_tokens,
            "context_limit_tokens": self.context_limit_tokens,
            "limits": {
                "max_calls_per_attempt": self.limits.max_calls_per_attempt,
                "max_attempt_seconds": self.limits.max_attempt_seconds,
                "inloop_timeout_s": self.limits.inloop_timeout_s,
                "cost_limit_usd": state.cost_limit,
            },
            "stop": state.stop,
            "calls": state.calls,
            "plans": state.plans,
            "rounds": state.rounds,
            "refusals": {
                "count": sum(state.refusal_categories.values()),
                "categories": dict(sorted(state.refusal_categories.items())),
            },
            "max_tokens_stops": state.max_tokens_stops,
            "other_stops": dict(sorted(state.other_stops.items())),
            "api_errors": state.api_errors,
            "check_seconds": round(state.lean_seconds, 3),
            "check_wait_seconds": round(getattr(state, "lean_wait_seconds", 0.0), 3),
            "api_seconds": round(state.api_seconds, 3),
            "worst_case_exceeded": state.worst_case_exceeded,
        }
        return ProverOutcome(status, output, state.usage, wall_time_s, error, details)


__all__ = ["FileProver", "FileProverConfig", "extract_file"]
