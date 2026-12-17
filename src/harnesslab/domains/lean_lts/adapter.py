"""The ``lean-lts`` adapter: Left to Solve catalogue problems, a file-mode LLM prover, and LTS's
own checker as the verifier.

Options (unknown options are an error):

=====================  ============================================================  =========
option                 meaning                                                       default
=====================  ============================================================  =========
``lts_root``           the pinned LTS checkout (checker files, catalogue)            cache dir
``fc_dir``             the pinned formal-conjectures project (Mathlib built)         cache dir
``fetch``              download and build both when missing (network, ~8 GB)         false
``lake``               the ``lake`` executable                                       PATH/elan
``split``              the split file (names the snapshot)                           split.json
``model``              the model (prices must be known)                              opus 5.5
``effort``             ``output_config.effort``                                      medium
``max_tokens``         output tokens per call                                        32000
``context_limit_tokens``  the prompt's size limit (problem, plan, failed files)      32000
``verify_timeout_s``   wall clock for the final check (check.sh: 20 + 30 minutes)    3300
``inloop_timeout_s``   wall clock for an in-loop check                               600
``memory_cap_mb``      anonymous memory of one check, all its processes              7000
``lean_workers``       checks at a time, for the whole adapter                       2
``max_calls_per_attempt``  API calls per attempt                                     12
``max_attempt_seconds``    wall clock per attempt (calls and in-loop checks)         3600
``selfcheck``          before the first attempt: a control proof must pass and a     true
                       file that cannot compile must fail; a failure stops the study
                       (attempts are ``unavailable``: no outcome, nothing charged)
=====================  ============================================================  =========

The search space: ``planning`` (an informal plan first), ``feedback_rounds`` (rounds that show
the checker's reason for the previous file), ``retries`` (independent tries).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path
from typing import Any

from harnesslab.domains.lean import pricing
from harnesslab.domains.lean.llm import (
    API_BASE_URL,
    INFRASTRUCTURE_STATUS,
    AnthropicMessagesClient,
    LLMClient,
)
from harnesslab.domains.lean.prover import ProverLimits, _utf8_len
from harnesslab.domains.lean.toolchain import find_lake
from harnesslab.study.contract import (
    Attempt,
    AttemptStatus,
    Config,
    DomainAdapterBase,
    Knob,
    Metrics,
    RunContext,
    SearchSpace,
    Task,
    Verdict,
    VerdictStatus,
    VerifyContext,
)
from harnesslab.study.runner import HarnessError

from . import prompts
from .checker import CheckRunner, CheckScriptRunner
from .prover import FileProver, FileProverConfig
from .tasks import catalogue_texts, load_split, make_task, task_entry
from .verifier import CHECKER, judge, lean_was_killed
from .workspace import (
    CHECKER_FILES,
    CONTROL_PROOFS,
    ENV_FC_DIR,
    ENV_LTS_ROOT,
    FC_COMMIT,
    FC_REPO,
    LEAN_TOOLCHAIN,
    LTS_COMMIT,
    LTS_REPO,
    MATHLIB_REV,
    SELFCHECK_CONTROL,
    default_fc_dir,
    default_lts_root,
    inspect_workspace,
    prepare_workspace,
)

NAME = "lean-lts"
VERSION = "1"
DEFAULT_MODEL = "claude-opus-5-5"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
SELFCHECK_TIMEOUT_S = 1800.0

OPTIONS = frozenset(
    {
        "lts_root",
        "fc_dir",
        "fetch",
        "lake",
        "split",
        "model",
        "effort",
        "max_tokens",
        "context_limit_tokens",
        "verify_timeout_s",
        "inloop_timeout_s",
        "memory_cap_mb",
        "lean_workers",
        "max_calls_per_attempt",
        "max_attempt_seconds",
        "selfcheck",
    }
)


class _PerLoop:
    """An asyncio primitive created afresh for each running event loop."""

    def __init__(self, factory: Any) -> None:
        self._factory = factory
        self._loop: asyncio.AbstractEventLoop | None = None
        self._value: Any = None

    def get(self) -> Any:
        loop = asyncio.get_running_loop()
        if self._value is None or self._loop is not loop:
            self._loop, self._value = loop, self._factory()
        return self._value


def _number(options: dict[str, Any], key: str, default: float, kind: type) -> Any:
    value = options.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"option {key} must be a number")
    value = kind(value)
    if value <= 0:
        raise ValueError(f"option {key} must be positive")
    return value


class LtsAdapter(DomainAdapterBase):
    """LTS catalogue problems, the file-mode prover, LTS's checker as verifier."""

    name = NAME
    version = VERSION
    paid = True

    def __init__(
        self,
        options: dict[str, Any],
        study_dir: Path,
        *,
        client: LLMClient | None = None,
        runner: CheckRunner | None = None,
    ) -> None:
        opts = dict(options or {})
        unknown = sorted(set(opts) - OPTIONS)
        if unknown:
            raise ValueError(f"unknown {NAME} options: {unknown} (known: {sorted(OPTIONS)})")
        self.study_dir = Path(study_dir)
        self.model = str(opts.get("model", DEFAULT_MODEL))
        pricing.price_for(self.model)
        self.effort = str(opts.get("effort", "medium"))
        if self.effort not in EFFORTS:
            raise ValueError(f"effort must be one of {EFFORTS}")
        self.max_tokens = _number(opts, "max_tokens", 32000, int)
        self.context_limit_tokens = _number(opts, "context_limit_tokens", 32000, int)
        self.verify_timeout_s = _number(opts, "verify_timeout_s", 3300, float)
        self.memory_cap_mb = _number(opts, "memory_cap_mb", 7000, float)
        self.lean_workers = _number(opts, "lean_workers", 2, int)
        self.limits = ProverLimits(
            max_tool_calls_per_round=1,  # unused: no tools in this version
            max_calls_per_attempt=_number(opts, "max_calls_per_attempt", 12, int),
            max_attempt_seconds=_number(opts, "max_attempt_seconds", 3600, float),
            inloop_timeout_s=_number(opts, "inloop_timeout_s", 600, float),
            tool_timeout_s=1.0,  # unused
        )
        fetch = opts.get("fetch", False)
        selfcheck = opts.get("selfcheck", True)
        for key, value in (("fetch", fetch), ("selfcheck", selfcheck)):
            if not isinstance(value, bool):
                raise ValueError(f"option {key} must be true or false")
        self._checker_ok = not selfcheck
        self._checker_error: str | None = None
        self._checker_lock = _PerLoop(asyncio.Lock)
        self.selfcheck: dict[str, Any] | None = None

        # The workspace: the pinned checker and Lean project.
        self.lts_root = Path(
            opts.get("lts_root") or os.environ.get(ENV_LTS_ROOT) or default_lts_root()
        ).expanduser()
        self.fc_dir = Path(
            opts.get("fc_dir") or os.environ.get(ENV_FC_DIR) or default_fc_dir()
        ).expanduser()
        if runner is None:
            lake = find_lake(opts.get("lake"))
            info = inspect_workspace(self.lts_root, self.fc_dir)
            if not info.ok and fetch:
                info = prepare_workspace(self.lts_root, self.fc_dir, lake=lake)
            if not info.ok:
                raise ValueError("lean-lts workspace: " + "; ".join(info.problems))
            runner = CheckScriptRunner(
                self.lts_root,
                self.fc_dir,
                lake=lake,
                workers=self.lean_workers,
                memory_cap_mb=self.memory_cap_mb,
            )
            self.runner_kind = "tools/check.sh (pinned LTS checkout)"
        else:
            self.runner_kind = f"injected {type(runner).__name__}"
        self.runner = runner

        # The tasks: the frozen split and its snapshot.
        self.split_path = Path(opts.get("split") or self.study_dir / "split.json").expanduser()
        self._split, split_data, self.snapshot = load_split(self.split_path)
        self.split_sha256 = hashlib.sha256(self.split_path.read_bytes()).hexdigest()
        self.snapshot_sha256 = str((split_data.get("snapshot") or {}).get("sha256"))
        self._texts: dict[str, dict[str, str]] | None = None
        # The largest problem request among the tasks loaded so far bounds a call's cost. The
        # core loads a phase's tasks before it reserves money for them; held-out tasks go through
        # load_tasks (and so this bound) only in the held-out phase.
        self._largest_request = 0

        # The model.
        if client is None:
            client = AnthropicMessagesClient(
                model=self.model, effort=self.effort, max_tokens=self.max_tokens
            )
        if (client.model, client.effort, client.max_tokens) != (
            self.model,
            self.effort,
            self.max_tokens,
        ):
            raise ValueError("the client's model, effort or max_tokens differ from the options")
        self.client = client
        self.client_kind = type(client).__name__
        self.prover = FileProver(
            client=client,
            checker=self.runner,
            limits=self.limits,
            context_limit_tokens=self.context_limit_tokens,
        )

    # ------------------------------------------------------------------ tasks and search space

    def _catalogue(self) -> dict[str, dict[str, str]]:
        if self._texts is None:
            try:
                self._texts = catalogue_texts(self.lts_root)
            except (OSError, ValueError):
                self._texts = {}
        return self._texts

    def load_tasks(self, ids: Sequence[str]) -> list[Task]:
        tasks = []
        texts = self._catalogue()
        for task_id in ids:
            entry = self._split.get(task_id)
            if entry is None:
                raise KeyError(f"{task_id!r} is not in {self.split_path}")
            task = make_task(entry, self.fc_dir, texts.get(task_id, {}))
            for system, text in (
                (prompts.SYSTEM, prompts.problem_text(task.data)),
                (prompts.PLANNER_SYSTEM, prompts.plan_text(task.data)),
            ):
                size = _utf8_len(system) + _utf8_len([{"role": "user", "content": text}])
                self._largest_request = max(self._largest_request, size)
            tasks.append(task)
        return tasks

    def search_space(self) -> SearchSpace:
        return SearchSpace(
            knobs=(
                Knob(
                    name="planning",
                    levels=(False, True),
                    description="one extra call per try for an informal plan, shown in every "
                    "later prompt of the try",
                ),
                Knob(
                    name="feedback_rounds",
                    levels=(0, 1, 3),
                    description="rounds after the first in a try; each shows the checker's "
                    "reason and log for the previous file",
                ),
                Knob(
                    name="retries",
                    levels=(1, 2),
                    description="independent tries per attempt, each from scratch",
                ),
            )
        )

    def baseline_config(self) -> Config:
        return Config(
            values={"planning": False, "feedback_rounds": 1, "retries": 1}, label="baseline"
        )

    # ------------------------------------------------------------------ run and verify

    async def _ensure_checker(self) -> None:
        """The self-check, once, before the first attempt and before any verdict: the control
        proof must be accepted and a file that cannot compile must be rejected, so a broken
        workspace cannot turn every attempt into a silent failure. A failure is final: every
        later call raises :class:`HarnessError`; ``run`` turns it into an unavailable attempt
        (nothing charged) and ``verify`` lets it through, and either way the phase stops."""
        if self._checker_ok:
            return
        if self._checker_error is not None:
            raise HarnessError(self._checker_error)
        async with self._checker_lock.get():
            if self._checker_ok:
                return
            if self._checker_error is not None:
                raise HarnessError(self._checker_error)
            try:
                await self._selfcheck()
            except Exception as exc:
                self._checker_error = f"the LTS checker self-check failed: {exc}"
                raise HarnessError(self._checker_error) from exc
            self._checker_ok = True

    async def _selfcheck(self) -> None:
        entry = self._control_entry()
        good = (self.lts_root / "proofs" / f"{SELFCHECK_CONTROL}.lean").read_bytes()
        if hashlib.sha256(good).hexdigest() != CONTROL_PROOFS[SELFCHECK_CONTROL]:
            raise RuntimeError(f"the control proof of {SELFCHECK_CONTROL} has changed")
        bad = (
            f"import {entry['module']}\n\n"
            f"theorem OMA.solution : type_of% @{entry['decl']} := by\n  exact Nat.le_refl\n"
        )
        results: dict[str, Any] = {}
        self.selfcheck = results
        for label, text, want in (
            ("control", good.decode("utf-8"), VerdictStatus.PASS),
            ("broken", bad, VerdictStatus.FAIL),
        ):
            run = await self.runner.check(entry["id"], text, timeout_s=SELFCHECK_TIMEOUT_S)
            status, reason, _ = judge(
                entry, run, timeout_s=SELFCHECK_TIMEOUT_S, memory_cap_mb=self.memory_cap_mb
            )
            results[label] = {
                "status": status.value,
                "reason": reason[:300],
                "seconds": round(run.duration_s, 1),
            }
            if status != want:
                raise RuntimeError(
                    f"the {label} file got {status.value} ({reason[:300]}), expected {want.value}"
                )

    def _control_entry(self) -> dict[str, Any]:
        catalog = json.loads((self.lts_root / "data" / "catalog.json").read_text(encoding="utf-8"))
        for item in catalog["problems"]:
            if item["id"] == SELFCHECK_CONTROL:
                return {key: item[key] for key in ("id", "decl", "module", "kind")}
        raise RuntimeError(f"the control problem {SELFCHECK_CONTROL} is not in the catalogue")

    async def run(self, task: Task, config: Config, ctx: RunContext) -> Attempt:
        prover_config = FileProverConfig.from_values(config.values)
        task_entry(task)  # the task is the hashed one
        # Before the attempt's clock starts (the self-check is not the configuration's time).
        # A broken checker makes the attempt unavailable: the core records no outcome, charges
        # what was spent (nothing here) and stops the phase; the cell runs again once fixed.
        try:
            await self._ensure_checker()
            self._require_runner()
        except HarnessError as exc:
            return Attempt(
                task_id=task.id,
                config_hash=config.config_hash,
                repetition=ctx.repetition,
                status=AttemptStatus.UNAVAILABLE,
                error=str(exc),
                wall_time_s=0.0,
                details={"phase": ctx.phase, "seed": ctx.seed, "selfcheck": self.selfcheck},
            )
        transcript = ctx.attempt_dir / "transcript.jsonl" if ctx.keep_artifacts else None
        outcome = await self.prover.prove(
            task.data,  # type: ignore[arg-type]
            prover_config,  # type: ignore[arg-type]
            cost_limit_usd=ctx.cost_limit_usd,
            transcript=transcript,
        )
        status, error = outcome.status, outcome.error
        broken = getattr(self.runner, "broken", None)
        if broken:  # an in-loop check could not be stopped: the machine is not fit for checks
            status, error = AttemptStatus.UNAVAILABLE, f"the LTS checker is broken: {broken}"
        file = outcome.output.get("file")
        if ctx.keep_artifacts and isinstance(file, str):
            ctx.attempt_dir.mkdir(parents=True, exist_ok=True)
            (ctx.attempt_dir / "submission.lean").write_text(file, encoding="utf-8")
        return Attempt(
            task_id=task.id,
            config_hash=config.config_hash,
            repetition=ctx.repetition,
            status=status,
            output=outcome.output,
            usage=outcome.usage,
            wall_time_s=outcome.wall_time_s,
            error=error,
            details={**outcome.details, "phase": ctx.phase, "seed": ctx.seed},
        )

    async def verify(self, task: Task, attempt: Attempt, ctx: VerifyContext) -> Verdict:
        entry = task_entry(task)
        file = (attempt.output or {}).get("file")
        if not isinstance(file, str) or not file.strip():
            return Verdict(
                status=VerdictStatus.FAIL,
                reason="no file produced",
                checker=CHECKER,
                details={"file_present": False},
                duration_s=0.0,
            )
        await self._ensure_checker()
        self._require_runner()
        run = await self.runner.check(task.id, file, timeout_s=self.verify_timeout_s)
        first = None
        if lean_was_killed(run):
            # as LTS does (tools/batch_check.sh needs_solo_retry): once more, alone
            first = run
            run = await self.runner.check(
                task.id, file, timeout_s=self.verify_timeout_s, exclusive=True
            )
        self._require_runner()
        status, reason, details = judge(
            entry, run, timeout_s=self.verify_timeout_s, memory_cap_mb=self.memory_cap_mb
        )
        seconds = run.duration_s
        if first is not None:
            details["solo_retry"] = {
                "first_reason": str((first.verdict or {}).get("reason")),
                "first_check_seconds": round(first.duration_s, 3),
                "first_wait_seconds": round(first.wait_s, 3),
                "first_peak_rss_mb": first.peak_rss_mb,
                "first_check_times": first.times,
                "first_log_tail": str((first.verdict or {}).get("log", ""))[-1000:],
            }
            seconds += first.duration_s
        details.update(
            file_present=True,
            file_sha256=hashlib.sha256(file.encode("utf-8")).hexdigest(),
            task_sha256=task.content_hash,
        )
        if ctx.keep_artifacts:
            folder = ctx.attempt_dir / "verify"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{task.id}.lean").write_text(file, encoding="utf-8")
            if run.verdict is not None:
                (folder / "verdict.json").write_text(
                    json.dumps(run.verdict, ensure_ascii=False, indent=1), encoding="utf-8"
                )
            if first is not None and first.verdict is not None:
                (folder / "verdict.killed.json").write_text(
                    json.dumps(first.verdict, ensure_ascii=False, indent=1), encoding="utf-8"
                )
        return Verdict(
            status=status,
            reason=reason,
            checker=CHECKER,
            details=details,
            duration_s=seconds,
        )

    def _require_runner(self) -> None:
        broken = getattr(self.runner, "broken", None)
        if broken:
            raise HarnessError(f"the LTS checker is broken: {broken}")

    def metrics(self, task: Task, attempt: Attempt, verdict: Verdict) -> Metrics:
        details = attempt.details or {}
        output = attempt.output or {}
        refusals = details.get("refusals") or {}
        return {
            "verified": verdict.passed,
            "disproof": verdict.passed and verdict.details.get("polarity") == "disproof",
            "unverifiable": verdict.status == VerdictStatus.UNVERIFIABLE,
            "cost_usd": attempt.usage.cost_usd,
            "llm_calls": attempt.usage.llm_calls,
            "input_tokens": attempt.usage.input_tokens,
            "output_tokens": attempt.usage.output_tokens,
            "cache_read_tokens": attempt.usage.cache_read_tokens,
            "cache_write_tokens": attempt.usage.cache_write_tokens,
            "wall_time_s": attempt.wall_time_s,
            "check_seconds": details.get("check_seconds"),
            "verify_seconds": verdict.duration_s,
            "verify_peak_rss_mb": verdict.details.get("peak_rss_mb"),
            "tries_used": output.get("tries_used"),
            "rounds_used": output.get("rounds_used"),
            "refusals": int(refusals.get("count", 0)),
            "max_tokens_stops": int(details.get("max_tokens_stops", 0)),
        }

    # ------------------------------------------------------------------ audit and provenance

    def audit_split(self, dev: list[Task], held_out_ids: Sequence[str]) -> list[str]:
        """Leakage checks: no problem both dev and held-out; every held-out problem loads; no
        held-out problem stated in a file a dev prompt shows (formal-conjectures files often
        state several problems); no held-out declaration named anywhere in a dev prompt (its
        source file, title or informal statement) or in the prompts' fixed texts."""
        problems: list[str] = []
        held = list(held_out_ids)
        overlap = sorted({task.id for task in dev} & set(held))
        if overlap:
            problems.append(f"ids both dev and held-out: {overlap}")
        held_files: dict[str, str] = {}
        decls: dict[str, str] = {}
        for held_id in held:
            entry = self._split.get(held_id)
            if entry is None or entry.role != "held_out":
                problems.append(f"{held_id} is not a held-out problem of {self.split_path}")
                continue
            try:
                make_task(entry, self.fc_dir, {})
            except (OSError, ValueError, KeyError) as exc:
                problems.append(f"held-out {held_id} cannot be loaded: {exc}")
            held_files.setdefault(entry.entry["file"], held_id)
            decls[entry.entry["decl"]] = held_id
        for task in dev:
            held_id = held_files.get(str(task.data.get("file")))
            if held_id is not None:
                problems.append(
                    f"dev {task.id} shows {task.data.get('file')}, which states held-out {held_id}"
                )
        patterns = {d: re.compile(rf"(?<![\w.']){re.escape(d)}(?![\w'])") for d in decls}
        for label, text in prompts.static_texts().items():
            for decl, pattern in patterns.items():
                if pattern.search(text):
                    problems.append(f"held-out declaration {decl} appears in prompt text {label}")
        for task in dev:
            shown = prompts.problem_text(task.data) + "\n" + prompts.plan_text(task.data)
            for decl, pattern in patterns.items():
                if pattern.search(shown):
                    problems.append(f"dev {task.id}'s prompt names held-out declaration {decl}")
        return problems

    def provenance(self) -> dict[str, Any]:
        return {
            "adapter": NAME,
            "adapter_version": VERSION,
            "lts_repo": LTS_REPO,
            "lts_commit": LTS_COMMIT,
            "checker_files_sha256": dict(CHECKER_FILES),
            "formal_conjectures_repo": FC_REPO,
            "formal_conjectures_commit": FC_COMMIT,
            "lean_toolchain": LEAN_TOOLCHAIN,
            "mathlib_rev": MATHLIB_REV,
            "check_runner": self.runner_kind,
            "split_sha256": self.split_sha256,
            "snapshot_sha256": self.snapshot_sha256,
            "model": self.model,
            "effort": self.effort,
            "max_tokens": self.max_tokens,
            "context_limit_tokens": self.context_limit_tokens,
            "thinking": "adaptive",
            "prompt_caching": "automatic (top-level cache_control ephemeral)",
            "llm_client": self.client_kind,
            "api_base_url": API_BASE_URL,
            "api_unavailable_statuses": sorted(INFRASTRUCTURE_STATUS) + ["5xx", "no status"],
            "anthropic_sdk": _package_version("anthropic"),
            "prices": pricing.price_record(self.model),
            "prompts_sha256": hashlib.sha256(
                json.dumps(prompts.static_texts(), sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "verifier": {
                "checker": CHECKER,
                "timeout_s": self.verify_timeout_s,
                "memory_cap_mb": self.memory_cap_mb,
                "memory_measure": "RssAnon + RssShmem of the check's session",
            },
            "limits": {
                "max_calls_per_attempt": self.limits.max_calls_per_attempt,
                "max_attempt_seconds": self.limits.max_attempt_seconds,
                "inloop_timeout_s": self.limits.inloop_timeout_s,
                "lean_workers": self.lean_workers,
            },
        }

    def max_attempt_cost_usd(self, config: Config) -> float:
        """An upper bound on one attempt's spend (the core reserves it).

        Calls: per try, an optional planning call plus ``1 + feedback_rounds`` rounds of one call
        each; at most ``max_calls_per_attempt`` in all. Each call is bounded as in the prover (by
        UTF-8 bytes): the largest problem request among the tasks loaded so far (the core loads
        a phase's tasks before it reserves for them), which is always sent whole, plus
        everything else the context limit lets in at 4 characters per token and up to 4 bytes
        per character, plus a whole previous output and a fixed allowance.
        """
        c = FileProverConfig.from_values(config.values)
        calls = c.retries * ((1 if c.planning else 0) + 1 + c.feedback_rounds)
        calls = min(calls, self.limits.max_calls_per_attempt)
        input_bound = (
            self._largest_request + 16 * self.context_limit_tokens + self.max_tokens + 16_384
        )
        per_call = pricing.worst_case_cost(
            self.model, input_tokens=input_bound, max_tokens=self.max_tokens
        )
        return calls * per_call

    async def close(self) -> None:
        close = getattr(self.client, "close", None)
        if close is not None:
            await close()


def _package_version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed"


def create_adapter(
    options: dict[str, Any],
    study_dir: Path,
    *,
    client: LLMClient | None = None,
    runner: CheckRunner | None = None,
) -> LtsAdapter:
    """The registry's factory. ``client`` and ``runner`` replace the model and the checker (tests)."""
    return LtsAdapter(options, study_dir, client=client, runner=runner)
