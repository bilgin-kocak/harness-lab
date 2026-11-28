# Cost per verified answer: choosing the data path for a research agent on AIsa

Annealab, 28 November 2026. AIsa Ignition Program, second-round case.

- **Protocol:** [`PROTOCOL.md`](PROTOCOL.md), committed in `d41aa68` before any study question
  ran. The split counts in its text were corrected in `2531a00`.
- **Winner frozen:** `38ce028`, before the held-out check.
- **Where those commits live:** Annealab's research archive. This public copy is a snapshot, and
  its frozen files match the hashes in [`freeze.json`](freeze.json).
- **Data:** every run and every paid call are in [`runs/`](runs).

## Result

**Business need.** An agent that answers numeric questions pays for every search, data call and
model call. Its builders choose the provider, the search depth and the model once, without
evidence. Annealab's job is to find the cheapest setup that still answers correctly, and to show
that it holds on questions the choice never saw.

**Search split** (13 setups, 25 questions, 2 runs each). The pre-registered rule picked
**Perplexity Sonar**, the cheapest per correct answer among setups at least as accurate as the
baseline:

| Setup | Correct | Cost per correct answer |
| --- | ---: | ---: |
| Perplexity Sonar (winner) | 49 of 50 | $3.73 per 1,000 |
| Baseline: Tavily basic search, then qwen3.7-flash | 37 of 50 | $12.43 per 1,000 |

**Held-out split** (23 new questions, 2 runs each):

| Setup | Correct | Cost per correct answer |
| --- | ---: | ---: |
| Perplexity Sonar | 46 of 46 | $3.64 per 1,000 |
| Baseline | 28 of 46 (6 wrong, 12 unknown) | $15.01 per 1,000 |

Paired by question, Sonar's accuracy was 39.1 points higher (95% bootstrap interval +21.7 to
+60.9). It did better on 9 questions, worse on none and tied on 14 (exact sign test p = 0.004).
It cost $0.0055 less per question (−$0.0057 to −$0.0053).

Exa Answer, the most accurate search-split setup at 50 of 50, also went 46 of 46 on the held-out
questions, at $5.00 per 1,000 correct answers.

**Recommendation (the pre-registered rule).** For this workload, use Sonar instead of the
baseline. It is not worse on accuracy, and it costs about a quarter as much per correct answer.

**Spend.** The study made 788 runs: 650 on the search split and 138 on the held-out check.
Counting the practice runs on three separate questions, it made 1,525 AIsa calls for
**$5.848816**: $0.469837 on practice, $4.561383 on the search split and $0.817596 on the
held-out check. That is exactly the change in the AIsa balance, from $20.946269 to $15.097453.

## Design in one paragraph

Forty-eight numeric questions were drawn with a fixed seed from the publishers of each number.
Twenty-four are company figures as first reported in 10-K filings (SEC XBRL). The other 24 are
macro values: Freddie Mac mortgage rates, 10-year Treasury yields and the effective federal funds
rate via FRED, and CPI-U 12-month changes from the BLS index. The split is stratified by family:
25 search questions and 23 held-out questions. Thirteen setups ran twice on every search
question. A script checked each reply's final `ANSWER:` line against the hidden key, and no model
graded anything. The pre-registered rule then picked the setup with the lowest cost per correct
answer among those at least as accurate as the baseline, Tavily basic search with qwen3.7-flash.
The winner was frozen in git, and only then did it run on the held-out questions. The full
design is in [`PROTOCOL.md`](PROTOCOL.md).

## Search split

![Accuracy and cost per correct answer of the 13 setups on the search split](results/search-accuracy-and-cost.png)

| Setup | Runs | Correct | Wrong | Unknown | Accuracy | Cost per run | Cost per correct answer | Median latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Exa Answer | 50 | 50 | 0 | 0 | 100% | $0.00500 | $0.00500 | 1.7 s |
| Exa search, qwen3.7-flash | 50 | 50 | 0 | 0 | 100% | $0.00804 | $0.00804 | 8.8 s |
| **Perplexity Sonar (winner)** | 50 | 49 | 1 | 0 | 98% | $0.00365 | $0.00373 | 2.4 s |
| Brave LLM Context, qwen-flash | 50 | 44 | 6 | 0 | 88% | $0.00507 | $0.00576 | 3.4 s |
| Brave LLM Context, qwen3.7-flash | 50 | 44 | 5 | 1 | 88% | $0.00592 | $0.00673 | 9.6 s |
| FRED and Financial Datasets, qwen3.7-flash | 50 | 44 | 0 | 6 | 88% | $0.01129 | $0.01283 | 11.5 s |
| Tavily advanced, qwen3.7-flash | 50 | 42 | 4 | 4 | 84% | $0.01705 | $0.02030 | 10.3 s |
| Querit, qwen3.7-flash | 50 | 38 | 4 | 8 | 76% | $0.00608 | $0.00799 | 13.1 s |
| **Tavily basic, qwen3.7-flash (baseline)** | 50 | 37 | 4 | 9 | 74% | $0.00920 | $0.01243 | 11.7 s |
| FRED and Financial Datasets, qwen-flash | 50 | 35 | 10 | 5 | 70% | $0.01045 | $0.01493 | 3.4 s |
| Tavily basic, qwen-flash | 50 | 34 | 10 | 6 | 68% | $0.00810 | $0.01191 | 2.8 s |
| No data, qwen3.7-flash | 50 | 10 | 8 | 32 | 20% | $0.00137 | $0.00685 | 22.2 s |
| No data, qwen-flash | 50 | 5 | 16 | 29 | 10% | $0.00002 | $0.00015 | 1.2 s |

No run failed outright; every run ended with an answer or an explicit "unknown".

## Held-out split

![Held-out accuracy and cost per correct answer](results/holdout-accuracy-and-cost.png)

| Comparison with the baseline (paired by question) | Sonar | Exa Answer |
| --- | --- | --- |
| Accuracy difference, 95% bootstrap interval | +39.1 pts (+21.7 to +60.9) | +39.1 pts (+21.7 to +60.9) |
| Questions better / worse / tied | 9 / 0 / 14 | 9 / 0 / 14 |
| Exact sign test | p = 0.004 | p = 0.004 |
| Cost difference per question | −$0.0055 (−$0.0057 to −$0.0053) | −$0.0041 (−$0.0043 to −$0.0040) |
| Cost per correct answer (baseline: $0.01501) | $0.00364 | $0.00500 |

Both accuracy intervals exclude zero, so by Harness Lab's rule both answer engines are **better**
than the baseline on accuracy. Both also cost less per question.

The baseline's six wrong held-out answers were real figures from the wrong period:

- the CPI-U 12-month change for September 2025 given as 3.7% (the September 2023 figure) instead
  of 3.0%;
- a mortgage rate from the wrong week (7.06% instead of 6.94%);
- Home Depot revenue from a different fiscal year ($164,680 million instead of $159,514 million).

Each of the three questions failed in both repetitions. A reader skimming the answers would not
have spotted these errors; the hidden key did.

## What we learned

1. **Data access is the accuracy.** Without any data API, both models answered 10% and 20% of
   questions correctly, and mostly said "unknown". Every AIsa data path scored 68% to 100%.
2. **One call beat two.** The answer engines were both the most accurate and the cheapest per
   correct answer. Exa Answer was right on 100% of runs at $5.00 per 1,000 correct answers, and
   Sonar on 98% at $3.73. The best search-plus-model setups did no better: Exa search with
   qwen3.7-flash reached 100% at $8.04, and Brave with qwen-flash 88% at $5.76.
3. **Paying more did not buy accuracy.**
   - Tavily advanced costs twice as much per search as basic ($0.016 against $0.008). It was the
     most expensive setup per correct answer ($20.30 per 1,000) and only 10 points more accurate.
   - qwen3.7-flash costs about 22 times as much per call as qwen-flash ($0.00097 against
     $0.000044), mostly in reasoning tokens. It gave the same accuracy behind Brave (88% each),
     6 points more behind Tavily, and about three to four times the latency.
4. **Dated values break most web searches.** On the 10-year Treasury yield for a given day,
   Brave, Tavily at either depth and Querit, each followed by a Qwen model, got 0 of 6 runs
   right. Of their 36 answers, 21 gave a wrong yield and 15 said "unknown". Several said so
   because the pages they found carried only recent yields. Exa search, Exa Answer, Sonar (5 of
   6) and the FRED path with qwen3.7-flash got them.
5. **The structured path failed on tool use, not on data.**
   - With qwen3.7-flash, FRED and Financial Datasets gave 0 wrong answers in 50 runs. All 6
     misses were "unknown" on CPI questions.
   - On those, the model asked FRED for series that are wrong or do not exist (`CUSR0000SA0`,
     which is seasonally adjusted, `CPIUALL`, `CPIU`, `CPIAULN`). It also asked for the month's
     last day, while FRED dates a monthly value on its first. Our tool description did not say
     so; that is a fixable harness flaw, and the kind an Annealab ablation finds.
   - With qwen-flash, the model asked for a mortgage rate as a year-on-year change and reported
     9.39% for a 7.57% rate.
   - Financial Datasets' $0.02 per call made the path about three times as costly per correct
     answer as Sonar.

## Cost: quoted against settled

| Endpoint | Free quote | Settled mean | Quote ÷ settled |
| --- | ---: | ---: | ---: |
| Perplexity Sonar (low context) | $0.12783 | $0.00364 | 35× |
| Exa search, 5 results with text | $0.097 | $0.007 | 14× |
| Tavily search, basic | $0.016 | $0.008 | 2× |
| Tavily search, advanced | $0.016 | $0.016 | 1× |
| Brave LLM Context | $0.005 | $0.005 | 1× |
| Exa Answer | $0.005 | $0.005 | 1× |
| Querit search | $0.0048 | $0.0048 | 1× |
| Financial Datasets income statements | $0.02 | $0.02 | 1× |
| FRED observations | $0.00001 | $0.00001 | 1× |
| qwen-flash chat (400 max tokens) | $0.000088 | $0.000044 | 2× |
| qwen3.7-flash chat (400 max tokens) | $0.000293 | $0.000973 | 0.3× |

Fixed-price endpoints quote exactly. Metered endpoints vary widely. Sonar and Exa search are
quoted 14–35 times above what they settle at, while the reasoning model is quoted below its
charge, because its reasoning tokens are not in the estimate.

## Feedback for AIsa

What worked:

- **The settled cost on every response.** `X-AISA-Customer-Cost-Micros-USD` made the cost of
  each run exact. The study's ledger of 1,525 calls equals the change in the account balance.
- **One key over many providers.** Eight data endpoints and two models sat behind one key and one
  balance. That made the provider a configuration value, which is what a sweep needs.
- **Pricing in the OpenAPI document.** With `x-aisa-pricing`, the free
  `X-AISA-Cost-Mode: quote` header and the `X-AISA-Max-Price-USD` cap, the runner could budget
  every call before making it.

What we would change:

- **The Ignition credits unlock only the Qwen Flash models.** Claude, GPT, Gemini and DeepSeek
  models answer `402 recharge_required` on the promotional balance. That limited this study's
  model axis to qwen-flash and qwen3.7-flash.
- **Quotes for metered endpoints sit far above the settled charge** (table above). The max-price
  header is checked against the quote, so a five-cent cap refused every Exa search with
  `estimated_price_exceeds_max_price`, although each one settles at $0.007.
- **One result shape for search.** Every provider returns its own fields, so each needs its own
  adapter:
  - Querit returns its page text as a list of sentences;
  - Exa Answer returns structured output only when given an output schema.

  AIsa's planned unified responses would remove that code.

## Limitations

- **The question set favours structured data.** Every question is a numeric fact with a
  structured source. Open-ended research, or questions with no structured source, could rank
  the paths differently.
- **Wide intervals.** With 23 held-out questions, both intervals exclude zero but are wide.
- **Two small models.** The models are two small Qwen models, the only ones the promotional
  balance unlocks. A stronger reader model could close part of the gap between search plus a
  model and the answer engines.
- **Products, not retrieval.** The answer engines bundle their own retrieval and model, so the
  study compares data paths as products, not retrieval quality alone.
- **One prompt per kind of path**, with no tuning per provider.
- **One day.** The runs were made on 28 November 2026. Web results and provider prices change.

## Reproduce

See [`README.md`](README.md). A rerun needs one AIsa key and about $6.
