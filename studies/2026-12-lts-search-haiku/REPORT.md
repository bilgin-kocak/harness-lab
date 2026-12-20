# Does a configuration chosen by a registered search hold up on fresh Left to Solve problems? A pre-registered study of Claude Haiku 5.5 on Lean problems

Bilgin Kocak (ORCID 0000-0002-8240-5604). 2026-12-20.

**Status: draft for the owner's approval; not published.**

## Abstract

In a pre-registered study, we tested whether a small search over how a language model is run on
Lean 4 problems finds a configuration that beats a simple baseline on fresh problems. The model
was Claude Haiku 5.5. The problems came from the Left to Solve (LTS) catalogue, limited to
problems LTS had already accepted a proof of. LTS's own checker decided every outcome. A search
over 12 configurations on 48 dev problems froze one: planning on, 3 feedback rounds, 1 try. On
240 held-out problems, run twice per arm, the frozen configuration did not beat the baseline
(planning off, 1 feedback round, 1 try). It had 10 of 480 attempts accepted, against 11 of 480: a
difference of −0.21 points (sign-flip p = 1.0; 90% interval −0.83 to +0.42 points). The
registered reading is "no difference of 3 points or more". This does not mean the configurations
are equal: in 231 of the 240 problems neither arm had an accepted attempt. The +2.08-point dev
advantage did not appear on held-out, but the registered comparison with dev has too wide an
interval to call that shrinkage. Cost per accepted proof, failed attempts' charges included, was
$0.756 in the frozen arm against $0.334 (ratio 2.26, 97.5% interval 1.45 to 4.19), which the
registered rule reads as DEARER PER ACCEPTED PROOF. The success criterion was not met; the
registered decision is to keep the baseline. No accepted proof is a new mathematical result. All
phases cost $24.55.

## 1. Question and hypotheses

**Question.** Does a configuration chosen by a registered search on dev problems beat a simple
baseline on fresh problems, and what does an accepted proof cost?

**Arms.** `baseline`: planning off, 1 feedback round, 1 try (at most 2 calls). `frozen`: the
configuration the registered freeze rule picks (section 2.4). A problem's accepted rate in an arm
is its accepted attempts over its repetitions with a valid record in both arms (out of 2).

| | Estimand | Test and interval | Readings |
|---|---|---|---|
| **H1** (primary) | Δ_H: the mean over held-out problems of (frozen rate − baseline rate) | Exact two-sided sign-flip test, α = 0.05. Percentile bootstrap, 95% and 90%, resampling problems within the 3 strata, 10,000 resamples, seed 20261218 | HOLDS UP: p < 0.05 and Δ_H > 0. REVERSED: p < 0.05 and Δ_H < 0. NO DIFFERENCE OF 3 POINTS OR MORE: p ≥ 0.05 and the 90% interval inside (−3, +3) points. INCONCLUSIVE: otherwise |
| **H2** | Δ_H − Δ_dev, Δ_dev being the same difference on dev | 97.5% percentile bootstrap, dev and held-out resampled independently within strata | SMALLER ON HELD-OUT THAN ON DEV (interval < 0); LARGER (> 0); CONSISTENT WITH DEV (otherwise) |
| **H3** | Cost per accepted proof (all charges, failures included, over accepted attempts), frozen over baseline, on held-out | 97.5% stratified percentile bootstrap | DEARER (interval > 1); CHEAPER (< 1); NO DIFFERENCE OF 20% OR MORE (inside (1/1.2, 1.2)); INCONCLUSIVE otherwise; NOT ESTIMABLE if an arm has no accepted attempt |

- H2 and H3 use 97.5% intervals (Bonferroni over the two secondaries). The 3-point margin is the
  smallest difference in accepted rate the author would act on.
- **Success criterion.** If the frozen configuration's dev rate is above the baseline's, success
  is H1 HOLDS UP. If it is at most the baseline's (a win on cost inside the tie band), success is
  H1 NO DIFFERENCE OF 3 POINTS OR MORE and H3 CHEAPER.
- **Stop rules.** S1: the freeze keeps the baseline. S2: fewer than 5 of the 48 dev problems are
  ever accepted. Under either, the held-out phase does not run.
- **Background only.** An earlier study by the same author ran Claude Haiku 5.5 on 204 miniF2F
  problems, which are mostly solved at its cap of 4 calls [4, 5]. Nothing is pooled with it.

## 2. Design

The design was registered on 2026-12-19 (commit `022e766`) and pushed before any paid call.

### 2.1 Problems

Pins: LTS commit `0b985ef97b04`, formal-conjectures commit `9097e2f90e66`, Lean `v4.33.1`,
Mathlib `0df444a360ea`.

| Frame step | Problems |
|---|---|
| The catalogue | 3,925 |
| Not value problems | 3,691 |
| LTS had a merged proof at the pin | 1,991 |
| After dropping whole files (importing another formal-conjectures module, over 20 KB, or stating a control problem) | 1,852 |
| The merged proof is at most 60 KB | 1,146, in 621 files |

- **One problem per file,** so that shared definitions cannot leak across dev and held-out.
- **Strata,** by kind: *known* (a solved result, formalized; 500 files), *open* (an open problem
  whose formal statement LTS accepted a proof of, possibly a variant or a misformalization; 63
  files) and *warm-up* (58 files). Quotas are proportional to file counts.
- **Choice.** Seeded hashes rank the files within each stratum and order each file's candidates.
  Each file takes its first eligible candidate: 4 files took an alternate, and 14 files with none
  were skipped. Held-out quotas were filled first, then dev. A leakage rule skipped no dev
  candidate.
- **Reference checks** ($0, before any model call) ran each candidate's merged LTS proof through
  the study's checker. Eligible: passed within 150 s, peaked at 2,500 MB or less, spent at most
  30 s building. Of 355 candidates, 334 were eligible.

| | Problems | known | open | warm-up | "(Lean)" flag | Reference disproofs |
|---|---|---|---|---|---|---|
| Held-out | 240 | 193 | 24 | 23 | 64 | 16 |
| Dev | 48 | 39 | 5 | 4 | 9 | 2 |

The "(Lean)" flag marks Erdős problems whose catalogue state mentions a Lean proof, a covariate
for possible exposure.

### 2.2 System under test

- **Model:** `claude-haiku-5-5` through the lean-lts adapter (version 1), effort medium, adaptive
  thinking, `max_tokens` 32,000, a prompt limit of 32,000 tokens, no fallback model.
- **Prompts:** the adapter's fixed texts (SHA-256 `f0669fd9…`). They show the problem's whole
  formal-conjectures file and its catalogue title and statement. The model writes a whole Lean
  file.
- **Caps per attempt:** 12 calls; 3,600 s, not counting waits for a free Lean slot; and a cost
  cap of at most $1.00. The cost cap is the lesser of $1.00 and the configuration's calls times
  the adapter's per-call bound: about $0.45 for 1 call, $0.90 for 2 calls (the baseline) and
  $1.00 for 3 or more (the frozen configuration).
- **Configurations.** A try is an optional planning call, then up to 1 + `feedback_rounds` rounds
  that each write a file. A round whose in-loop check passes ends the attempt.

| Knob | Levels | What it does |
|---|---|---|
| planning | off, on | An informal plan call before each try |
| feedback_rounds | 0, 1, 3 | Extra rounds that show the try's failed rounds, with the checker's reason and the end of its log |
| retries | 1, 2 | Independent tries |

An attempt makes at most `retries × (planning + 1 + feedback_rounds)` calls: from 1 (no plan, no
feedback, 1 try) to 10 (plan, 3 feedback rounds, 2 tries).

### 2.3 Outcome and checker

An attempt is **accepted** when the final check of its last file passes LTS's checker at the pin
(lint, module build, compilation, statement guard, axioms within `propext`, `Classical.choice`
and `Quot.sound`) and our consistency check. That check requires lint's view of the accepted
file (problem id, declaration, imported module, theorem, polarity) to match the task. Disproofs
count as LTS counts them. A rejection or no file is not accepted. A check with no usable verdict,
such as one over the memory cap, is **unverifiable** and not accepted. Limits: 300 s per in-loop
check, 3,300 s for the final check, 5,000 MB per check.

### 2.4 Procedure

1. **Smoke:** 3 problems × 12 configurations, 36 attempts, then the author's approval.
2. **Grid:** 12 configurations × 48 dev problems × 1 repetition, 576 attempts.
3. **Confirm:** the 3 best feasible configurations and the baseline, 2 more repetitions each.
   *Feasible* (the cost cap): mean cost per attempt at most 3 times the baseline's.
4. **Freeze** ($0). S2 is checked first. Among the confirmed configurations, on all 3
   repetitions, the highest accepted rate wins; within 2 points of it (the tie band), the lowest
   cost per accepted proof wins. `freeze.json` is committed and pushed before the held-out phase.
5. **Held-out,** once: frozen and baseline × 240 problems × 2 repetitions, 960 attempts, in one
   seeded order that interleaves the arms.

### 2.5 Analysis and budget

`analyze.py`, committed with the registration, writes `analysis.json`, the registered result. Six
sensitivity analyses repeat H1. Registered descriptive items, not tested: E1 (dev table), E2
(held-out subgroups), E3 (rounds after the first), E4 (a single call) and cost by arm.

Prices were $0.10 and $0.50 per million input and output tokens for prompts up to 100,000
tokens, unchanged on 2026-12-19 (`price_check.md`). No prompt reached the higher tier (largest
12,112 tokens). The spec's cap was $140, the author's hard cap $150. The author approved a
running total at each gate: $3, then $20 through the search, then $35 through the held-out phase.

## 3. The search on dev

| Stage | Attempts | Accepted | Problems with an accepted attempt | Charged |
|---|---|---|---|---|
| Smoke (not used for selection) | 36 | 11 | 1 (warm-up) | $0.2995 |
| Grid | 576 | 26 | 4 | $8.3560 |
| Confirm | 384 | 20 | 4 | $4.6526 |

Every planned cell has a valid record, with no harness error and no refusal. Two configurations
were infeasible: both with 3 feedback rounds and 2 tries ($0.0283 and $0.0307 per attempt, above
3 times the baseline's $0.0084; `freeze.json`). The grid ranking chose three configurations to
confirm, with the baseline as the fourth.

**The freeze ranking** (3 repetitions, 144 attempts each):

| Configuration | Accepted | Rate | $ per attempt | $ per accepted proof |
|---|---|---|---|---|
| planning, 3 feedback rounds, 1 try (frozen) | 10 | 6.94% | 0.0155 | 0.2236 |
| planning, 1 feedback round, 2 tries | 8 | 5.56% | 0.0189 | 0.3399 |
| baseline | 7 | 4.86% | 0.0084 | 0.1724 |
| planning, no feedback, 1 try | 6 | 4.17% | 0.0058 | 0.1399 |

Only the second configuration fell within 2 points of the best rate, and it cost more per
accepted proof. The freeze (2026-12-19 14:31 UTC) picked planning on, 3 feedback rounds, 1 try,
and was committed (`1942607`) and pushed before any held-out call.

- **S2 did not apply.** 5 of the 48 dev problems were ever accepted (the registered count); S2
  applies below 5. Exploratory (not registered): two of the 5 rest on one accepted attempt each,
  so S2 was avoided with no margin.
- **S1 did not apply.** The frozen configuration led the baseline by 2.08 points (10 against 7
  of 144). Exploratory (not registered): the baseline was 0.08 points below the edge of the
  2-point tie band, so freezing rather than keeping the baseline turned on one attempt.
- Exploratory (not registered): 44 of the 46 dev acceptances fell on 3 warm-up problems.

**The dev table** (descriptive, registered as E1, not tested). Confirmed configurations have 144
attempts; the others 48, so their rates are not directly comparable.

| Planning | Feedback rounds | Tries | Max calls | Attempts | Accepted | Rate | $ per attempt | Cost ratio to baseline |
|---|---|---|---|---|---|---|---|---|
| on | 3 | 1 (frozen) | 5 | 144 | 10 | 6.94% | 0.0155 | 1.85 |
| off | 3 | 2 (infeasible) | 8 | 48 | 3 | 6.25% | 0.0283 | 3.37 |
| on | 3 | 2 (infeasible) | 10 | 48 | 3 | 6.25% | 0.0307 | 3.66 |
| on | 1 | 2 | 6 | 144 | 8 | 5.56% | 0.0189 | 2.25 |
| off | 1 | 1 (baseline) | 2 | 144 | 7 | 4.86% | 0.0084 | 1.00 |
| on | 0 | 1 | 2 | 144 | 6 | 4.17% | 0.0058 | 0.70 |
| on | 1 | 1 | 3 | 48 | 2 | 4.17% | 0.0100 | 1.20 |
| off | 3 | 1 | 4 | 48 | 2 | 4.17% | 0.0158 | 1.89 |
| off | 1 | 2 | 4 | 48 | 2 | 4.17% | 0.0160 | 1.91 |
| off | 0 | 1 | 1 | 48 | 1 | 2.08% | 0.0045 | 0.54 |
| off | 0 | 2 | 2 | 48 | 1 | 2.08% | 0.0090 | 1.07 |
| on | 0 | 2 | 4 | 48 | 1 | 2.08% | 0.0108 | 1.28 |

## 4. Held-out results

The held-out phase ran once, from 2026-12-19 22:18 to 2026-12-20 01:23 UTC. 960 of 960 cells ran,
with no harness error and no refusal. All 3,339 calls were served by `claude-haiku-5-5`. One
frozen attempt was unverifiable.

**Registered results** (as in `RESULTS.md`):

| | Result | Reading |
|---|---|---|
| H1 (primary) | Frozen 10 of 480 attempts accepted, baseline 11. Difference −0.21 points, sign-flip p = 1.0, 90% interval [−0.83, +0.42] points | NO DIFFERENCE OF 3 POINTS OR MORE |
| H2 | The +2.08-point dev advantage did not appear on held-out (−0.21); held-out minus dev −2.29 points, 97.5% interval [−7.29, +1.53] points | CONSISTENT WITH DEV |
| H3 | Cost per accepted proof $0.756 against $0.334, ratio 2.26, 97.5% interval [1.45, 4.19] | DEARER PER ACCEPTED PROOF |

- **The success criterion is not met.** The frozen configuration was better on dev, so success
  needed H1 to read HOLDS UP (a significant gain on held-out).
- All six sensitivity analyses give the same reading. The registered decision is to keep the
  baseline.
- **Beside H1** (registered): 3 matched pairs were accepted in the frozen arm only and 4 in the
  baseline only (exact McNemar p = 1.0). The baseline left 97.7% of attempts unaccepted. Δ_H per
  extra mean call was −0.07 points (4.96 against 1.99 calls per attempt).

**Cost by arm** (registered, descriptive). Lean seconds count check time, not waits.

| Arm | Attempts | Accepted | Charged | $ per attempt | $ per accepted proof | Calls per attempt | Lean s per attempt | Lean s per accepted proof |
|---|---|---|---|---|---|---|---|---|
| Frozen | 480 | 10 | $7.5626 | 0.0158 | 0.7563 | 4.96 | 2.6 | 125.5 |
| Baseline | 480 | 11 | $3.6772 | 0.0077 | 0.3343 | 1.99 | 0.9 | 39.6 |

**A single call** (descriptive, registered as E4, not tested): the baseline's first round alone
accepted 3 of 480 attempts, at $0.66 per accepted proof. Neither arm had an accepted disproof
(E3). E3's rescue after a failed first round, by failure class, and the accepted rate by quarter
of the run are in `analysis.json` (registered, descriptive, not tested).

**Subgroups** (descriptive, registered as E2, not tested). Accepted rates; difference in points.

| Subgroup | Problems | Frozen | Baseline | Difference |
|---|---|---|---|---|
| Kind: known | 193 | 1.30% | 1.55% | −0.26 |
| Kind: open | 24 | 0.00% | 0.00% | 0.00 |
| Kind: warm-up | 23 | 10.87% | 10.87% | 0.00 |
| "(Lean)" flag: no | 176 | 1.14% | 1.70% | −0.57 |
| "(Lean)" flag: yes | 64 | 4.69% | 3.91% | +0.78 |
| Source: Erdős | 152 | 1.97% | 1.64% | +0.33 |
| Source: other | 88 | 2.27% | 3.41% | −1.14 |
| Merged proof: short (up to 5,502 bytes) | 81 | 6.17% | 6.79% | −0.62 |
| Merged proof: middle (up to 24,095 bytes) | 80 | 0.00% | 0.00% | 0.00 |
| Merged proof: long | 79 | 0.00% | 0.00% | 0.00 |

## 5. How to read it

- **H1 does not mean "the configurations are equal."** In 231 of the 240 problems neither arm had
  an accepted attempt. With the baseline already at 2.29%, a 3-point drop was impossible. The
  result shows only that the frozen configuration did not raise the accepted rate by 3 points.
- **H2 does not mean "the dev advantage held."** Its interval is too wide to detect shrinkage.
- **The choice rested on a weak basis.** Exploratory (not registered): the frozen
  configuration's dev lead (10 against 7 of 144 attempts) comes from one warm-up problem,
  `OeisA181076.a_4` (3 against 0). Without that problem the two arms are level on dev.
- **No new mathematical result.** Every problem in the study had a merged LTS proof at the pin
  (section 2.1). The 21 accepted held-out attempts fall on 9 problems: 5 warm-up, 4 known, 0
  open. Every one of them already has a merged proof on LTS. The 57 accepted smoke and dev
  attempts also fall on problems with a merged LTS proof of the same polarity (`RUNLOG.md`, gate
  G2).
- **One deviation, D1.** The registration asks for a cost projection at the grid checkpoint but
  does not say which one. The confirm stage was projected from the chosen set's grid costs (about
  $4.70) and ran under the approved $20. A pessimistic bound ($29.25 for the confirm stage) would
  have exceeded that cap and was not used. The choice used grid costs only and changed nothing in
  the records or the analysis. It was entered in `DEVIATIONS.md` after the confirm stage, at gate
  G2.

## 6. Limits

- **This setup only:** one model at one effort, these prompts, at most 10 calls, these 12
  configurations.
- **Not LTS's open frontier.** Every problem already had an accepted LTS proof of at most 60 KB,
  in a file importing no other formal-conjectures module. That favours easier problems. The
  rates say nothing about unsolved problems. "Open" problems may be variants or
  misformalizations.
- **Exposure.** The merged proofs and formal statements are public, and the model may have seen
  them. The "(Lean)" sensitivity analysis of H1 (flagged problems left out; same reading) and the
  rescue by failure class address part of this, not all. The study does not measure exposure.
- **One search on 48 problems.** Other searches might find other configurations. Exploratory
  (not registered): the frozen configuration's dev lead rested on one warm-up problem (section 5).
- **Unequal arms.** The arms differ in calls, checks and cost by design. H3 and the cost table
  report what that costs.
- **Most rounds wrote no file.** Exploratory (not registered), from the run log's checks: on
  held-out, 2,770 of 2,859 rounds (96.9%) gave no file. 2,529 replies ended without one and 241
  hit the output limit. 449 of 480 frozen and 457 of 480 baseline attempts never wrote a file. On
  the grid, 1,892 of 1,951 rounds (97.0%) gave none. In the smoke test, no round on the two Erdős
  problems gave a file. The dev counts by configuration are registered (E1, in `analysis.json`).
- **Replies without a file** are not refusals in the API's sense (there were 0 refusals). An
  attempt that never writes a file is not accepted.
- **Low base rate.** The baseline accepted 2.29% of held-out attempts, and only 9 problems had
  any accepted attempt.

## 7. Cost and integrity

| Phase | Attempts | Calls | Charged |
|---|---|---|---|
| Smoke | 36 | 131 | $0.2995 |
| Grid | 576 | 2,377 | $8.3560 |
| Confirm | 384 | 1,408 | $4.6526 |
| Held-out | 960 | 3,339 | $11.2398 |
| **Total** | **1,956** | **7,255** | **$24.5479** |

- The total was $24.55 against the approved cap of $35. Settled charges plus in-flight
  reservations peaked at about $32.1; the watchdog counts settled charges only, as registered.
- All 7,255 calls were served by `claude-haiku-5-5`. Refusals: 0. `max_tokens` stops: 183 (grid),
  98 (confirm), 241 (held-out), none in the smoke test.
- On held-out, no attempt reached a cap. The largest final-check build lap was 11.33 s (limit
  30 s). Every call's cost recomputes exactly from its usage at the registered prices.
- **The unverifiable attempt,** `OeisA358684.a_7` (frozen, second repetition; `repetition` 1 in
  the records, which count from 0), went over the 5,000 MB memory cap. The two registered
  sensitivity analyses that leave it out give the same reading. Exploratory (not registered):
  counting it as accepted would not change the result either (11 against 11).
- **Verification.** A read-only workflow ran three checkers, an adversarial verifier for each and
  a completeness critic, and found no blocker. Every number in `RESULTS.md` was recomputed from
  the raw records with independent code and agreed. A re-run of `analyze.py` produced a
  byte-identical file.

## 8. Data and code

The Zenodo record holds five files:

- `harness-lab-<commit>.tar.gz`: the Harness Lab repository [3] at the release commit
  (`git archive`, committed files only). This study's directory in it holds the registration,
  spec, split, stage plans, freeze, analysis script and output, results, run log, deviations,
  licence file and this report's source.
- `lts-search-haiku_records-redacted.tar.gz`: the attempt and reservation records of every phase
  with all text removed: ids, hashes, numbers, timestamps and fixed labels only. The registered
  `analyze.py`, run on the snapshot and these records alone, reproduces `analysis.json` byte for
  byte.
- `REPORT.pdf` (this report), `README.md` and `SHA256SUMS`.

Of this study, it holds no prompt as sent to the model (each embeds the problem's texts), no
problem text, no model output (files, plans, transcripts), no checker log and no merged LTS proof
(`REGISTRATION.md`, sections 15 and 17). The problem texts belong to others. The catalogue's
statements come from OEIS, MathOverflow and Math StackExchange under CC BY-SA 4.0, and from sites
such as erdosproblems.com, whose authors keep their rights. The merged proofs are LTS's, under
Apache-2.0. The full records hold these texts, so they stay with the author. The adapter's fixed
prompt templates are code, and the snapshot holds them
(`src/harnesslab/domains/lean_lts/prompts.py`). `split.json` identifies each problem by id, file
path and hash at the pinned commits. The snapshot is the whole repository, so it also holds the
earlier studies (`studies/2026-11-*`), whose committed records include their model output and
miniF2F statements. `studies/2026-11-math-feedback-haiku` is under its own `LICENSE.md`; the other
earlier studies have no licence file and fall under the repository's `LICENSE`; material from
others in them, such as the miniF2F statements (MIT, from miniF2F-lean4), keeps its licence.

**Licence** (as in `LICENSE.md`; the author confirms it for this study before the release). Code:
MIT (the repository's `LICENSE`), except the bundled htmx library, which keeps its Zero-Clause
BSD licence. The study's other files, including the redacted records and this report: CC BY 4.0.
The problem ids, declaration names, file paths and hashes refer to the formal-conjectures and LTS
sources [1, 2], both under Apache-2.0 for their code and Lean files; `split.json` and
`snapshot.json` also hold the catalogue's per-problem labels (such as kind, source and
difficulty), which are facts about the problems. The CC BY 4.0 grant covers them only as far as
the author holds rights in them; the catalogue's own terms are in LTS's `NOTICE`. The record
holds none of their files. Facts quoted from
others, such as the prices in `price_check.md`, stay under their owners' terms. This
study's problem statements are not included.

## 9. Disclosures

- **AI assistance.** Claude, a model by Anthropic, helped design, code and run this study, and
  helped draft this report. The model under test is also Anthropic's.
- **Funding:** none.
- **Competing interests:** the author is building Annealab, a commercial service for tuning the
  configuration of AI agents, on Harness Lab, the open-source software used in this study.

## References

1. Left to Solve, open-math-agents repository. https://github.com/lefttosolve2/open-math-agents
   (commit `0b985ef97b04`).
2. Google DeepMind, formal-conjectures. https://github.com/google-deepmind/formal-conjectures
   (commit `9097e2f90e66`).
3. Harness Lab. https://github.com/bilgin-kocak/harness-lab.
4. Kocak, B. (2026). Feedback or just another try? Records, transcripts and code of a
   pre-registered test of Lean's error report against fresh tries (Claude Haiku 5.5, miniF2F)
   [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25195432.
5. Kocak, B. (2026). Feedback or just another try? A pre-registered test of Lean's error report
   against fresh tries, with Claude Haiku 5.5 on miniF2F. Preprint, Zenodo.
   https://doi.org/10.5281/zenodo.25274638.
