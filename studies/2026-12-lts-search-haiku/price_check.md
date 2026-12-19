# Price check on the day of the first paid call

`REGISTRATION.md` section 12 asks for this check before the first paid call.

- **When:** 2026-12-19, 09:30 UTC, before the smoke test.
- **Pages:** <https://platform.claude.com/docs/en/about-claude/pricing> (section "Model pricing"
  and "Long context pricing") and <https://platform.claude.com/docs/en/about-claude/models/overview>,
  both loaded (HTTP 200) and read as Markdown.
- **Claude Haiku 5.5, per million tokens** (the page's table rows):

  | Prompt size | Input | Output | 5-min cache write | 1-h cache write | Cache read |
  |---|---|---|---|---|---|
  | Up to 100,000 tokens | $0.10 | $0.50 | $0.125 | $0.20 | $0.01 |
  | Over 100,000 tokens | $0.50 | $2.50 | $0.625 | $1 | $0.05 |

  The page also says: "Claude Haiku 5.5 is priced by prompt length: a request whose prompt is over
  100,000 tokens pays higher prices", and that the prompt length counts all input tokens,
  cache reads and cache writes included.
- **Result:** these equal `src/harnesslab/domains/lean/pricing.py` (read 2026-11-24). No change
  is needed.
- **Not used:** the Batch API, fast mode and the US-only `inference_geo` multiplier (1.1x).
- **Not stated on the pages:** how thinking tokens are billed. The study charges the output
  tokens the API reports for each call.
