"""The lean-lts adapter with fakes only: no network, no API key and no Lean.

The checker is replaced by :class:`FakeCheckRunner` (scripted LTS verdicts) or, for the process
layer, by a stub ``tools/check.sh`` written into a temporary LTS-shaped directory.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from harnesslab.domains.lean.llm import FakeLLMClient, fake_response
from harnesslab.domains.lean_lts import create_adapter
from harnesslab.domains.lean_lts import prompts as lts_prompts
from harnesslab.domains.lean_lts import tasks as lts_tasks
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
    Attempt,
    AttemptStatus,
    Config,
    RunContext,
    VerdictStatus,
    VerifyContext,
)
from harnesslab.study.runner import HarnessError

MODEL = "claude-opus-5-5"


@pytest.fixture(autouse=True)
def fixture_catalogue_is_not_pinned(monkeypatch):
    """The fixture catalogue is not the pinned one: snapshots of it skip the data pins (one
    test below puts them back)."""
    monkeypatch.setattr(lts_tasks, "DATA_PINS", None)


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


@pytest.mark.parametrize(
    "split_ids",
    [{"dev": ("Val.asks",), "held": ()}, {"dev": ("Toy.toy_true",), "held": ("Val.asks",)}],
)
def test_a_split_with_a_value_problem_is_refused_before_anything_runs(tmp_path, split_ids):
    with pytest.raises(ValueError, match="asks for a value"):
        make_adapter(tmp_path, split_ids=split_ids)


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


def test_the_audit_finds_a_held_out_declaration_named_in_a_dev_prompt(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)  # dev Toy.toy_true, held-out Other.thm
    (dev,) = adapter.load_tasks(["Toy.toy_true"])
    named = dev.model_copy(
        update={"data": {**dev.data, "informal": "This follows from Other.thm, see there."}}
    )
    problems = adapter.audit_split([named], ["Other.thm"])
    assert problems == ["dev Toy.toy_true's prompt names held-out declaration Other.thm"]
    source = dev.model_copy(
        update={"data": {**dev.data, "source": dev.data["source"] + "\n-- uses Other.thm\n"}}
    )
    assert adapter.audit_split([source], ["Other.thm"])


def test_the_audit_finds_a_held_out_problem_that_no_longer_loads(tmp_path):
    adapter, _, _ = make_adapter(tmp_path)
    (tmp_path / "fc" / OTHER).write_text(OTHER_SOURCE + "-- edited\n", encoding="utf-8")
    problems = adapter.audit_split(adapter.load_tasks(["Toy.toy_true"]), ["Other.thm"])
    assert len(problems) == 1 and "held-out Other.thm cannot be loaded" in problems[0]


def test_kinds_follow_lts_and_solved_problems_are_tagged():
    assert lts_tasks.lts_kind({"id": "Erdos1.erdos_1", "kind": "open", "erdosState": "proved"}) == (
        "known"
    )
    assert (
        lts_tasks.lts_kind({"id": "E.x", "kind": "open", "erdosState": "solved (2020)"}) == "known"
    )
    assert lts_tasks.lts_kind({"id": "E.x", "kind": "open", "erdosState": "open"}) == "open"
    variant = {"id": "Erdos1.variants.weak", "kind": "open", "erdosState": "proved"}
    assert lts_tasks.lts_kind(variant) == "open"  # lint leaves variants alone
    assert lts_tasks.lts_kind({"id": "W.x", "kind": "warmup"}) == "warmup"


def test_a_settled_open_problem_is_known_in_the_snapshot_and_the_prompt(tmp_path):
    lts, fc = make_workspace(tmp_path)
    catalog_path = lts / "data" / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    for item in catalog["problems"]:
        if item["id"] == "Toy.toy_other":
            item["erdosState"] = "disproved"
    catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
    path, snapshot = make_split(tmp_path, lts, fc, dev=("Toy.toy_other",))
    (problem,) = [p for p in snapshot["problems"] if p["id"] == "Toy.toy_other"]
    assert problem["kind"] == "known" and problem["catalogue_kind"] == "open"
    entries, _, _ = load_split(path)
    task = lts_tasks.make_task(entries["Toy.toy_other"], fc, {})
    assert "known" in task.tags and "open" not in task.tags
    assert lts_prompts.KIND_TEXT["known"] in lts_prompts.problem_text(task.data)
    # some were disproved: the text must not say which way
    assert "disproved" in lts_prompts.KIND_TEXT["known"]
    assert "result" not in lts_prompts.KIND_TEXT["known"]


def test_a_problem_lts_had_solved_is_tagged(tmp_path):
    lts, fc = make_workspace(tmp_path)
    path, snapshot = make_split(tmp_path, lts, fc)
    entries, _, _ = load_split(path)
    entry = entries["Toy.toy_true"]
    solved = lts_tasks.SplitEntry(entry.id, entry.role, {**entry.entry, "lts_proof_at_pin": True})
    task = lts_tasks.make_task(solved, fc, {})
    assert task.tags == ("dev", "warmup", "solved_on_lts")
    assert "no proof or disproof is known" not in lts_prompts.KIND_TEXT["open"]


def test_a_snapshot_needs_the_pinned_catalogue_and_a_split_checks_it(tmp_path, monkeypatch):
    lts, fc = make_workspace(tmp_path)
    monkeypatch.setattr(lts_tasks, "DATA_PINS", lts_tasks.DATA_PINS_PINNED)
    with pytest.raises(ValueError, match="not the pinned checkouts"):
        build_snapshot(lts, fc)
    fixture_pins = {
        "catalog_sha256": ("data/catalog.json", sha256_of(lts / "data" / "catalog.json")),
        "placeholders_sha256": (
            "data/placeholders.json",
            sha256_of(lts / "data" / "placeholders.json"),
        ),
    }
    monkeypatch.setattr(lts_tasks, "DATA_PINS", fixture_pins)
    path, _ = make_split(tmp_path, lts, fc)
    assert load_split(path)
    other = {**fixture_pins, "catalog_sha256": ("data/catalog.json", "0" * 64)}
    monkeypatch.setattr(lts_tasks, "DATA_PINS", other)
    with pytest.raises(ValueError, match="catalog_sha256"):
        load_split(path)


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_a_workspace_off_the_pins_is_refused(tmp_path):
    lts, fc = make_workspace(tmp_path)
    split, _ = make_split(tmp_path, lts, fc)
    with pytest.raises(ValueError, match="lean-lts workspace: .*tools/check.sh is missing"):
        create_adapter(
            {"lts_root": str(lts), "fc_dir": str(fc), "split": str(split), "lake": "/usr/bin/true"},
            tmp_path / "study",
            client=FakeLLMClient([]),
        )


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
        (_run(outcome="stuck"), VerdictStatus.UNVERIFIABLE, "survived every kill"),
        (_run({"verdict": "maybe"}), VerdictStatus.UNVERIFIABLE, "unknown verdict"),
        (
            _run(rejected("does not compile (exit 137: killed)")),
            VerdictStatus.UNVERIFIABLE,
            "Lean was killed",
        ),
        (_run(rejected("does not compile (exit 3)")), VerdictStatus.FAIL, "exit 3"),
        (_run(rejected("timeout: over 30 minutes")), VerdictStatus.FAIL, "over 30 minutes"),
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


SURVIVOR = """#!/usr/bin/env bash
echo $$ > "$OMA_FC/sid"
sleep 37.5 &
sleep 37.5
"""


async def test_a_check_whose_processes_survive_the_kills_breaks_the_runner(tmp_path, monkeypatch):
    from harnesslab.domains.lean_lts import checker as lts_checker

    lts, fc = _stub_lts(tmp_path, SURVIVOR)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    kill_all = lts_checker._kill_session

    def leader_only(sid):  # stands in for processes that SIGKILL cannot stop (stuck in I/O)
        with contextlib.suppress(ProcessLookupError):
            os.kill(sid, signal.SIGKILL)

    monkeypatch.setattr(lts_checker, "_kill_session", leader_only)
    monkeypatch.setattr(lts_checker, "REAP_S", 1.0)
    sessions: list[int] = []
    try:
        run = await asyncio.wait_for(
            runner.check("Toy.toy_true", GOOD_FILE, timeout_s=1), timeout=15
        )
        sessions.append(int((fc / "sid").read_text()))
        (fc / "sid").unlink()
        # the survivors still hold check.sh's stderr: the check returns all the same
        assert run.outcome == "stuck" and run.duration_s < 10
        assert run.error.startswith("after timeout") and runner.broken == run.error
        again = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=1)
        assert again.outcome == "stuck" and again.error == runner.broken
        assert not (fc / "sid").exists()  # check.sh never ran again
    finally:
        if (fc / "sid").exists():
            sessions.append(int((fc / "sid").read_text()))
        for sid in sessions:
            kill_all(sid)


async def test_a_child_left_behind_by_check_sh_neither_delays_nor_changes_the_verdict(tmp_path):
    lingering = STUB_CHECK.replace(
        "echo 'check", 'sleep 37.25 &\necho $! > "$OMA_FC/child"\necho \'check'
    )
    lts, fc = _stub_lts(tmp_path, lingering)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    run = await asyncio.wait_for(runner.check("Toy.toy_true", GOOD_FILE, timeout_s=20), timeout=25)
    assert run.outcome == "verdict" and run.verdict["verdict"] == "accepted"
    assert run.duration_s < 10 and not _alive(int((fc / "child").read_text()))


async def test_a_broken_runner_starts_no_further_check(tmp_path):
    lts, fc = _stub_lts(tmp_path, STUB_CHECK)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    runner.broken = "after timeout: a process of the check survived 30 s of kills"
    run = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=30)
    assert run.outcome == "stuck" and run.error == runner.broken
    assert not list(fc.glob("env.*"))  # check.sh never ran


async def test_the_runner_refuses_an_unsafe_problem_id(tmp_path):
    lts, fc = _stub_lts(tmp_path, STUB_CHECK)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    run = await runner.check("../../etc/x", GOOD_FILE, timeout_s=30)
    assert run.outcome == "error" and "unsafe problem id" in run.error


def _alive(pid: int) -> bool:
    """Whether ``pid`` runs (a zombie, killed and waiting to be reaped, does not)."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat[stat.rfind(")") + 2] not in "ZX"


# check.sh runs Lake and Lean under GNU timeout, which moves them to a process group of their own
# (setpgid): killing check.sh's group alone would leave them running.
TIMEOUT_CHILD = """#!/usr/bin/env bash
timeout 60 {command} &
echo $! > "$OMA_FC/child"
wait
"""


async def test_a_check_over_the_time_limit_is_killed_with_every_process_of_its_session(tmp_path):
    lts, fc = _stub_lts(
        tmp_path, TIMEOUT_CHILD.format(command=f"{sys.executable} -c 'import time; time.sleep(60)'")
    )
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=None)
    started = time.monotonic()
    run = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=1)
    # a survivor would hold check.sh's pipes open, and the check would wait for it
    assert time.monotonic() - started < 15
    assert run.outcome == "timeout" and run.verdict is None
    child = int((fc / "child").read_text())  # GNU timeout, in its own process group
    assert os.getpgid(child) != child if _alive(child) else True
    assert not _alive(child)
    assert not [
        p for p in Path("/proc").iterdir() if p.name.isdigit() and _cmd_has(p, "time.sleep(60)")
    ]


def _cmd_has(proc: Path, needle: str) -> bool:
    try:
        return needle in (proc / "cmdline").read_bytes().decode(errors="replace") and _alive(
            int(proc.name)
        )
    except OSError:
        return False


async def test_a_check_over_the_memory_cap_is_killed_with_every_process_of_its_session(tmp_path):
    hog = f"{sys.executable} -c 'import time; b = bytearray(400 * 2**20); time.sleep(59)'"
    lts, fc = _stub_lts(tmp_path, TIMEOUT_CHILD.format(command=hog))
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=1, memory_cap_mb=100)
    run = await runner.check("Toy.toy_true", GOOD_FILE, timeout_s=20)
    assert run.outcome == "memory" and run.peak_rss_mb > 100 and run.duration_s < 15
    assert not _alive(int((fc / "child").read_text()))
    assert not [
        p for p in Path("/proc").iterdir() if p.name.isdigit() and _cmd_has(p, "time.sleep(59)")
    ]


async def test_at_most_workers_checks_run_and_an_exclusive_check_runs_alone(tmp_path):
    lts, fc = _stub_lts(tmp_path, STUB_CHECK.replace("echo 'check", "sleep 0.3\necho 'check"))
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=2, memory_cap_mb=None)
    events: list[tuple[str, bool, int]] = []
    original = runner._slot

    @contextlib.asynccontextmanager
    async def watched(exclusive):
        async with original(exclusive):
            events.append(("start", exclusive, runner.running))
            try:
                yield
            finally:
                events.append(("end", exclusive, runner.running))

    runner._slot = watched
    runs = await asyncio.gather(
        *(
            runner.check("Toy.toy_true", GOOD_FILE, timeout_s=30, exclusive=e)
            for e in (False, False, True, False, False)
        )
    )
    assert all(r.outcome == "verdict" for r in runs)
    assert runner.max_running == 2
    alone = events.index(("start", True, 1))
    assert events[alone + 1] == ("end", True, 1)  # nothing started while it ran


async def test_checks_queued_after_an_exclusive_check_do_not_overtake_it(tmp_path):
    # each file says how long its check takes; a slot frees up while the exclusive check waits
    sleepy = STUB_CHECK.replace(
        "echo 'check", 'S=$(sed -n "s/^-- sleep //p" "$ROOT/$1"); sleep "${S:-0}"\necho \'check'
    )
    lts, fc = _stub_lts(tmp_path, sleepy)
    runner = CheckScriptRunner(lts, fc, lake=Path("/usr/bin/true"), workers=2, memory_cap_mb=None)
    order: list[str] = []
    original = runner._slot

    @contextlib.asynccontextmanager
    async def watched(exclusive, name):
        async with original(exclusive):
            order.append(name)
            yield

    async def check(name, seconds, exclusive=False):
        runner._slot = lambda e: watched(e, name)
        text = f"-- sleep {seconds}\n{GOOD_FILE}"
        return await runner.check("Toy.toy_true", text, timeout_s=30, exclusive=exclusive)

    runs = await asyncio.gather(
        check("long", 1.0),
        check("short", 0.1),
        check("alone", 0, True),
        check("c", 0),
        check("d", 0),
    )
    assert all(r.outcome == "verdict" for r in runs)
    assert order == ["long", "short", "alone", "c", "d"]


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


def test_every_fixed_text_the_model_sees_is_hashed():
    texts = lts_prompts.static_texts()
    for note in lts_prompts.ROUND_NOTES.values():
        assert note in texts["round_notes"]
    for text in (lts_prompts.FEEDBACK, lts_prompts.FEEDBACK_TIMEOUT, lts_prompts.FEEDBACK_MEMORY):
        assert text in texts["feedback"]
    assert texts["plan_request"] == lts_prompts.PLAN_REQUEST
    for reason in lts_prompts.CHECK_REASONS.values():
        assert reason in texts["check_reasons"]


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
    plan_request = client.requests[0]["messages"][0]["content"]
    assert plan_request.endswith(lts_prompts.PLAN_REQUEST)
    assert "Write a complete Lean 4 file" not in plan_request  # a plan, not a file
    assert "Use norm_num." in client.requests[1]["messages"][0]["content"]
    assert "Write a complete Lean 4 file" in client.requests[1]["messages"][0]["content"]


async def test_a_refused_plan_is_counted_and_the_try_goes_on_without_it(tmp_path):
    refusal = fake_response("", stop_reason="refusal", refusal_category="cyber")
    adapter, client, _ = make_adapter(tmp_path, script=[refusal, file_reply(GOOD_FILE)])
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = Config(values={"planning": True, "feedback_rounds": 0, "retries": 1})
    attempt = await adapter.run(task, config, run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.COMPLETED and attempt.output["file"] == GOOD_FILE
    assert attempt.details["refusals"] == {"count": 1, "categories": {"cyber": 1}}
    assert attempt.details["plans"][0]["stop_reason"] == "refusal"
    assert "An informal plan" not in client.requests[1]["messages"][0]["content"]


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


async def test_an_in_loop_memory_cap_is_feedback_not_a_crash(tmp_path):
    adapter, client, _ = make_adapter(
        tmp_path,
        script=[file_reply(GOOD_FILE), file_reply(GOOD_FILE)],
        checks=[CheckRun(outcome="memory", duration_s=5.0, peak_rss_mb=9000.0)],
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.COMPLETED and attempt.error is None
    assert lts_prompts.FEEDBACK_MEMORY in client.requests[1]["messages"][0]["content"]
    assert attempt.details["rounds"][0]["inloop"]["outcome"] == "memory"


class _QueuedRunner(FakeCheckRunner):
    """Each check first waits ``queue_s`` for a slot, as behind other attempts' checks."""

    queue_s = 0.6

    async def check(self, problem_id, text, *, timeout_s, exclusive=False):
        await asyncio.sleep(self.queue_s)
        run = await super().check(problem_id, text, timeout_s=timeout_s, exclusive=exclusive)
        return dataclasses.replace(run, wait_s=self.queue_s)


async def test_waiting_for_a_checker_slot_does_not_use_the_attempt_s_time(tmp_path):
    lts, fc = make_workspace(tmp_path)
    split, _ = make_split(tmp_path, lts, fc)
    client = FakeLLMClient([file_reply(GOOD_FILE), file_reply(GOOD_FILE)])
    adapter = create_adapter(
        {
            "lts_root": str(lts),
            "fc_dir": str(fc),
            "split": str(split),
            "selfcheck": False,
            "max_attempt_seconds": 0.5,  # less than the wait for the slot
        },
        tmp_path / "study",
        client=client,
        runner=_QueuedRunner([rejected()]),
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.COMPLETED and len(client.requests) == 2
    assert attempt.details["rounds"][0]["inloop"]["wait_seconds"] == 0.6
    assert attempt.details["check_wait_seconds"] == 0.6


async def test_a_file_whose_lean_was_killed_is_checked_again_alone(tmp_path):
    killed = rejected("does not compile (exit 137: killed)")
    adapter, _, runner = make_adapter(
        tmp_path, script=[file_reply(GOOD_FILE)], checks=[killed, accepted()]
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = Config(values={"planning": False, "feedback_rounds": 0, "retries": 1})
    attempt = await adapter.run(task, config, run_ctx(tmp_path))
    verdict = await adapter.verify(task, attempt, verify_ctx(tmp_path))
    assert verdict.status == VerdictStatus.PASS
    assert [r["exclusive"] for r in runner.requests] == [False, True]
    first = verdict.details["solo_retry"]
    assert first["first_reason"] == "does not compile (exit 137: killed)"
    assert first["first_check_seconds"] == 1.0 and "unsolved goals" in first["first_log_tail"]
    assert verdict.duration_s == 2.0  # both checks
    again, _, _ = make_adapter(
        tmp_path / "again", script=[file_reply(GOOD_FILE)], checks=[killed, killed]
    )
    attempt = await again.run(task, config, run_ctx(tmp_path))
    verdict = await again.verify(task, attempt, verify_ctx(tmp_path))
    assert verdict.status == VerdictStatus.UNVERIFIABLE and "Lean was killed" in verdict.reason


@pytest.mark.parametrize("killed_first", [False, True])
async def test_a_stuck_final_check_is_a_harness_error_not_a_verdict(tmp_path, killed_first):
    stuck = CheckRun(outcome="stuck", error="after timeout: a process of the check survived")
    checks = [rejected("does not compile (exit 137: killed)"), stuck] if killed_first else [stuck]
    adapter, _, _ = make_adapter(tmp_path, script=[file_reply(GOOD_FILE)], checks=checks)
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = Config(values={"planning": False, "feedback_rounds": 0, "retries": 1})
    attempt = await adapter.run(task, config, run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.COMPLETED
    with pytest.raises(HarnessError, match="checker is broken"):
        await adapter.verify(task, attempt, verify_ctx(tmp_path))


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


async def test_the_cost_bound_covers_a_problem_larger_than_the_context_limit(tmp_path):
    lts, fc = make_workspace(tmp_path)
    big = TOY_SOURCE + "\n/-\n" + "A long docstring. " * 4000 + "\n-/\n"  # ~72,000 chars
    (fc / TOY).write_text(big, encoding="utf-8")
    split, _ = make_split(tmp_path, lts, fc)
    client = FakeLLMClient([file_reply(GOOD_FILE)], max_tokens=64)
    adapter = create_adapter(
        {
            "lts_root": str(lts),
            "fc_dir": str(fc),
            "split": str(split),
            "selfcheck": False,
            "context_limit_tokens": 1,  # the problem alone is far over the limit
            "max_tokens": 64,
        },
        tmp_path / "study",
        client=client,
        runner=FakeCheckRunner([]),
    )
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = Config(values={"planning": False, "feedback_rounds": 0, "retries": 1})
    bound = adapter.max_attempt_cost_usd(config)
    attempt = await adapter.run(task, config, run_ctx(tmp_path, cost_limit=bound))
    assert attempt.status == AttemptStatus.COMPLETED and len(client.requests) == 1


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
        [CheckRun(outcome="memory"), accepted(), rejected()],  # the control cannot be checked
    ],
)
async def test_a_failed_self_check_makes_every_attempt_unavailable(tmp_path, monkeypatch, checks):
    adapter, client, runner = _with_control(tmp_path, monkeypatch, checks)
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    for _ in range(2):  # the first failure is final: no second self-check, no model call
        attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
        assert attempt.status == AttemptStatus.UNAVAILABLE
        assert "self-check failed" in attempt.error and attempt.usage.cost_usd == 0.0
    used = len(runner.requests)
    attempt = Attempt(
        task_id=task.id,
        config_hash=adapter.baseline_config().config_hash,
        repetition=0,
        status=AttemptStatus.ERROR,
        output={"file": GOOD_FILE},
    )
    with pytest.raises(HarnessError, match="self-check failed"):
        await adapter.verify(task, attempt, verify_ctx(tmp_path))
    assert client.requests == [] and len(runner.requests) == used


async def test_a_changed_control_proof_stops_the_self_check(tmp_path, monkeypatch):
    adapter, client, runner = _with_control(tmp_path, monkeypatch, [])
    (tmp_path / "lts" / "proofs" / "Toy.toy_true.lean").write_text("changed\n", encoding="utf-8")
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.UNAVAILABLE and "has changed" in attempt.error
    assert runner.requests == [] and client.requests == []


async def test_the_core_stops_on_a_failed_self_check_and_charges_nothing(tmp_path, monkeypatch):
    from harnesslab.study.budget import Budget
    from harnesslab.study.runner import Cell, run_cells
    from harnesslab.study.store import StudyStore

    adapter, client, _ = _with_control(tmp_path, monkeypatch, [rejected("lint: missing")])
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    config = adapter.baseline_config()
    cells = [Cell(task=task, config=config, repetition=r, stage="s") for r in range(3)]
    store = StudyStore(tmp_path / "records")
    budget = Budget(max_cost_usd=10.0)
    with store.locked():
        with pytest.raises(HarnessError, match="unavailable: the LTS checker self-check failed"):
            await run_cells(
                adapter,
                store,
                study="fixture",
                phase="dev",
                cells=cells,
                budget=budget,
                parallelism=1,
                keep_artifacts=False,
            )
        records = store.records("dev")
    assert len(records) == 1  # the phase stopped at the first cell
    (record,) = records
    assert record["harness_error"].startswith("unavailable: ") and record["verdict"] is None
    assert record["charged_usd"] == 0.0 and budget.spent_usd == 0.0
    assert client.requests == []


async def test_a_stuck_check_makes_the_attempt_unavailable_and_stops_verdicts(tmp_path):
    stuck = CheckRun(outcome="stuck", error="after timeout: a process of the check survived")
    adapter, client, runner = make_adapter(tmp_path, script=[file_reply(GOOD_FILE)], checks=[stuck])
    (task,) = adapter.load_tasks(["Toy.toy_true"])
    attempt = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert attempt.status == AttemptStatus.UNAVAILABLE and "checker is broken" in attempt.error
    assert len(client.requests) == 1 and attempt.usage.cost_usd > 0  # what it spent is kept
    with pytest.raises(HarnessError, match="checker is broken"):
        await adapter.verify(task, attempt, verify_ctx(tmp_path))
    again = await adapter.run(task, adapter.baseline_config(), run_ctx(tmp_path))
    assert again.status == AttemptStatus.UNAVAILABLE and len(client.requests) == 1
    assert len(runner.requests) == 1
