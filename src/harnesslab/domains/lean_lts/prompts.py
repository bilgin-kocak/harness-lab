"""Prompts of the file-mode prover: the model writes a whole Lean file, as an LTS contributor does.

The rules quoted to the model paraphrase ``tools/lint.py`` and ``tools/check.sh`` at the pinned
commit; the checker, not this text, decides. No problem's statement or name appears in the static
texts (``audit_split`` checks the held-out ones).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

SYSTEM = """You are an expert in Lean 4 and Mathlib. You write complete Lean 4 files that settle \
problems from a public catalogue of formalized mathematical conjectures. An automatic checker \
decides whether a file counts. Its rules:

- The first line is exactly `import <the problem's module>`. Only Mathlib imports may follow it.
- The file contains exactly one `theorem OMA.solution : type_of% @<declaration> := ...` (a proof) \
or exactly one `theorem OMA.disproof : ¬ (type_of% @<declaration>) := ...` (a disproof), and no \
other mention of `OMA.solution` or `OMA.disproof`. The declaration is not used anywhere else.
- Helper lemmas and definitions are allowed (theorem, lemma, def, abbrev, structure, inductive, \
instance, open, namespace, section, variable, universe).
- Not allowed anywhere outside comments: sorry, admit, axiom, native_decide, `decide := true`, \
unsafe, partial, opaque, implemented_by, extern, macro, syntax, elab, notation, infix, prefix, \
postfix, initialize, run_cmd, run_tac, attribute, meta, IO, simproc, `import Lean`, any command \
starting with `#` (such as #eval, #print or #check), and any double-quote character.
- Attributes: only `@[simp]` and `@[local simp]`. Options: only `set_option <name> <number> in` \
for maxHeartbeats, maxRecDepth, synthInstance.maxHeartbeats or synthInstance.maxSize.
- The checker compiles the file with Lean 4.33.1 and Mathlib, confirms that the theorem has \
exactly the catalogued type, and accepts only the axioms propext, Classical.choice and \
Quot.sound. It allows 30 minutes.

Many of these problems are open. Prove the statement, disprove it, or explain briefly why you \
cannot; never submit a file that you know does not settle the problem."""

PLANNER_SYSTEM = """You are an expert mathematician who also knows Lean 4 and Mathlib. The user \
shows you a problem and its formal statement. Write a short informal plan: whether you expect the \
statement to be true or false, the key idea, and the Mathlib results a Lean proof would use. Do \
not write Lean code."""

PROBLEM = """Problem: {title}
Kind: {kind_text}

Informal statement (from the catalogue):
{informal}

The formal statement is the declaration `{decl}` in the module `{module}` of the \
formal-conjectures library (file `{file}`, line {line}). The whole file:

```lean
{source}
```"""

FILE_REQUEST = """Write a complete Lean 4 file whose first line is `import {module}` and which \
contains either `theorem OMA.solution : type_of% @{decl} := ...` or \
`theorem OMA.disproof : ¬ (type_of% @{decl}) := ...`."""

PLAN_REQUEST = """Write an informal plan for this problem, as described. Do not write Lean code."""

KIND_TEXT = {
    "warmup": "a warm-up problem (a known result, a good first exercise)",
    "known": "settled in the literature (proved or disproved there), not yet in Lean here",
    "open": "catalogued as open (no proof or disproof was known when it was stated)",
}

PLAN_BLOCK = """An informal plan written earlier for this problem:
{plan}"""

ATTEMPT_BLOCK = """Earlier file {number} did not pass the checker.
```lean
{file}
```
{feedback}"""

NO_FILE_BLOCK = """Earlier reply {number} gave no file: {feedback}"""

# What a failed round adds to the next prompt (``AttemptNote.feedback``).
ROUND_NOTES = {
    "refusal": "the reply was declined ({category}).",
    "max_tokens": "the reply hit the output token limit.",
    "stop": "the reply stopped early ({stop_reason}).",
    "no_file": "the reply had no ```lean code block.",
    "too_long": "the file was longer than 512 KiB.",
}

# The checker's answer after a failed in-loop check, as a contributor would read it.
FEEDBACK = "Checker verdict: {verdict}. Reason: {reason}"
FEEDBACK_LOG = "\nLog (end):\n{log}"
FEEDBACK_LOG_CHARS = 3000
FEEDBACK_TIMEOUT = "the check did not finish in the time allowed for in-loop checks"
FEEDBACK_MEMORY = "the check used more memory than allowed"

# The verifier's own reasons (verdicts and, after an in-loop check, the model's feedback).
CHECK_REASONS = {
    "timeout": "the check did not finish within {timeout_s:g} s",
    "memory": "the check went over the memory cap of {memory_cap_mb:g} MB",
    "error": "the check could not start: {error}",
    "stuck": "a process of the check survived every kill",
    "no_verdict": "check.sh wrote no verdict (exit {returncode})",
    "killed": "Lean was killed, not judged: {reason}",
    "fault": "LTS checker fault: {reason}",
    "unknown": "unknown verdict {value!r}",
    "inconsistent": "accepted, but not as this task: {problems}",
}

CLOSING = "Reply with the complete file in a ```lean code block at the end of your answer."


def estimate_tokens(text: str) -> int:
    return (len(text) + 3) // 4


@dataclass(frozen=True)
class AttemptNote:
    number: int
    file: str | None
    feedback: str

    def render(self) -> str:
        if self.file is None:
            return NO_FILE_BLOCK.format(number=self.number, feedback=self.feedback)
        return ATTEMPT_BLOCK.format(number=self.number, file=self.file, feedback=self.feedback)


@dataclass(frozen=True)
class RoundPrompt:
    text: str
    estimated_tokens: int
    kept: tuple[str, ...]
    dropped: tuple[str, ...]


def problem_body(data: dict[str, Any]) -> str:
    """The problem as shown to the model: title, kind, informal statement and the whole source
    file of the formal statement."""
    return PROBLEM.format(
        title=data.get("title") or data["id"],
        kind_text=KIND_TEXT.get(str(data.get("kind")), str(data.get("kind"))),
        informal=(data.get("informal") or "(none given)").strip(),
        decl=data["decl"],
        module=data["module"],
        file=data["file"],
        line=data["line"],
        source=str(data["source"]).rstrip(),
    )


def problem_text(data: dict[str, Any]) -> str:
    """The problem and the request for a file (the start of every round's prompt)."""
    request = FILE_REQUEST.format(module=data["module"], decl=data["decl"])
    return problem_body(data) + "\n\n" + request


def plan_text(data: dict[str, Any]) -> str:
    """The planning call's message: the problem and the request for a plan (no file)."""
    return problem_body(data) + "\n\n" + PLAN_REQUEST


def build_round_prompt(
    *,
    problem: str,
    system: str,
    plan: str | None,
    attempts: Sequence[AttemptNote],
    limit_tokens: int,
) -> RoundPrompt:
    """The problem, the plan and as many of the latest failed attempts as fit the limit.

    The problem is always sent whole. The plan goes next if it fits, then failed attempts from
    the newest back; what does not fit is dropped (and recorded).
    """
    budget = (
        limit_tokens - estimate_tokens(system) - estimate_tokens(problem) - estimate_tokens(CLOSING)
    )
    kept: list[tuple[str, str]] = []
    dropped: list[str] = []
    if plan is not None:
        block = PLAN_BLOCK.format(plan=plan)
        if estimate_tokens(block) <= budget:
            kept.append(("plan", block))
            budget -= estimate_tokens(block)
        else:
            dropped.append("plan")
    notes: list[tuple[str, str]] = []
    full = False  # once an attempt does not fit, every older one is dropped too
    for note in reversed(attempts):
        block = note.render()
        label = f"attempt {note.number}"
        if not full and estimate_tokens(block) <= budget:
            notes.insert(0, (label, block))
            budget -= estimate_tokens(block)
        else:
            full = True
            dropped.append(label)
    parts = [problem, *(block for _, block in kept), *(block for _, block in notes), CLOSING]
    text = "\n\n".join(parts)
    return RoundPrompt(
        text=text,
        estimated_tokens=estimate_tokens(system) + estimate_tokens(text),
        kept=tuple(label for label, _ in (*kept, *notes)),
        dropped=tuple(dropped),
    )


def static_texts() -> dict[str, str]:
    """Every fixed text a prompt is built from (hashed into the provenance)."""
    return {
        "system": SYSTEM,
        "planner_system": PLANNER_SYSTEM,
        "problem": PROBLEM,
        "file_request": FILE_REQUEST,
        "plan_request": PLAN_REQUEST,
        "kind_text": "\n".join(f"{k}: {v}" for k, v in sorted(KIND_TEXT.items())),
        "plan_block": PLAN_BLOCK,
        "attempt_block": ATTEMPT_BLOCK,
        "no_file_block": NO_FILE_BLOCK,
        "closing": CLOSING,
        "round_notes": "\n".join(f"{k}: {v}" for k, v in sorted(ROUND_NOTES.items())),
        "feedback": "\n".join(
            (FEEDBACK, FEEDBACK_LOG, str(FEEDBACK_LOG_CHARS), FEEDBACK_TIMEOUT, FEEDBACK_MEMORY)
        ),
        "check_reasons": "\n".join(f"{k}: {v}" for k, v in sorted(CHECK_REASONS.items())),
    }
