"""The lean-lts adapter with fakes only: no network, no API key and no Lean.

The checker is replaced by :class:`FakeCheckRunner` (scripted LTS verdicts) or, for the process
layer, by a stub ``tools/check.sh`` written into a temporary LTS-shaped directory.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from harnesslab.domains.lean.llm import FakeLLMClient, fake_response
from harnesslab.domains.lean_lts import create_adapter
from harnesslab.domains.lean_lts import prompts as lts_prompts
from harnesslab.domains.lean_lts.adapter import LtsAdapter
from harnesslab.domains.lean_lts.checker import (
    CheckRun,
    CheckScriptRunner,
    FakeCheckRunner,
    lts_verdict,
    run_check_process,
    session_rss_bytes,
)
from harnesslab.domains.lean_lts.prover import FileProverConfig, extract_file
from harnesslab.domains.lean_lts.tasks import (
    SPLIT_FORMAT,
    build_snapshot,
    entry_hash,
    load_split,
    write_snapshot,
)
from harnesslab.domains.lean_lts.verifier import ACCEPTED_REASON, CHECKER, judge
from harnesslab.domains.lean_lts.workspace import (
    CHECKER_FILES,
    FC_COMMIT,
    LTS_COMMIT,
    inspect_workspace,
)
from harnesslab.study.contract import (
    AttemptStatus,
    Config,
    RunContext,
    VerdictStatus,
    VerifyContext,
)

MODEL = "claude-opus-5-5"
TOY = "FormalConjectures/Fixture/Toy.lean"
TOY_SOURCE = (
    "import Mathlib\n\nnamespace Toy\n\n/-- One plus one is two. -/\n"
    "theorem toy_true : 1 + 1 = 2 := by\n  sorry\n\n"
    "/-- Two plus two is four. -/\ntheorem toy_other : 2 + 2 = 4 := by\n  sorry\n\nend Toy\n"
)
OTHER = "FormalConjectures/Fixture/Other.lean"
OTHER_SOURCE = (
    "import Mathlib\n\nnamespace Other\n\ntheorem thm : True := by\n  sorry\n\nend Other\n"
)
VALUE = "FormalConjectures/Fixture/Value.lean"
VALUE_SOURCE = "import Mathlib\n\nnamespace Val\n\ntheorem asks : True := by\n  sorry\n\nend Val\n"
GOOD_FILE = (
    "import FormalConjectures.Fixture.Toy\n\n"
    "theorem OMA.solution : type_of% @Toy.toy_true := by\n  norm_num\n"
)


def _problem(pid, decl, module, file, line, kind):
    return {
        "id": pid,
        "decl": decl,
        "module": module,
        "file": file,
        "line": line,
        "kind": kind,
        "title": f"Title of {pid}",
        "statement": f"Informal statement of {pid}.",
    }


def make_workspace(tmp_path: Path) -> tuple[Path, Path]:
    """A tiny LTS-shaped checkout and formal-conjectures tree (not the pinned ones)."""
    lts, fc = tmp_path / "lts", tmp_path / "fc"
    (lts / "data").mkdir(parents=True)
    (lts / "tools").mkdir()
    catalog = {
        "meta": {"upstreamCommit": FC_COMMIT},
        "problems": [
            _problem(
                "Toy.toy_true", "Toy.toy_true", "FormalConjectures.Fixture.Toy", TOY, 6, "warmup"
            ),
            _problem(
                "Toy.toy_other", "Toy.toy_other", "FormalConjectures.Fixture.Toy", TOY, 10, "open"
            ),
            _problem(
                "Other.thm", "Other.thm", "FormalConjectures.Fixture.Other", OTHER, 5, "known"
            ),
            _problem("Val.asks", "Val.asks", "FormalConjectures.Fixture.Value", VALUE, 5, "open"),
        ],
    }
    (lts / "data" / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    (lts / "data" / "placeholders.json").write_text(
        json.dumps({"Val.asks": ["Val.asks.answer"]}), encoding="utf-8"
    )
    for rel, text in ((TOY, TOY_SOURCE), (OTHER, OTHER_SOURCE), (VALUE, VALUE_SOURCE)):
        path = fc / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return lts, fc


def make_split(tmp_path: Path, lts: Path, fc: Path, *, dev=("Toy.toy_true",), held=("Other.thm",)):
    snapshot = build_snapshot(lts, fc)
    study = tmp_path / "study"
    study.mkdir(exist_ok=True)
    digest = write_snapshot(snapshot, study / "snapshot.json")
    by_id = {p["id"]: p for p in snapshot["problems"]}
    split = {
        "format": SPLIT_FORMAT,
        "snapshot": {"file": "snapshot.json", "sha256": digest},
        "dev": [{"id": i, "sha256": by_id[i]["sha256"]} for i in dev],
        "held_out": [{"id": i, "sha256": by_id[i]["sha256"]} for i in held],
    }
    path = study / "split.json"
    path.write_text(json.dumps(split, indent=1), encoding="utf-8")
    return path, snapshot


def make_adapter(tmp_path: Path, *, script=(), checks=(), default_check=None, **options):
    lts, fc = make_workspace(tmp_path)
    split, _ = make_split(tmp_path, lts, fc, **options.pop("split_ids", {}))
    client = options.pop("client", None) or FakeLLMClient(script)
    runner = FakeCheckRunner(checks, default=default_check)
    opts = {
        "lts_root": str(lts),
        "fc_dir": str(fc),
        "split": str(split),
        "selfcheck": False,
        **options,
    }
    adapter = create_adapter(opts, tmp_path / "study", client=client, runner=runner)
    return adapter, client, runner


def file_reply(text: str, **kwargs):
    return fake_response(f"Here is the file.\n\n```lean\n{text}```", **kwargs)


def run_ctx(tmp_path: Path, *, cost_limit=None, keep=False) -> RunContext:
    return RunContext(
        study="fixture",
        phase="dev",
        repetition=0,
        attempt_dir=tmp_path / "cell",
        keep_artifacts=keep,
        cost_limit_usd=cost_limit,
        seed=7,
    )


def verify_ctx(tmp_path: Path, *, keep=False) -> VerifyContext:
    return VerifyContext(
        study="fixture", phase="dev", attempt_dir=tmp_path / "cell", keep_artifacts=keep
    )


TOY_ENTRY = {
    "id": "Toy.toy_true",
    "decl": "Toy.toy_true",
    "module": "FormalConjectures.Fixture.Toy",
    "kind": "warmup",
}


def accepted(entry=TOY_ENTRY, **kwargs):
    return lts_verdict(entry, "accepted", ACCEPTED_REASON, **kwargs)


def rejected(reason="does not compile", entry=TOY_ENTRY, **kwargs):
    return lts_verdict(
        entry, "rejected", reason, log="file.lean:4:2: error: unsolved goals", **kwargs
    )


# --------------------------------------------------------------------------- registry and pins


def test_the_domain_is_registered_and_lazy():
    from harnesslab.domains import BUILTIN_DOMAINS

    assert BUILTIN_DOMAINS["lean-lts"] == "harnesslab.domains.lean_lts:create_adapter"
    code = (
        "import sys\nimport harnesslab.domains as d\nd.ensure_builtin_domains()\n"
        "from harnesslab.study.registry import available_domains\n"
        "print('lean-lts' in available_domains())\n"
        "import harnesslab.domains.lean_lts\n"
        "print([m for m in ('harnesslab.domains.lean_lts.adapter', 'anthropic') if m in sys.modules])\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    assert out == ["True", "[]"]


def test_the_pins_are_full_commits_and_hashes():
    assert len(LTS_COMMIT) == 40 and len(FC_COMMIT) == 40
    assert set(CHECKER_FILES) >= {"tools/check.sh", "tools/lint.py", "tools/oma_guard.lean"}
    assert all(len(v) == 64 for v in CHECKER_FILES.values())


def test_the_workspace_inspection_reports_every_mismatch(tmp_path):
    lts, fc = make_workspace(tmp_path)
    info = inspect_workspace(lts, fc)
    assert not info.ok
    text = "\n".join(info.problems)
    assert "tools/check.sh is missing" in text and "data/catalog.json has SHA-256" in text
    assert "LICENSE is missing" in text and "lean-toolchain" in text and "Mathlib" in text
    (lts / "statements").mkdir()
    assert any("statements/" in p for p in inspect_workspace(lts, fc).problems)


def test_unknown_options_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown lean-lts options"):
        make_adapter(tmp_path, nonsense=1)


# --------------------------------------------------------------------------- snapshot, split, tasks


def test_the_snapshot_has_hashes_and_no_problem_text(tmp_path):
    lts, fc = make_workspace(tmp_path)
    snapshot = build_snapshot(lts, fc)
    assert snapshot["lts_commit"] == LTS_COMMIT and snapshot["fc_commit"] == FC_COMMIT
    assert snapshot["counts"] == {"known": 1, "open": 2, "warmup": 1}
    text = json.dumps(snapshot)
    assert "Informal statement" not in text and "Title of" not in text
    by_id = {p["id"]: p for p in snapshot["problems"]}
    assert by_id["Val.asks"]["value_problem"] is True
    assert by_id["Toy.toy_true"]["lts_proof_at_pin"] is None  # not a git checkout
    toy_hash = hashlib.sha256(TOY_SOURCE.encode()).hexdigest()
    assert by_id["Toy.toy_true"]["source_sha256"] == toy_hash
    assert all(entry_hash(p) == p["sha256"] for p in snapshot["problems"])


def test_load_tasks_checks_every_hash(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    assert task.data["source"] == TOY_SOURCE and task.data["kind"] == "warmup"
    assert task.data["informal"] == "Informal statement of Toy.toy_true."
    assert task.tags == ("dev", "warmup")
    with pytest.raises(KeyError):
        adapter.load_tasks(["Toy.toy_other"])  # in the snapshot, not in the split
    (tmp_path / "fc" / TOY).write_text(TOY_SOURCE + "-- edited\n", encoding="utf-8")
    with pytest.raises(ValueError, match="does not match the snapshot"):
        adapter.load_tasks(["Toy.toy_true"])


def test_a_changed_snapshot_or_entry_is_refused(tmp_path):
    lts, fc = make_workspace(tmp_path)
    split, _ = make_split(tmp_path, lts, fc)
    snap = split.parent / "snapshot.json"
    data = json.loads(snap.read_text())
    data["problems"][0]["kind"] = "warmup!"
    snap.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 does not match"):
        load_split(split)
    split2, _ = make_split(tmp_path / "b", *make_workspace(tmp_path / "b"))
    payload = json.loads(split2.read_text())
    payload["dev"][0]["sha256"] = "0" * 64
    split2.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="entry hash"):
        load_split(split2)


def test_value_problems_are_not_tasks_in_this_version(tmp_path):
    adapter, _, _ = make_adapter(tmp_path, split_ids={"dev": ("Val.asks",), "held": ()})
    with pytest.raises(ValueError, match="asks for a value"):
        adapter.load_tasks(["Val.asks"])


def test_the_audit_finds_a_held_out_problem_shown_by_a_dev_prompt(tmp_path):
    adapter, _, _ = make_adapter(
        tmp_path, split_ids={"dev": ("Toy.toy_true",), "held": ("Toy.toy_other", "Other.thm")}
    )
    dev = adapter.load_tasks(["Toy.toy_true"])
    problems = adapter.audit_split(dev, ["Toy.toy_other", "Other.thm"])
    assert len(problems) == 1 and "states held-out Toy.toy_other" in problems[0]
    clean, _, _ = make_adapter(tmp_path / "clean")
    assert clean.audit_split(clean.load_tasks(["Toy.toy_true"]), ["Other.thm"]) == []
    assert clean.audit_split(clean.load_tasks(["Toy.toy_true"]), ["Toy.toy_true"])


# --------------------------------------------------------------------------- the verdict


def _run(verdict=None, outcome="verdict", **kwargs):
    return CheckRun(outcome=outcome, verdict=verdict, returncode=0, duration_s=2.0, **kwargs)


@pytest.mark.parametrize(
    ("run", "status", "reason"),
    [
        (_run(accepted()), VerdictStatus.PASS, ACCEPTED_REASON),
        (_run(rejected("lint: forbidden: 'sorry'")), VerdictStatus.FAIL, "lint: forbidden"),
        (
            _run(lts_verdict(TOY_ENTRY, "fault", "could not build")),
            VerdictStatus.UNVERIFIABLE,
            "fault",
        ),
        (_run(outcome="timeout"), VerdictStatus.UNVERIFIABLE, "did not finish within 60 s"),
        (_run(outcome="memory"), VerdictStatus.UNVERIFIABLE, "memory cap of 7000 MB"),
        (_run(outcome="no_verdict"), VerdictStatus.UNVERIFIABLE, "no verdict"),
        (_run(outcome="error", error="boom"), VerdictStatus.UNVERIFIABLE, "could not start"),
        (_run({"verdict": "maybe"}), VerdictStatus.UNVERIFIABLE, "unknown verdict"),
    ],
)
def test_the_verdict_mapping(run, status, reason):
    got, why, details = judge(TOY_ENTRY, run, timeout_s=60, memory_cap_mb=7000)
    assert got == status and reason in why
    assert details["outcome"] == run.outcome


def test_a_disproof_passes_with_its_polarity():
    status, _, details = judge(
        TOY_ENTRY, _run(accepted(polarity="disproof")), timeout_s=60, memory_cap_mb=7000
    )
    assert status == VerdictStatus.PASS and details["polarity"] == "disproof"
    assert details["theorem"] == "OMA.disproof"


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ({"problem": "Toy.toy_other"}, "problem is"),
        ({"decl": "Toy.toy_other"}, "decl is"),
        ({"imports": "Mathlib"}, "imports is"),
        ({"type": "step"}, "type is"),
        ({"target": "type_of% @Other.thm"}, "target is"),
        ({"theorem": "OMA.solution", "polarity": "disproof"}, "polarity"),
        ({"skipAxiomsOf": ["Toy.answer"]}, "value problem"),
        ({"reason": "kernel accepted"}, "reason"),
        ({"ok": False}, "ok is"),
    ],
)
def test_an_accepted_verdict_about_something_else_is_not_a_pass(change, fragment):
    verdict = {**accepted(), **change}
    status, reason, details = judge(TOY_ENTRY, _run(verdict), timeout_s=60, memory_cap_mb=None)
    assert status == VerdictStatus.UNVERIFIABLE and fragment in reason
    assert details["consistency"] != "ok"


# --------------------------------------------------------------------------- the check process


def _stub_lts(tmp_path: Path, script: str) -> tuple[Path, Path]:
    lts, fc = tmp_path / "lts", tmp_path / "fc"
    (lts / "tools").mkdir(parents=True)
    (lts / "data").mkdir()
    fc.mkdir()
    check = lts / "tools" / "check.sh"
    check.write_text(script, encoding="utf-8")
    check.chmod(0o755)
    return lts, fc


STUB_CHECK = """#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
env > "$OMA_FC/env.$$"
printf '%s|%s|%s\\n' "$ROOT" "$PWD" "$1" > "$OMA_FC/args.$$"
cp "$ROOT/$1" "$OMA_FC/file.$$"
echo 'check times: lint=0.01 total=0.02' >&2
printf '{"verdict":"accepted","reason":"stub","problem":"%s"}' "$(basename "$1" .lean)" > "$2"
"""


async def test_the_runner_builds_a_private_checkout_and_scrubs_the_environment(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setenv("HARNESSLAB_ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    lts, fc = _stub_lts(tmp_path, STUB_CHECK)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    run = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=30)
    assert run.outcome == "verdict" and run.verdict["problem"] == "Toy.toy_true"
    assert run.times == "check times: lint=0.01 total=0.02"
    env = next(fc.glob("env.*")).read_text(encoding="utf-8")
    assert "sk-test-not-a-real-key" not in env and "proxy.invalid" not in env
    assert f"OMA_FC={fc.resolve()}" in env
    root, cwd, rel = next(fc.glob("args.*")).read_text(encoding="utf-8").strip().split("|")
    assert root == cwd and rel == "proofs/Toy.toy_true.lean" and not Path(root).exists()
    assert next(fc.glob("file.*")).read_text(encoding="utf-8") == GOOD_FILE


async def test_the_runner_refuses_an_unsafe_problem_id(tmp_path):
    lts, fc = _stub_lts(tmp_path, STUB_CHECK)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    run = await runner.check("../../etc/x", GOOD_FILE, timeout_s=30)
    assert run.outcome == "error" and "unsafe problem id" in run.error


async def test_a_check_over_the_time_limit_is_killed_with_its_children(tmp_path):
    lts, fc = _stub_lts(
        tmp_path, '#!/usr/bin/env bash\nsleep 30 &\necho $! > "$OMA_FC/child"\nwait\n'
    )
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    run = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=1)
    assert run.outcome == "timeout" and run.verdict is None
    child = int((fc / "child").read_text())
    assert not Path(f"/proc/{child}").exists() or "Z" in Path(f"/proc/{child}/stat").read_text()


@pytest.mark.skipif(not Path("/proc").is_dir(), reason="needs /proc")
async def test_a_check_over_the_memory_cap_is_killed(tmp_path):
    hog = f"{sys.executable} -c 'import time; b = bytearray(400 * 2**20); time.sleep(30)'"
    lts, fc = _stub_lts(tmp_path, f"#!/usr/bin/env bash\n{hog}\n")
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=100)
    run = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=20)
    assert run.outcome == "memory" and run.peak_rss_mb > 100 and run.duration_s < 15


async def test_the_process_layer_reports_exit_without_verdict(tmp_path):
    how, rc, err, peak, seconds = await run_check_process(
        ["bash", "-c", "echo oops >&2; exit 2"],
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"]},
        timeout_s=10,
        memory_cap_mb=None,
    )
    assert (how, rc) == ("exited", 2) and "oops" in err and seconds < 10
    assert session_rss_bytes(-12345) in (0, None)


# --------------------------------------------------------------------------- prompts and parsing


def test_extract_file_takes_the_last_lean_block():
    text = "first\n```lean\nimport A\n```\nthen\n```lean4\r\nimport B\r\ntheorem x : True := trivial\r\n```"
    assert extract_file(text) == "import B\ntheorem x : True := trivial\n"
    assert extract_file("no code") is None and extract_file("```lean\n\n```") is None


def test_the_round_prompt_keeps_the_problem_and_drops_old_attempts_first():
    problem = "P" * 400
    notes = [lts_prompts.AttemptNote(i, "F" * 300, f"feedback {i}") for i in (1, 2, 3)]
    system_tokens = lts_prompts.estimate_tokens(lts_prompts.SYSTEM)
    prompt = lts_prompts.build_round_prompt(
        problem=problem,
        system=lts_prompts.SYSTEM,
        plan="plan",
        attempts=notes,
        limit_tokens=system_tokens + 100 + 20 + 100 + 85,
    )
    assert prompt.text.startswith(problem) and "feedback 3" in prompt.text
    assert prompt.kept == ("plan", "attempt 3") and prompt.dropped == ("attempt 2", "attempt 1")


def test_the_prompts_carry_the_task_and_the_rules(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    text = lts_prompts.problem_text(task.data)
    assert "`Toy.toy_true`" in text and TOY_SOURCE.rstrip() in text
    assert "import FormalConjectures.Fixture.Toy" in text and "warm-up" in text
    assert "double-quote" in lts_prompts.SYSTEM and "OMA.disproof" in lts_prompts.SYSTEM


def test_the_config_knobs_are_validated():
    assert FileProverConfig.from_values({"planning": False, "feedback_rounds": 1, "retries": 1})
    for bad in (
        {"planning": 1, "feedback_rounds": 1, "retries": 1},
        {"planning": False, "feedback_rounds": -1, "retries": 1},
        {"planning": False, "feedback_rounds": 1, "retries": 0},
        {"planning": False, "feedback_rounds": 1},
        {"planning": False, "feedback_rounds": 1, "retries": 1, "tools": "x"},
    ):
        with pytest.raises(ValueError):
            FileProverConfig.from_values(bad)


# --------------------------------------------------------------------------- the attempt


async def test_the_baseline_checks_round_one_in_loop_and_leaves_round_two_to_the_verifier(tmp_path):
    first = GOOD_FILE.replace("norm_num", "simp")
    adapter, client, runner = make_adapter(
        tmp_path,
        script=[file_reply(first), file_reply(GOOD_FILE)],
        checks=[rejected("compiler reported errors"), accepted()],
    )
    assert isinstance(adapter, LtsAdapter)
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path, keep=True))
    assert attempt.status == AttemptStatus.COMPLETED and attempt.usage.llm_calls == 2
    assert attempt.output["file"] == GOOD_FILE and attempt.output["inloop_passed"] is None
    assert [r["text"] for r in runner.requests] == [first]  # round 2 is not checked in-loop
    second_prompt = client.requests[1]["messages"][0]["content"]
    assert first in second_prompt and "compiler reported errors" in second_prompt
    assert "unsolved goals" in second_prompt
    assert (tmp_path / "cell" / "submission.lean").read_text() == GOOD_FILE
    verdict = await adapter.verify(task, attempt, verify_ctx(tmp_path, keep=True))
    assert verdict.status == VerdictStatus.PASS and verdict.checker == CHECKER
    assert runner.requests[-1]["timeout_s"] == 3300
    assert (tmp_path / "cell" / "verify" / "verdict.json").is_file()
    metrics = adapter.metrics(task, attempt, verdict)
    assert metrics["verified"] is True and metrics["disproof"] is False
    assert metrics["llm_calls"] == 2 and metrics["refusals"] == 0


async def test_an_in_loop_pass_ends_the_attempt(tmp_path):
    adapter, client, runner = make_adapter(
        tmp_path, script=[file_reply(GOOD_FILE)], checks=[accepted()]
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = Config(values={"planning": False, "feedback_rounds": 3, "retries": 2})
    attempt = await adapter.run(task, config, run_ctx(tmp_path))
    assert attempt.usage.llm_calls == 1 and attempt.output["inloop_passed"] is True
    assert attempt.details["stop"] == "inloop_pass"


async def test_planning_adds_a_call_and_the_plan_reaches_the_round(tmp_path):
    adapter, client, _ = make_adapter(
        tmp_path, script=[fake_response("Use norm_num."), file_reply(GOOD_FILE)]
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = Config(values={"planning": True, "feedback_rounds": 0, "retries": 1})
    attempt = await adapter.run(task, config, run_ctx(tmp_path))
    assert attempt.usage.llm_calls == 2
    assert client.requests[0]["system"] == lts_prompts.PLANNER_SYSTEM
    assert "Use norm_num." in client.requests[1]["messages"][0]["content"]


async def test_refusals_are_counted_and_an_all_refusal_attempt_is_refused(tmp_path):
    refusal = fake_response("", stop_reason="refusal", refusal_category="cyber")
    adapter, client, _ = make_adapter(tmp_path, script=[refusal, refusal])
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.REFUSED and attempt.output["file"] is None
    assert attempt.details["refusals"] == {"count": 2, "categories": {"cyber": 2}}
    assert all(r["kwargs"]["model"] == MODEL for r in client.requests)
    assert "fallbacks" not in json.dumps([r["kwargs"] for r in client.requests])
    verdict = await adapter.verify(task, attempt, verify_ctx(tmp_path))
    assert verdict.status == VerdictStatus.FAIL and verdict.reason == "no file produced"
    assert adapter.metrics(task, attempt, verdict)["refusals"] == 2


async def test_a_served_model_mismatch_invalidates_the_attempt(tmp_path):
    adapter, _, runner = make_adapter(
        tmp_path, script=[file_reply(GOOD_FILE, model="claude-sonnet-5-5")]
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.ERROR and "served model mismatch" in attempt.error
    assert attempt.output["file"] is None and runner.requests == []


async def test_a_reply_without_a_file_is_a_failed_round(tmp_path):
    adapter, client, runner = make_adapter(
        tmp_path, script=[fake_response("I cannot settle this."), file_reply(GOOD_FILE)]
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.details["rounds"][0]["outcome"] == "no_file" and runner.requests == []
    assert "gave no file" in client.requests[1]["messages"][0]["content"]


async def test_the_cost_cap_stops_before_a_call_could_cross_it(tmp_path):
    adapter, client, _ = make_adapter(tmp_path, script=[file_reply(GOOD_FILE)])
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path, cost_limit=0.01))
    assert attempt.status == AttemptStatus.CAPPED and client.requests == []
    assert attempt.usage.cost_usd == 0.0


async def test_an_in_loop_timeout_is_feedback_not_a_crash(tmp_path):
    adapter, client, _ = make_adapter(
        tmp_path,
        script=[file_reply(GOOD_FILE), file_reply(GOOD_FILE)],
        checks=[CheckRun(outcome="timeout", duration_s=600.0)],
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.COMPLETED
    assert "did not finish in the time allowed" in client.requests[1]["messages"][0]["content"]
    assert attempt.details["rounds"][0]["inloop"]["outcome"] == "timeout"


# --------------------------------------------------------------------------- cost bound, provenance


def test_the_cost_bound_counts_calls_per_config(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)
    base = adapter.max_attempt_cost_usd(adapter.baseline_config())
    big = adapter.max_attempt_cost_usd(
        Config(values={"planning": True, "feedback_rounds": 3, "retries": 2})
    )
    assert big == pytest.approx(base / 2 * 10)
    capped = make_adapter(tmp_path / "c", max_calls_per_attempt=3)[0]
    assert capped.max_attempt_cost_usd(
        Config(values={"planning": True, "feedback_rounds": 3, "retries": 2})
    ) == pytest.approx(base / 2 * 3)


def test_the_provenance_pins_the_checker_and_holds_no_paths(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)
    record = adapter.provenance()
    assert record["lts_commit"] == LTS_COMMIT and record["checker_files_sha256"] == CHECKER_FILES
    assert record["verifier"]["memory_cap_mb"] == 7000 and record["verifier"]["timeout_s"] == 3300
    text = json.dumps(record)
    assert str(tmp_path) not in text
    assert record == adapter.provenance()


def test_the_search_space_and_baseline(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)
    space = adapter.search_space()
    assert space.names == ["planning", "feedback_rounds", "retries"] and space.size == 12
    space.validate_config(adapter.baseline_config())
    assert adapter.name == "lean-lts" and adapter.paid is True


# --------------------------------------------------------------------------- the self-check


def _with_control(tmp_path, monkeypatch, checks):
    from harnesslab.domains.lean_lts import adapter as adapter_module

    monkeypatch.setattr(adapter_module, "SELFCHECK_CONTROL", "Toy.toy_true")
    digest = hashlib.sha256(GOOD_FILE.encode()).hexdigest()
    monkeypatch.setattr(adapter_module, "CONTROL_PROOFS", {"Toy.toy_true": digest})
    adapter, client, runner = make_adapter(
        tmp_path, script=[file_reply(GOOD_FILE)] * 2, checks=checks, selfcheck=True
    )
    (tmp_path / "lts" / "proofs").mkdir()
    (tmp_path / "lts" / "proofs" / "Toy.toy_true.lean").write_text(GOOD_FILE, encoding="utf-8")
    return adapter, client, runner


async def test_the_self_check_runs_once_before_the_first_check(tmp_path, monkeypatch):
    adapter, _, runner = _with_control(
        tmp_path, monkeypatch, [accepted(), rejected(), rejected(), accepted()]
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    verdict = await adapter.verify(task, attempt, verify_ctx(tmp_path))
    assert verdict.status == VerdictStatus.PASS
    texts = [r["text"] for r in runner.requests]
    assert texts[0] == GOOD_FILE and "exact Nat.le_refl" in texts[1] and len(texts) == 4
    assert adapter.selfcheck["control"]["status"] == "pass"
    assert adapter.selfcheck["broken"]["status"] == "fail"


@pytest.mark.parametrize(
    "checks",
    [
        [rejected("lint: missing")],  # the control does not pass
        [accepted(), accepted()],  # the broken file passes
        [CheckRun(outcome="memory")],  # the control cannot be checked
    ],
)
async def test_a_failed_self_check_stops_before_any_verdict(tmp_path, monkeypatch, checks):
    adapter, _, _ = _with_control(tmp_path, monkeypatch, checks)
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(
        task,
        Config(values={"planning": False, "feedback_rounds": 0, "retries": 1}),
        run_ctx(tmp_path),
    )
    with pytest.raises(RuntimeError, match="self-check failed"):
        await adapter.verify(task, attempt, verify_ctx(tmp_path))


async def test_a_changed_control_proof_stops_the_self_check(tmp_path, monkeypatch):
    adapter, _, runner = _with_control(tmp_path, monkeypatch, [])
    (tmp_path / "lts" / "proofs" / "Toy.toy_true.lean").write_text("changed\n", encoding="utf-8")
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(
        task,
        Config(values={"planning": False, "feedback_rounds": 0, "retries": 1}),
        run_ctx(tmp_path),
    )
    with pytest.raises(RuntimeError, match="has changed"):
        await adapter.verify(task, attempt, verify_ctx(tmp_path))
    assert runner.requests == []
