# Cost per verified answer on AIsa

Annealab's case for the AIsa Ignition Program, second round. A research agent answers numeric
questions about US public companies and the US economy. Every data provider and both models are
reached through one AIsa key. The study asks which setup gives verified-correct answers at the
lowest cost per correct answer, and whether that choice holds on questions it was not chosen on.

| File | What it is |
| --- | --- |
| [`PROTOCOL.md`](PROTOCOL.md) | The pre-registered design, frozen before any study question ran, with one dated correction |
| [`REPORT.md`](REPORT.md) | Results, what we learned, and feedback for AIsa |
| [`questions.json`](questions.json) | The 48 questions the agent sees, with their split |
| [`key/answer_key.json`](key/answer_key.json) | The hidden answers, with source and tolerance for each |
| [`agent.py`](agent.py) | The agent and its 13 configurations |
| [`verify.py`](verify.py) | The deterministic checker (no model grades) and [`test_verify.py`](test_verify.py) |
| [`aisa.py`](aisa.py) | The AIsa client: settled cost per call, quotes, price caps, the spending ledger |
| [`run.py`](run.py), [`analyze.py`](analyze.py) | The runner (resumable, capped) and the analysis (Harness Lab's paired statistics) |
| [`runs/`](runs) | Every run (`search.jsonl`, `holdout.jsonl`, `practice.jsonl`) and every paid call (`ledger.jsonl`) |
| [`results/`](results) | The frozen winner, tables, comparisons, quotes and charts |

## This copy

This folder is a public snapshot of the study. It was run in Annealab's research archive, and
the commit hashes in [`REPORT.md`](REPORT.md) refer to that archive. Those commits are where the
protocol was committed before any study question ran, and where the winner was frozen before the
held-out check.

To check that the frozen files here are the ones that ran, compare their hashes with
[`freeze.json`](freeze.json). `PROTOCOL.md` matches the amended hash recorded under
`protocol_amendments`.

```bash
sha256sum questions.json key/answer_key.json agent.py verify.py run.py aisa.py build_questions.py
```

The answer key is public now, so an agent that searches the web could find these 48 answers. A
rerun meant to test untouched questions should draw new ones: change `SEED` and the date window
in `build_questions.py`.

## Reproduce

Python 3.12+ and [uv](https://docs.astral.sh/uv/), from the repository root:

```bash
uv sync
cd studies/2026-11-28-aisa-cost-per-verified-answer
uv run pytest -q test_verify.py
export AISAONE_KEY=...            # an AIsa API key; AISA_API_KEY also works
uv run python run.py practice     # 39 runs on three practice questions, about $0.30
uv run python run.py search       # 650 runs, about $4.50
uv run python analyze.py search   # writes results/frozen.json
uv run python run.py holdout      # the frozen winner, the baseline and the most accurate
uv run python analyze.py holdout
CHART_FONT_DIR=/path/to/chivo uv run python analyze.py report
```

`run.py` skips runs already recorded, so a fresh rerun needs empty `runs/*.jsonl` files. Web
results change over time, so a rerun on a later day measures that day's web.
