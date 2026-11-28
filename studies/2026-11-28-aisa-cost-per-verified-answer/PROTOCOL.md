# Cost per verified answer: choosing the data path for a research agent on AIsa

Frozen on 28 November 2026, before any study question was run. The pipeline was checked on three
separate practice questions (`practice.json`), which are not part of the study. `freeze.json`
holds the SHA-256 of the questions, the hidden key and the code that runs and grades the agent.

## Question

An agent answers numeric questions about US public companies and the US economy. Every data
provider below is reachable with one AIsa key, so the provider and the model are parameters.
Which configuration gives verified-correct answers at the lowest cost per correct answer, and
does that choice hold on questions it was not chosen on?

## Tasks

48 questions, drawn with seed `20261128` by `build_questions.py` from the publishers of each
number, for dates and fiscal years from 1 January 2023 to 31 October 2026:

| Family | Questions | Source of the key | Tolerance |
| --- | --- | --- | --- |
| Company total revenue or net income attributable to shareholders, for a stated fiscal year, as first reported in the 10-K (one company per question) | 24 | SEC XBRL company facts | ±0.5% |
| Freddie Mac PMMS 30-year fixed mortgage rate for a release date | 6 | FRED `MORTGAGE30US` | exact to 0.01 pt |
| 10-year Treasury constant-maturity yield (H.15) on a date | 6 | FRED `DGS10` | ±0.015 pt |
| Monthly average effective federal funds rate | 6 | FRED `FEDFUNDS` | exact to 0.01 pt |
| CPI-U 12-month change, not seasonally adjusted | 6 | BLS index `CUUR0000SA0`, via FRED's `CPIAUCNS` mirror (the BLS API matched it month for month on the first build, then hit its anonymous daily quota) | exact to 0.1 pt |

The split is stratified by family: 24 search questions and 24 held-out questions (`split` in
`questions.json`). The key is `key/answer_key.json`; only `verify.py` reads it. The key never
passes through AIsa.

## Verifier

`verify.py` takes the last `ANSWER:` line of a reply, reads the number and an optional magnitude
word, converts it to the unit the question asks for and compares it with the key. A number within
tolerance is `correct`, a number outside it is `wrong`, a line without a number is `abstained`,
and a missing line or a failed run is `no_answer`. No model grades anything. The rules are
covered by `test_verify.py`.

## Configurations

| Configuration | Data path through AIsa | Model |
| --- | --- | --- |
| `closed-book/qwen-flash` | none (control) | qwen-flash |
| `closed-book/qwen3.7-flash` | none (control) | qwen3.7-flash |
| `brave/qwen-flash` | Brave LLM Context, top 5 | qwen-flash |
| `brave/qwen3.7-flash` | Brave LLM Context, top 5 | qwen3.7-flash |
| `tavily-basic/qwen-flash` | Tavily search, basic depth, top 5 | qwen-flash |
| **`tavily-basic/qwen3.7-flash`** (baseline) | Tavily search, basic depth, top 5 | qwen3.7-flash |
| `tavily-advanced/qwen3.7-flash` | Tavily search, advanced depth, top 5 | qwen3.7-flash |
| `exa/qwen3.7-flash` | Exa search with page text, top 5 | qwen3.7-flash |
| `querit/qwen3.7-flash` | Querit search with page text, top 5 | qwen3.7-flash |
| `structured/qwen-flash` | the model picks one call: FRED observations or Financial Datasets income statements | qwen-flash |
| `structured/qwen3.7-flash` | the same | qwen3.7-flash |
| `sonar` | Perplexity Sonar, low search context (answer engine) | Sonar |
| `exa-answer` | Exa Answer with a structured output schema (answer engine) | Exa |

The baseline was fixed before any run: Tavily is the most common agent search API, basic is its
default depth, and qwen3.7-flash is the stronger of the two models the balance unlocks. The
Ignition credits do not unlock Claude, GPT, Gemini or DeepSeek models on AIsa (they answer
`recharge_required`), so the model axis is limited to qwen-flash and qwen3.7-flash.

Web searches use the question as the query. Prompts are shared by every configuration of the same
kind (`agent.py`) and were not tuned per provider. Models run at temperature 0.

## Procedure

- **Search split:** every configuration on the 24 search questions, two repetitions each, which
  is 624 runs in a seeded random order, six at a time.
- **Cost of a run:** the sum of the settled charges AIsa reports in
  `X-AISA-Customer-Cost-Micros-USD` for every call in the run. A call without that header counts
  at its upper estimate, and the ledger (`runs/ledger.jsonl`) is reconciled against the AIsa
  balance after each phase.
- **Failures:** a provider error counts as `no_answer` for that configuration. A rate limit from
  AIsa (HTTP 429) is not the configuration's fault: the run is retried later and recorded once.

## Selection rule

On the search split, for each configuration:

- accuracy = correct runs ÷ runs;
- cost per correct answer = total cost ÷ correct runs.

The **eligible** configurations are those whose accuracy is at least the baseline's. The
**winner** is the eligible configuration with the lowest cost per correct answer. Ties go to the
higher accuracy, then the lower median latency. The winner is written to `results/frozen.json`
before any held-out question runs.

## Held-out validation

The winner and the baseline run on the 24 held-out questions with two repetitions each. The most
accurate search configuration also runs if it is neither. Comparisons are paired by question,
with repetitions averaged within a question. Each comparison reports:

- a 95% bootstrap interval of the accuracy difference, using Harness Lab's `bootstrap_mean_diff`
  with 2,000 resamples and seed 0;
- an exact sign test on the questions where one side did better;
- the same interval for cost per question.

The verdict follows Harness Lab: **better** or **worse** when the interval excludes zero, and
**no evidence** otherwise. The recommendation is to adopt the winner if its held-out accuracy is
not worse than the baseline's and its cost per correct answer is lower.

## Budget

The whole study, practice runs included, has a hard cap of **$8.00**. The AIsa balance was
$21.00: the US$20 Ignition credits plus the $1 free tier. The expected spend is $5–6.

## Reported whatever the outcome

- For every configuration: accuracy, wrong answers, abstentions, failures, cost per run, cost
  per correct answer and latency.
- Accuracy by family (exploratory).
- Quoted against settled price for each endpoint.
- The ledger reconciled with the AIsa balance.

## Limitations stated in advance

- Every question has a structured source. A workload without one would favour web search.
- 24 held-out questions give wide intervals.
- The only models are two small Qwen models, because the balance unlocks no others.
- Web results change over time. Every run is dated.
- There is one prompt per kind of path, with no tuning per provider.

## Correction, 28 November 2026, during the search phase and before any analysis

The split above says 24 search and 24 held-out questions. The frozen `questions.json` actually
has **25 search and 23 held-out**. The stratified split alternates within each family, and the
two 10-K families have an odd number of questions (15 revenue and 9 net income), so the search
side gets one extra question from each. The search phase is therefore 13 × 25 × 2 = 650 runs,
not 624. The questions, the key, the configurations and the rules are unchanged. Only these
counts in the text were wrong.
