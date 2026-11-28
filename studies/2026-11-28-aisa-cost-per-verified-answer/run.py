"""Run one phase of the study: every (configuration, question, repetition) not yet recorded.

    uv run python run.py practice                     # pipeline check, practice questions only
    uv run python run.py search                       # all configurations, search split
    uv run python run.py holdout                      # frozen winner and baseline, held-out split

Runs are appended to ``runs/<phase>.jsonl`` as they finish, so an interrupted phase resumes where
it stopped. Every paid call is logged in ``runs/ledger.jsonl`` and counted against ``CAP_USD``;
the phase stops starting runs before the cap could be passed.
"""

from __future__ import annotations

import argparse
import json
import random
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import agent
import verify
from aisa import BudgetExceeded, Ledger, RateLimited, balance_usd

STUDY = Path(__file__).resolve().parent
RUNS = STUDY / "runs"
CAP_USD = 8.00
SEED = 20261128
REPS = {"practice": 1, "search": 2, "holdout": 2}


def load_questions(phase: str) -> list[dict]:
    if phase == "practice":
        return json.loads((STUDY / "practice.json").read_text())
    return [q for q in json.loads((STUDY / "questions.json").read_text()) if q["split"] == phase]


def phase_configs(phase: str, chosen: list[str] | None) -> list[str]:
    if chosen:
        unknown = [c for c in chosen if c not in agent.BY_KEY]
        if unknown:
            raise SystemExit(f"unknown configurations: {unknown}")
        return chosen
    if phase == "holdout":
        frozen = json.loads((STUDY / "results" / "frozen.json").read_text())
        return frozen["holdout_configs"]
    return [c.key for c in agent.CONFIGS]


def done_keys(path: Path) -> set[tuple[str, str, int]]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            out.add((r["config"], r["question_id"], r["rep"]))
    return out


def run_one(config_key: str, question: dict, rep: int, phase: str, ledger: Ledger) -> dict:
    config = agent.BY_KEY[config_key]
    tag = f"{phase}:{config_key}:{question['id']}:{rep}"
    started = time.monotonic()
    outcome = agent.answer(config, question["question"], ledger, tag)
    wall = time.monotonic() - started
    check = verify.check(question["id"], question["unit"], outcome.text)
    return {
        "phase": phase,
        "config": config_key,
        "question_id": question["id"],
        "family": question["family"],
        "rep": rep,
        "verdict": check["verdict"],
        "parsed": check["parsed"],
        "answer_line": check["answer_line"],
        "cost_usd": outcome.cost_usd,
        "cost_known": all(c.cost_usd is not None for c in outcome.calls),
        "wall_s": round(wall, 3),
        "calls": [c.to_dict() for c in outcome.calls],
        "error": outcome.error,
        "trace": outcome.trace,
        "reply": (outcome.text or "")[-1500:],
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def summarize(path: Path) -> None:
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    by: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by[r["config"]].append(r)
    print(f"\n{'configuration':<32}{'runs':>5}{'correct':>9}{'wrong':>7}{'abst':>6}{'none':>6}"
          f"{'$/run':>10}{'$/correct':>11}")
    for key in sorted(by, key=lambda k: -sum(r["verdict"] == "correct" for r in by[k])):
        group = by[key]
        counts = Counter(r["verdict"] for r in group)
        cost = sum(r["cost_usd"] for r in group)
        per_correct = cost / counts["correct"] if counts["correct"] else float("inf")
        print(f"{key:<32}{len(group):>5}{counts['correct']:>9}{counts['wrong']:>7}"
              f"{counts['abstained']:>6}{counts['no_answer']:>6}{cost / len(group):>10.5f}"
              f"{per_correct:>11.5f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("phase", choices=sorted(REPS))
    parser.add_argument("--configs", nargs="*")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--max-rounds", type=int, default=6, help="retry rounds for rate limits")
    args = parser.parse_args()

    questions = load_questions(args.phase)
    configs = phase_configs(args.phase, args.configs)
    out_path = RUNS / f"{args.phase}.jsonl"
    RUNS.mkdir(exist_ok=True)
    ledger = Ledger(RUNS / "ledger.jsonl", CAP_USD)
    pending = [
        (c, q, rep)
        for c in configs
        for q in questions
        for rep in range(1, REPS[args.phase] + 1)
        if (c, q["id"], rep) not in done_keys(out_path)
    ]
    random.Random(f"{SEED}:{args.phase}").shuffle(pending)
    start_balance = balance_usd()
    print(f"{args.phase}: {len(pending)} runs pending over {len(configs)} configurations and "
          f"{len(questions)} questions; study spend so far ${ledger.spent_usd:.4f} of "
          f"${CAP_USD:.2f}; AIsa balance ${start_balance:.6f}")

    write_lock = threading.Lock()
    stop = threading.Event()
    for round_number in range(1, args.max_rounds + 1):
        deferred, waits = [], []
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = {}
            for task in pending:
                if stop.is_set():
                    break
                futures[pool.submit(run_one, *task, args.phase, ledger)] = task
            for future in as_completed(futures):
                task = futures[future]
                try:
                    record = future.result()
                except RateLimited as limited:
                    deferred.append(task)
                    waits.append(limited.wait_s)
                    continue
                except BudgetExceeded as exceeded:
                    stop.set()
                    print(f"stopping: {exceeded}")
                    continue
                except Exception as exc:  # a bug in this harness, not the configuration's failure
                    print(f"not recorded, retry after a fix: {task[0]} {task[1]['id']} rep "
                          f"{task[2]}: {type(exc).__name__}: {exc}")
                    continue
                with write_lock, out_path.open("a") as handle:
                    handle.write(json.dumps(record) + "\n")
        if stop.is_set() or not deferred:
            break
        wait = min(max(waits) if waits else 60.0, 900.0)
        print(f"round {round_number}: {len(deferred)} runs rate-limited; waiting {wait:.0f}s")
        time.sleep(wait)
        pending = deferred

    end_balance = balance_usd()
    print(f"AIsa balance ${start_balance:.6f} -> ${end_balance:.6f} "
          f"(charged ${start_balance - end_balance:.6f} this phase); ledger total "
          f"${ledger.spent_usd:.6f}")
    if out_path.exists():
        summarize(out_path)


if __name__ == "__main__":
    main()
