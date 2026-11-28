"""Analyse the study: tables, the selection rule, the held-out comparison and the charts.

    uv run python analyze.py search     # table and Pareto front; writes results/frozen.json
    uv run python analyze.py holdout    # paired comparison on the held-out split
    uv run python analyze.py report     # results/summary.json, results/tables.md, charts

Paired statistics come from Harness Lab itself (``harnesslab.experiments.stats``): a task-level
bootstrap of the mean difference and an exact sign test, with Harness Lab's verdict rule.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import agent

from harnesslab.experiments.stats import bootstrap_mean_diff, exact_sign_test, verdict_for

STUDY = Path(__file__).resolve().parent
RUNS = STUDY / "runs"
RESULTS = STUDY / "results"
MIN_TASKS = 5
VERDICTS = ("correct", "wrong", "abstained", "no_answer")
LABELS = {
    "closed-book/qwen-flash": "No data · qwen-flash",
    "closed-book/qwen3.7-flash": "No data · qwen3.7-flash",
    "brave/qwen-flash": "Brave · qwen-flash",
    "brave/qwen3.7-flash": "Brave · qwen3.7-flash",
    "tavily-basic/qwen-flash": "Tavily basic · qwen-flash",
    "tavily-basic/qwen3.7-flash": "Tavily basic · qwen3.7-flash",
    "tavily-advanced/qwen3.7-flash": "Tavily advanced · qwen3.7-flash",
    "exa/qwen3.7-flash": "Exa search · qwen3.7-flash",
    "querit/qwen3.7-flash": "Querit · qwen3.7-flash",
    "structured/qwen-flash": "FRED + Financial Datasets · qwen-flash",
    "structured/qwen3.7-flash": "FRED + Financial Datasets · qwen3.7-flash",
    "sonar": "Perplexity Sonar",
    "exa-answer": "Exa Answer",
}


def load(phase: str) -> list[dict]:
    path = RUNS / f"{phase}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(rows: list[dict]) -> list[dict]:
    by: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by[row["config"]].append(row)
    out = []
    for key, group in by.items():
        counts = Counter(r["verdict"] for r in group)
        cost = sum(r["cost_usd"] for r in group)
        walls = sorted(r["wall_s"] for r in group)
        out.append(
            {
                "config": key,
                "label": LABELS.get(key, key),
                "runs": len(group),
                **{v: counts.get(v, 0) for v in VERDICTS},
                "accuracy": counts.get("correct", 0) / len(group),
                "wrong_rate": counts.get("wrong", 0) / len(group),
                "cost_total_usd": round(cost, 6),
                "cost_per_run_usd": cost / len(group),
                "cost_per_correct_usd": cost / counts["correct"] if counts.get("correct") else None,
                "latency_p50_s": statistics.median(walls),
                "latency_p90_s": walls[min(len(walls) - 1, int(0.9 * len(walls)))],
                "unknown_cost_runs": sum(1 for r in group if not r["cost_known"]),
            }
        )
    return sorted(out, key=lambda r: (-r["accuracy"], r["cost_per_run_usd"]))


def pareto(rows: list[dict]) -> list[str]:
    """Configurations no other configuration beats on both accuracy and cost per run."""
    front = []
    for a in rows:
        dominated = any(
            b["accuracy"] >= a["accuracy"]
            and b["cost_per_run_usd"] <= a["cost_per_run_usd"]
            and (b["accuracy"] > a["accuracy"] or b["cost_per_run_usd"] < a["cost_per_run_usd"])
            for b in rows
        )
        if not dominated:
            front.append(a["config"])
    return front


def select(rows: list[dict], baseline: str) -> dict:
    """The pre-registered rule from PROTOCOL.md."""
    by = {r["config"]: r for r in rows}
    bar = by[baseline]["accuracy"]
    eligible = [r for r in rows if r["accuracy"] >= bar and r["cost_per_correct_usd"] is not None]
    winner = min(eligible, key=lambda r: (r["cost_per_correct_usd"], -r["accuracy"],
                                          r["latency_p50_s"]))
    most_accurate = max(rows, key=lambda r: (r["accuracy"], -r["cost_per_run_usd"]))
    return {
        "baseline": baseline,
        "baseline_accuracy": bar,
        "eligible": [r["config"] for r in eligible],
        "winner": winner["config"],
        "most_accurate": most_accurate["config"],
    }


def per_family(rows: list[dict]) -> dict[str, dict[str, float]]:
    cells: dict[tuple[str, str], list[int]] = defaultdict(list)
    for r in rows:
        family = r["family"].replace("tenk_revenue", "tenk").replace("tenk_net_income", "tenk")
        cells[(r["config"], family)].append(1 if r["verdict"] == "correct" else 0)
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for (config, family), hits in cells.items():
        out[config][family] = sum(hits) / len(hits)
    return out


def paired(rows: list[dict], a: str, b: str) -> dict:
    """B against A, paired by question, repetitions averaged within a question."""
    acc: dict[tuple[str, str], list[float]] = defaultdict(list)
    cost: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in rows:
        if r["config"] in (a, b):
            acc[(r["config"], r["question_id"])].append(1.0 if r["verdict"] == "correct" else 0.0)
            cost[(r["config"], r["question_id"])].append(r["cost_usd"])
    questions = sorted({q for (_, q) in acc if (a, q) in acc and (b, q) in acc})
    acc_diffs = [statistics.fmean(acc[(b, q)]) - statistics.fmean(acc[(a, q)]) for q in questions]
    cost_diffs = [statistics.fmean(cost[(b, q)]) - statistics.fmean(cost[(a, q)]) for q in questions]
    acc_interval = bootstrap_mean_diff(acc_diffs, seed=0)
    cost_interval = bootstrap_mean_diff(cost_diffs, seed=0)
    wins = sum(1 for d in acc_diffs if d > 1e-9)
    losses = sum(1 for d in acc_diffs if d < -1e-9)

    def totals(config: str) -> dict:
        runs = [r for r in rows if r["config"] == config and r["question_id"] in questions]
        correct = sum(1 for r in runs if r["verdict"] == "correct")
        spend = sum(r["cost_usd"] for r in runs)
        return {"runs": len(runs), "correct": correct, "accuracy": correct / len(runs),
                "wrong": sum(1 for r in runs if r["verdict"] == "wrong"),
                "cost_total_usd": spend, "cost_per_run_usd": spend / len(runs),
                "cost_per_correct_usd": spend / correct if correct else None,
                "latency_p50_s": statistics.median(r["wall_s"] for r in runs)}

    return {
        "a": a,
        "b": b,
        "questions": len(questions),
        "a_totals": totals(a),
        "b_totals": totals(b),
        "accuracy_diff": acc_interval.model_dump() if acc_interval else None,
        "accuracy_verdict": verdict_for(acc_interval, len(questions), MIN_TASKS),
        "wins": wins,
        "losses": losses,
        "ties": len(questions) - wins - losses,
        "sign_test_p": exact_sign_test(wins, losses),
        "cost_per_question_diff_usd": cost_interval.model_dump() if cost_interval else None,
        # Harness Lab's verdict reads a positive difference as "better"; for cost, lower is better.
        "cost_verdict": {"better": "costs more", "worse": "costs less"}.get(
            verdict_for(cost_interval, len(questions), MIN_TASKS),
            verdict_for(cost_interval, len(questions), MIN_TASKS)),
    }


def money(x: float | None, digits: int = 4) -> str:
    return "—" if x is None else f"${x:.{digits}f}"


def markdown_table(rows: list[dict], marks: dict[str, str]) -> str:
    lines = [
        "| Configuration | Runs | Correct | Wrong | Abstained | Failed | Accuracy | Cost per run "
        "| Cost per correct answer | Median latency |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        mark = marks.get(r["config"], "")
        lines.append(
            f"| {r['label']}{mark} | {r['runs']} | {r['correct']} | {r['wrong']} | "
            f"{r['abstained']} | {r['no_answer']} | {r['accuracy']:.0%} | "
            f"{money(r['cost_per_run_usd'], 5)} | {money(r['cost_per_correct_usd'], 5)} | "
            f"{r['latency_p50_s']:.1f} s |"
        )
    return "\n".join(lines)


def cmd_search() -> None:
    rows = load("search")
    n_search = sum(1 for q in json.loads((STUDY / "questions.json").read_text())
                   if q["split"] == "search")
    expected = len(agent.CONFIGS) * n_search * 2
    if len(rows) < expected:
        raise SystemExit(f"search phase incomplete: {len(rows)} of {expected} runs")
    summary = table(rows)
    choice = select(summary, agent.BASELINE)
    holdout = [agent.BASELINE, choice["winner"]]
    if choice["most_accurate"] not in holdout:
        holdout.append(choice["most_accurate"])
    frozen = {
        **choice,
        "holdout_configs": list(dict.fromkeys(holdout)),
        "pareto_front": pareto(summary),
        "search_runs_sha256": sha256(RUNS / "search.jsonl"),
        "frozen_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "frozen.json").write_text(json.dumps(frozen, indent=2) + "\n")
    (RESULTS / "search-table.json").write_text(json.dumps(summary, indent=2) + "\n")
    marks = {agent.BASELINE: " (baseline)", choice["winner"]: " (winner)"}
    print(markdown_table(summary, marks))
    print(json.dumps(frozen, indent=2))


def cmd_holdout() -> None:
    frozen = json.loads((RESULTS / "frozen.json").read_text())
    rows = load("holdout")
    comparisons = [paired(rows, frozen["baseline"], c) for c in frozen["holdout_configs"]
                   if c != frozen["baseline"]]
    (RESULTS / "holdout-comparisons.json").write_text(json.dumps(comparisons, indent=2) + "\n")
    print(markdown_table(table(rows), {frozen["baseline"]: " (baseline)",
                                       frozen["winner"]: " (winner)"}))
    for c in comparisons:
        d = c["accuracy_diff"]
        print(f"\n{c['b']} vs {c['a']} on {c['questions']} held-out questions: accuracy "
              f"{d['estimate']:+.1%} [{d['low']:+.1%}, {d['high']:+.1%}] -> {c['accuracy_verdict']}; "
              f"wins/losses/ties {c['wins']}/{c['losses']}/{c['ties']}, sign test p={c['sign_test_p']}")
        k = c["cost_per_question_diff_usd"]
        print(f"  cost per question {k['estimate']:+.5f} [{k['low']:+.5f}, {k['high']:+.5f}] -> "
              f"{c['cost_verdict']}; cost per correct {money(c['a_totals']['cost_per_correct_usd'], 5)}"
              f" -> {money(c['b_totals']['cost_per_correct_usd'], 5)}")


def endpoint_costs() -> list[dict]:
    """Settled cost per endpoint over every study call (practice, search and held-out)."""
    by: dict[str, list[float]] = defaultdict(list)
    failures: Counter = Counter()
    for line in (RUNS / "ledger.jsonl").read_text().splitlines():
        call = json.loads(line)
        endpoint = call["endpoint"]
        if call["status"] == 200 and call["cost_usd"] is not None:
            by[endpoint].append(call["cost_usd"])
        elif call["status"] != 200:
            failures[endpoint] += 1
    out = []
    for endpoint, costs in sorted(by.items()):
        out.append({"endpoint": endpoint, "calls": len(costs), "failed_calls": failures[endpoint],
                    "mean_usd": statistics.fmean(costs), "min_usd": min(costs),
                    "max_usd": max(costs)})
    return out


def charts(search: list[dict], search_rows: list[dict], frozen: dict,
           comparisons: list[dict]) -> None:
    """Charts in Annealab's palette; Chivo when CHART_FONT_DIR holds its TTF files."""
    import os

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    family = "DejaVu Sans"
    font_dir = os.environ.get("CHART_FONT_DIR")
    if font_dir and Path(font_dir).is_dir():
        for font in Path(font_dir).glob("*.ttf"):
            font_manager.fontManager.addfont(str(font))
        family = "Chivo"
    plt.rcParams.update({"font.family": family, "font.size": 11})
    ink, graphite, rule = "#11161d", "#465161", "#dde2e8"
    heat, other = "#f2661f", "#aab3bf"

    def color_of(config: str) -> str:
        if config == frozen["winner"]:
            return heat
        if config == frozen["baseline"]:
            return graphite
        return other

    def ranked_bars(rows: list[dict], path: str, title: str, height: float) -> None:
        rows = sorted(rows, key=lambda r: (r["accuracy"], -r["cost_per_run_usd"]))
        names = [LABELS.get(r["config"], r["config"]) + (
            "  (winner)" if r["config"] == frozen["winner"] else
            "  (baseline)" if r["config"] == frozen["baseline"] else "") for r in rows]
        colors = [color_of(r["config"]) for r in rows]
        fig, axes = plt.subplots(1, 2, figsize=(9.6, height), dpi=200, sharey=True,
                                 gridspec_kw={"width_ratios": [1, 1]})
        acc = [r["accuracy"] * 100 for r in rows]
        cpc = [(r["cost_per_correct_usd"] or 0) * 1000 for r in rows]
        axes[0].barh(names, acc, color=colors, height=0.62)
        axes[1].barh(names, cpc, color=colors, height=0.62)
        for y, (a, r) in enumerate(zip(acc, rows, strict=True)):
            axes[0].annotate(f"{a:.0f}%  ({r['correct']}/{r['runs']})", (a, y),
                             textcoords="offset points", xytext=(4, -3), fontsize=8, color=ink)
        for y, c in enumerate(cpc):
            axes[1].annotate(f"${c:.2f}", (c, y), textcoords="offset points", xytext=(4, -3),
                             fontsize=8, color=ink)
        axes[0].set_xlim(0, 125)
        axes[0].set_xticks(range(0, 101, 20))
        axes[1].set_xlim(0, max(cpc) * 1.25)
        axes[0].set_title("Verified accuracy", loc="left", fontsize=10, color=ink)
        axes[1].set_title("Cost per correct answer (US$ per 1,000)", loc="left", fontsize=10,
                          color=ink)
        for ax in axes:
            ax.grid(True, axis="x", color=rule, linewidth=0.8)
            ax.set_axisbelow(True)
            ax.tick_params(axis="y", labelsize=8.5, colors=ink, length=0)
            ax.tick_params(axis="x", labelsize=8, colors=graphite)
            for side in ("top", "right", "left"):
                ax.spines[side].set_visible(False)
            ax.spines["bottom"].set_color(rule)
        fig.suptitle(title, x=0.01, ha="left", fontsize=11, color=ink)
        fig.tight_layout()
        fig.savefig(RESULTS / f"{path}.png", facecolor="white")
        fig.savefig(RESULTS / f"{path}.svg", facecolor="white")
        plt.close(fig)

    n_questions = len({r["question_id"] for r in search_rows})
    ranked_bars(search, "search-accuracy-and-cost",
                f"Search split: {len(search)} setups, {n_questions} questions × 2 runs", 5.4)

    if comparisons:
        holdout_rows = table(load("holdout"))
        ranked_bars(holdout_rows, "holdout-accuracy-and-cost",
                    f"Held-out split: {comparisons[0]['questions']} questions the choice never "
                    "saw, 2 runs each", 2.6)


def cmd_report() -> None:
    frozen = json.loads((RESULTS / "frozen.json").read_text())
    search_rows, holdout_rows = load("search"), load("holdout")
    search = table(search_rows)
    holdout = table(holdout_rows) if holdout_rows else []
    comparisons = json.loads((RESULTS / "holdout-comparisons.json").read_text()) if (
        RESULTS / "holdout-comparisons.json").exists() else []
    ledger_total = sum(json.loads(x)["counted_usd"]
                       for x in (RUNS / "ledger.jsonl").read_text().splitlines() if x.strip())
    summary = {
        "frozen": frozen,
        "search": search,
        "search_by_family": per_family(search_rows),
        "holdout": holdout,
        "holdout_by_family": per_family(holdout_rows) if holdout_rows else {},
        "holdout_comparisons": comparisons,
        "endpoint_costs": endpoint_costs(),
        "ledger_total_usd": round(ledger_total, 6),
        "runs": {"search": len(search_rows), "holdout": len(holdout_rows)},
    }
    quotes = RESULTS / "quotes.json"
    if quotes.exists():
        summary["quotes"] = json.loads(quotes.read_text())
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    marks = {frozen["baseline"]: " (baseline)", frozen["winner"]: " (winner)"}
    tables = ["## Search split\n", markdown_table(search, marks)]
    if holdout:
        tables += ["\n\n## Held-out split\n", markdown_table(holdout, marks)]
    (RESULTS / "tables.md").write_text("\n".join(tables) + "\n")
    charts(search, search_rows, frozen, comparisons)
    print(json.dumps({k: summary[k] for k in ("ledger_total_usd", "runs")}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["search", "holdout", "report"])
    args = parser.parse_args()
    {"search": cmd_search, "holdout": cmd_holdout, "report": cmd_report}[args.step]()


if __name__ == "__main__":
    main()
