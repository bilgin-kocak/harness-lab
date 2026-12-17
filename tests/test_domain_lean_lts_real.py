"""The lean-lts checker against the real LTS checker, Lean and Mathlib. No model is called.

Skipped unless ``HARNESSLAB_LTS_ROOT`` (an LTS checkout at the pinned commit with the checker
files, the licence and the control proofs) and ``HARNESSLAB_LTS_FC`` (formal-conjectures at the
pinned commit with Mathlib's cache and the shared libraries built) are set; see
:mod:`harnesslab.domains.lean_lts.workspace`. A full run takes a few minutes.

What it shows: every control proof (merged on LTS) is accepted here; files that break one rule
each are rejected, by lint, by Lean, or by LTS's statement guard; and the adapter's whole path
(self-check, run with a scripted model, verify) gives a pass for a correct file.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

from harnesslab.domains.lean.llm import FakeLLMClient, fake_response
from harnesslab.domains.lean.toolchain import find_lake
from harnesslab.domains.lean_lts import create_adapter
from harnesslab.domains.lean_lts.checker import CheckScriptRunner
from harnesslab.domains.lean_lts.tasks import SPLIT_FORMAT, build_snapshot, write_snapshot
from harnesslab.domains.lean_lts.verifier import judge
from harnesslab.domains.lean_lts.workspace import (
    CONTROL_PROOFS,
    SELFCHECK_CONTROL,
    inspect_workspace,
)
from harnesslab.study.contract import RunContext, VerdictStatus, VerifyContext

LTS = os.environ.get("HARNESSLAB_LTS_ROOT")
FC = os.environ.get("HARNESSLAB_LTS_FC")
PASS, FAIL = VerdictStatus.PASS, VerdictStatus.FAIL

pytestmark = pytest.mark.skipif(
    not (LTS and FC),
    reason="set HARNESSLAB_LTS_ROOT and HARNESSLAB_LTS_FC to run against the real LTS checker",
)


def _catalogue() -> dict[str, dict]:
    data = json.loads((Path(LTS) / "data" / "catalog.json").read_text(encoding="utf-8"))
    return {p["id"]: p for p in data["problems"]}


def _runner(workers: int = 2) -> CheckScriptRunner:
    return CheckScriptRunner(
        Path(LTS), Path(FC), lake=find_lake(None), workers=workers, memory_cap_mb=7000
    )


def _control(pid: str) -> str:
    return (Path(LTS) / "proofs" / f"{pid}.lean").read_text(encoding="utf-8")


def test_the_workspace_matches_every_pin():
    info = inspect_workspace(Path(LTS), Path(FC))
    assert info.problems == []


async def test_every_control_proof_is_accepted():
    catalogue, runner = _catalogue(), _runner()

    async def one(pid):
        run = await runner.check(pid, _control(pid), timeout_s=3300)
        return pid, judge(catalogue[pid], run, timeout_s=3300, memory_cap_mb=7000)

    results = await asyncio.gather(*(one(pid) for pid in CONTROL_PROOFS))
    for pid, (status, reason, details) in results:
        assert status == PASS, (pid, reason, details.get("log_tail"))
        assert details["polarity"] == "proof" and details["peak_rss_mb"] < 7000


def _check_processes() -> list[str]:
    """Live processes of an LTS check: its submission file or a Lake build in formal-conjectures."""
    found = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            stat = (proc / "stat").read_text()
            if stat[stat.rfind(")") + 2] in "ZX":
                continue
            cmd = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if "OMASubmission_" in cmd or "harnesslab-lts-" in cmd or cmd.startswith("lake "):
            found.append(f"{proc.name}: {cmd[:120]}")
    return found


@pytest.mark.parametrize(
    ("memory_cap_mb", "timeout_s", "outcome"), [(300, 3300, "memory"), (7000, 4, "timeout")]
)
async def test_a_killed_check_leaves_no_lean_or_lake_running(memory_cap_mb, timeout_s, outcome):
    assert _check_processes() == []
    runner = CheckScriptRunner(
        Path(LTS), Path(FC), lake=find_lake(None), workers=1, memory_cap_mb=memory_cap_mb
    )
    run = await runner.check(SELFCHECK_CONTROL, _control(SELFCHECK_CONTROL), timeout_s=timeout_s)
    assert run.outcome == outcome, (run.outcome, run.verdict, run.stderr_tail[-500:])
    assert _check_processes() == []


def _mutations() -> dict[str, tuple[str, str]]:
    pid = SELFCHECK_CONTROL
    entry = _catalogue()[pid]
    good = _control(pid)
    head = f"import {entry['module']}\n\n"
    target = f"theorem OMA.solution : type_of% @{entry['decl']}"
    namespace, _, short = entry["decl"].rpartition(".")
    return {
        "sorry": (f"{head}{target} := by\n  sorry\n", "lint: forbidden: 'sorry'"),
        "axiom": (f"{head}axiom cheat : False\n\n{target} := cheat.elim\n", "forbidden: 'axiom'"),
        "native_decide": (
            good.replace(target, f"theorem two : 2 + 2 = 4 := by native_decide\n\n{target}"),
            "forbidden: 'native_decide'",
        ),
        "string": (
            good.replace(" := by\n", ' := by\n  have s : String := "x"\n', 1),
            "double-quote",
        ),
        "retarget": (f"{head}theorem OMA.solution : True := trivial\n", "must contain exactly one"),
        "wrong proof": (f"{head}{target} := by\n  exact Nat.le_refl\n", "does not compile"),
        "shadowed statement": (
            f"{head}namespace OMA\nnamespace {namespace}\ntheorem {short} : True := trivial\n"
            f"end {namespace}\nend OMA\n\n{target} := trivial\n",
            "does not compile",
        ),
    }


async def test_files_that_break_one_rule_are_rejected():
    entry, runner = _catalogue()[SELFCHECK_CONTROL], _runner()
    cases = _mutations()

    async def one(name):
        text, _ = cases[name]
        run = await runner.check(SELFCHECK_CONTROL, text, timeout_s=3300)
        return name, judge(entry, run, timeout_s=3300, memory_cap_mb=7000)

    for name, (status, reason, details) in await asyncio.gather(*(one(n) for n in cases)):
        assert status == FAIL, (name, reason)
        assert cases[name][1] in reason, (name, reason)
        if name == "shadowed statement":  # caught by LTS's statement guard, not by lint
            assert "OMA guard: OMA.solution does not have the catalogued" in details["log_tail"]


async def test_the_adapter_path_end_to_end_without_a_model(tmp_path):
    study = tmp_path / "study"
    study.mkdir()
    snapshot = build_snapshot(Path(LTS), Path(FC))
    digest = write_snapshot(snapshot, study / "snapshot.json")
    entry = next(p for p in snapshot["problems"] if p["id"] == SELFCHECK_CONTROL)
    (study / "split.json").write_text(
        json.dumps(
            {
                "format": SPLIT_FORMAT,
                "snapshot": {"file": "snapshot.json", "sha256": digest},
                "dev": [{"id": entry["id"], "sha256": entry["sha256"]}],
                "held_out": [],
            }
        ),
        encoding="utf-8",
    )
    reply = fake_response(f"```lean\n{_control(SELFCHECK_CONTROL)}```")
    client = FakeLLMClient([reply])
    adapter = create_adapter({"lts_root": LTS, "fc_dir": FC}, study, client=client)
    (task,) = adapter.load_tasks([SELFCHECK_CONTROL])
    config = adapter.baseline_config().replace(feedback_rounds=0)
    ctx = RunContext(
        study="real",
        phase="dev",
        repetition=0,
        attempt_dir=tmp_path / "cell",
        keep_artifacts=True,
        cost_limit_usd=None,
        seed=1,
    )
    attempt = await adapter.run(task, config, ctx)
    verdict = await adapter.verify(
        task,
        attempt,
        VerifyContext(
            study="real", phase="dev", attempt_dir=tmp_path / "cell", keep_artifacts=True
        ),
    )
    assert adapter.selfcheck["control"]["status"] == "pass"
    assert adapter.selfcheck["broken"]["status"] == "fail"
    assert verdict.status == PASS, verdict.reason
    assert json.loads((tmp_path / "cell" / "verify" / "verdict.json").read_text())["verdict"] == (
        "accepted"
    )
