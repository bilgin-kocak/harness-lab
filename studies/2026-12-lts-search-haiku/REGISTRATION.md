# Pre-registration: does a configuration chosen by a registered search hold up on fresh Left to Solve problems, and what does an accepted proof cost? Claude Haiku 5.5, lean-lts adapter v1

- **Status: registered, 2026-12-19.** The registration is the commit that set this line and
  filled in section 16's hashes, before any paid call of this study. `RUNLOG.md` records its
  hash.
- **Author:** Bilgin Kocak (ORCID 0000-0002-8240-5604). No affiliation.
- **Calls made:** none.

## 1. Summary

We test whether a small search over how a language model is run on research-level Lean problems
finds a setup that is better than a simple default, and whether that holds on fresh problems.

- **Model:** Claude Haiku 5.5, through the lean-lts adapter (version 1).
- **Problems:** problems from the Left to Solve (LTS) catalogue, at a pinned commit, that LTS had
  already accepted a proof of. LTS's own checker decides every outcome.
  - 48 dev problems are used for the search.
  - 240 held-out problems are used once, for the test.
  - None has ever been run by us.
- **Search:** 12 configurations on the dev problems. The knobs:
  - an informal plan first or not;
  - 0, 1 or 3 feedback rounds that show the checker's reason;
  - 1 or 2 independent tries.

  The 3 best configurations and the baseline get 2 more repetitions. The registered rule then
  freezes one configuration.
- **Test:** the frozen configuration against the baseline on the 240 held-out problems, twice
  each. The baseline is no plan, 1 feedback round and 1 try.
  - Primary: the difference in accepted rate.
  - Secondary: how much of the dev advantage survives, and the cost per accepted proof.
- **"No improvement found" is a valid result.** So are the two stop rules of section 8.8:
  - S1: the search keeps the baseline;
  - S2: almost nothing is accepted on dev.

  Under either, the held-out phase is not run.

## 2. Hypotheses, readings and the success criterion

**Unit.** A problem's accepted rate in an arm is its accepted attempts over its repetitions with
a valid record in both arms (8.1). On a complete run that is out of 2. An attempt is accepted when
the final check of its last file passes LTS's checker and our consistency check (section 6).

**Arms.** `baseline` and `frozen`, the configuration the freeze picks (section 7).

| | Estimand | Test and interval | Readings |
|---|---|---|---|
| **H1** (primary) | Δ_H: the mean over held-out problems of (frozen rate − baseline rate) | Exact two-sided sign-flip test (`stats.sign_flip_test`, lattice 2), α = 0.05. Percentile bootstrap intervals, 95% and 90%, resampling problems within the 3 strata (section 4), 10,000 resamples, seed 20261218 | **HOLDS UP:** p < 0.05 and Δ_H > 0. **REVERSED:** p < 0.05 and Δ_H < 0. **NO DIFFERENCE OF 3 POINTS OR MORE:** p ≥ 0.05 and the 90% interval inside (−3, +3) points. **INCONCLUSIVE:** otherwise |
| **H2** (secondary) | Δ_H − Δ_dev, where Δ_dev is the same difference on the dev problems over the dev records both arms have (3 repetitions for a confirmed configuration) | 97.5% percentile bootstrap, dev and held-out resampled independently, each within strata | **SMALLER ON HELD-OUT THAN ON DEV** (interval < 0); **LARGER** (> 0); **CONSISTENT WITH DEV** (otherwise) |
| **H3** (secondary) | The ratio of cost per accepted proof, frozen over baseline, on held-out. Cost per accepted proof is the total recorded charge, failures included, over accepted attempts | 97.5% stratified percentile bootstrap | **DEARER** (interval > 1); **CHEAPER** (< 1); **NO DIFFERENCE OF 20% OR MORE** (inside (1/1.2, 1.2)); **INCONCLUSIVE** otherwise; **NOT ESTIMABLE** if an arm has no accepted attempt |

- **Multiplicity.** H2 and H3 use 97.5% intervals: Bonferroni over the two secondaries. H1
  stands alone.
- **The 3-point margin** is the smallest difference in accepted rate we would act on. It is the
  same margin as in our miniF2F study.
- **H2's precision.** Its interval is wide (about ±9 points), so only large shrinkage can be seen.
- **Success criterion.** It depends on how the frozen configuration won on dev.
  - If its dev accepted rate is above the baseline's, success is H1 HOLDS UP.
  - If its dev rate is at most the baseline's, it won only on cost inside the tie band
    (section 7). Then success is H1 NO DIFFERENCE OF 3 POINTS OR MORE and H3 CHEAPER.
- **Nothing is pooled** with our miniF2F studies.
- **Labels.** Any analysis not named here is labelled "exploratory (not registered)" wherever it
  is reported.

## 3. Background and what was seen before

- **Our miniF2F study** (`studies/2026-11-math-feedback-haiku`, DOI 10.5281/zenodo.25195432):
  - Claude Haiku 5.5 on 204 problems at a cap of 4 calls.
  - Fresh tries and feedback rounds verified 92.1% and 93.4% of attempts.
  - The difference was +1.4 points (90% CI +0.2 to +2.6), read as no difference of 3 points or
    more.
  - miniF2F is mostly solved at that cap. LTS problems are much harder; this study asks the
    question where there is room.
- **Left to Solve** is a public catalogue of open and solved problems formalized in Lean 4 by
  Google DeepMind's formal-conjectures project, with a checker that accepts or rejects a
  submitted proof file. Its merged proofs are public.
- **The adapter** (`src/harnesslab/domains/lean_lts/`) was written and tested before this design,
  with fakes and with real Lean at $0. It ran no model.
- **Seen before this registration:**
  - the catalogue and its metadata;
  - the formal-conjectures sources;
  - the merged LTS proofs of the candidate problems, checked by LTS's checker at $0 (section 4.4).
    We read their verdicts, times, memory and size, not their mathematical content.
- **Never seen:** any model output on any LTS problem. No attempt of any model has been run.
- **Exposure to the model.** The merged proofs and the formal statements are public; many
  predate the model's training cut-off (June 2026). The model may have seen them. The catalogue
  flags Erdős problems whose state mentions a Lean proof ("(Lean)"). We keep them, record the
  flag and report a sensitivity analysis without them (8.7).

## 4. Problems

### 4.1 Pins

| What | Pin |
|---|---|
| LTS repository | commit `0b985ef97b04` (full hash in the adapter) |
| formal-conjectures | commit `9097e2f90e66` |
| Lean | `v4.33.1` |
| Mathlib | `0df444a360ea` |
| Task snapshot (`snapshot.json`) | SHA-256 `eae192206591272519ede8308e0ce113bf35408d4e3f9623d9aea1e2974c4b59` |

The snapshot is the adapter's: one entry per catalogue problem with its id, declaration, file,
module, kind and hashes. It holds no problem text.

### 4.2 The frame

`select_tasks.py` builds it from the snapshot, the pinned catalogue and the pinned sources:

| Step | Problems | Files |
|---|---|---|
| The catalogue | 3,925 | |
| Not value problems (a value problem asks for a number; LTS checks those differently) | 3,691 | |
| LTS had a merged proof at the pin (`refs.json`) | 1,991 | |
| Whole files dropped: importing another formal-conjectures module (the prompt shows one file; 31 files, 83 problems), over 20 KB (6 files, 43), or stating a self-check control problem (8 files) | 1,852 | |
| The merged proof is at most 60 KB | 1,146 | 621 |

- **The 60 KB limit.** It keeps the checks inside the machine's time and memory. It also selects
  shorter proofs, so easier problems (section 14).
- **One problem per file.** Problems of the same file share definitions, so two of them could
  leak into each other across dev and held-out. A file's representative is its eligible problem
  with the smallest `sha256("20261218:problem:<id>")`. Its other eligible problems of the same
  kind are its alternates, in the same order.
- **Strata.** A file's stratum is its representative's kind:

  | Stratum | What it is | Files | Held-out quota | Dev quota |
  |---|---|---|---|---|
  | known | a solved result, formalized | 500 | 193 | 39 |
  | open | an open problem (LTS accepted a proof of the formal statement; it may be a variant or a misformalization) | 63 | 24 | 5 |
  | warmup | a warm-up exercise | 58 | 23 | 4 |

  Quotas are proportional to the file counts (largest remainder). The "(Lean)" flag is a
  covariate, not a stratum: crossing it with kind would leave strata of 6 and 3 files (known 350
  without the flag and 150 with it, open 57 and 6, warmup 55 and 3).

### 4.3 The ranking and the walk

- **Ranking.** Within a stratum, files are ranked by `sha256("20261218:file:<path>")`.
- **The walk.** In rank order, a file takes its first candidate (the representative, then its
  alternates) whose reference check passed (4.4). Files with none are skipped.
  - Held-out quotas are filled first: open, then warmup, then known.
  - Then dev quotas, from where each stratum's walk stopped.
  - A stratum that runs out of files leaves its missing slots to known, the largest.
- **Leakage.** A dev candidate is skipped if its prompt names a held-out problem's declaration,
  or if it sits in a held-out file. This is the adapter's `audit_split` rule, which `study check`
  applies again.
- **The result** (`split.json`, which `select_tasks.py split --check` reproduces):

  | | Problems | known | open | warmup | "(Lean)" | Reference disproofs |
  |---|---|---|---|---|---|---|
  | Held-out | 240 | 193 | 24 | 23 | 64 | 16 |
  | Dev | 48 | 39 | 5 | 4 | 9 | 2 |

  - One problem per file: 288 files. Every quota was filled in its own stratum.
  - The walk passed over 19 candidates whose reference check did not qualify (4.4): 10 peaked
    over 2,500 MB, 3 took over 150 s, 4 went over the 5,000 MB cap and 2 over 300 s. Four of
    their files got an alternate; 14 files were skipped.
  - No dev candidate was skipped for leakage.
  - Sensitivity flags: short reference proofs, 2 held-out and 0 dev; a polarity that
    contradicts the catalogue, 20 held-out and 2 dev.

### 4.4 Reference checks ($0, before any model call)

`refcheck.py` ran each candidate's merged LTS proof through the adapter's own runner and verdict
rule, two checks at a time, as in the study (the last check of a run, or a lone check asked for
later, can run alone). Limits: 300 s, 5,000 MB.

- **Prebuilding.** It first built each candidate's module, so that no check builds one inside
  its time limit.
- **When a candidate is eligible.** Its reference check:
  - passed;
  - took at most 150 s;
  - peaked at most 2,500 MB;
  - spent at most 30 s in check.sh's build step (the module was prebuilt).
- **The proof's weight, not the machine's.** A proof that Lean ran out of time or memory on, or
  that LTS rejected, is not eligible: that is a result. As in the adapter's final check and LTS's
  batch checker, a rejection only because Lean was killed by a signal is checked once more,
  alone, and the second check counts.
- **What it records** for each problem:
  - the proof's size and SHA-256;
  - the polarity (proof or disproof);
  - whether the proof is short: at most 5 lines of code after the imports.

  `select_tasks.py` adds to `split.json` whether the polarity contradicts the catalogue (from
  that polarity, the problem's kind and the catalogue's state). The short and contradiction
  flags feed a sensitivity analysis.
- **Machine faults are never exclusions.**
  - A check that ends without a verdict of LTS's checker (no verdict, an error, a stuck check, an
    LTS `fault`) is set aside and runs again on the next invocation.
  - A failed module build is built once more. A second failure is the module's, and excludes
    the problem.
  - A candidate the walk (4.3) reaches before it has a valid check is pending: the walk lists
    it, goes on, and `split.json` is written only once every candidate it reached was checked.
- **What stops a run** of `refcheck.py`, which then resumes where it stopped: a stuck check, more
  than 5% of its builds failing or more than 10% of its checks ending without a verdict (each
  rule once at least 20 builds or checks have run in that invocation), or less than 2 GB of free
  disk (checked before every check).
- **No overlap.** `refcheck.py` holds the study's lock, which the study commands and the sentinel
  take too, so no two runs that time checks overlap.
- **The result** (`refcheck.json`):
  - 355 candidates (the 339 representatives `plan --depth 1.15` listed, and 16 alternates the
    walk asked for), all modules built on the first try;
  - 349 passed, 6 were unverifiable (4 over the 5,000 MB cap, 2 over 300 s); none was rejected;
  - 334 were eligible;
  - no fault, no solo retry, no stop;
  - passed checks took 19 s at the median (90th percentile 40 s, longest 209 s) and peaked at
    609 MB at the median (largest 4,664 MB); no build lap was over 11 s;
  - the 288 problems of the split took at most 76 s and 2,461 MB each.

### 4.5 Smoke problems

Three dev problems, chosen from reference data only (`split.json`'s `smoke`):

- the warm-up with the shortest reference check, which shows the pass path
  (`MaximalPrimeGap.infinite_maximalPrimeGapIndex`);
- the known problem with the longest merged proof, where every round is likely to run
  (`Erdos785.erdos_785.variants.chen_fang`);
- the top-ranked open problem, which shows the open prompt (`Erdos701.erdos_701`).

## 5. System under test

### 5.1 Model and settings

The adapter's options are fixed in `study.yaml` and hashed with the adapter's provenance:

- **Model and effort:** `claude-haiku-5-5`, effort medium, adaptive thinking.
- **Tokens:** `max_tokens` 32,000; a prompt limit of 32,000 tokens.
- **Prompts:** the adapter's fixed texts, SHA-256 `f0669fd99f2a5a2e664fa965a4e7b56ec1a3f43bf8493a985c81aee4301dbeb1`
  (`prompts_sha256` in the provenance). They show the problem's whole formal-conjectures file
  and its catalogue title and statement.
- **Model output:** the model writes a whole Lean file.
- **Per-attempt caps:** 12 calls, 3,600 s and $1.00 (or less: section 12). The time cap does not
  count waits for a free Lean slot. Before every call, the prover checks that call's own worst
  case against what is left of the cost cap: the request's UTF-8 bytes plus a 2,048-token
  allowance as input (at the long-prompt price above 100,000), and `max_tokens` of output. The
  adapter's looser bound sets only the attempt's reservation and cost cap (section 12).
- **Checks:** in-loop 300 s; final 3,300 s (check.sh's own 20 + 30 minute limits decide);
  5,000 MB per check; 2 checks at a time.
- **Refusals** are failures and are counted. No fallback model is used.
- **A call served by another model** ends the attempt with no file. The record is valid and not
  accepted, and is counted (8.7). The watchdog stops the run at the first one (section 11).

### 5.2 Configurations

A try is an optional planning call, then up to `1 + feedback_rounds` rounds. Each round is one
call that writes a file. Every round but the attempt's last is checked in the loop; a pass ends
the attempt. A feedback round shows the try's earlier failed rounds in the order they were made:
files that failed, each with the checker's reason and the last 3,000 characters of its log, and
replies that gave no file, with the reason. They are kept from the newest back, as many as fit
the 32,000-token prompt limit (estimated at 4 characters a token); the problem is always sent
whole.

- **Calls.** An attempt makes at most `retries × (planning + 1 + feedback_rounds)` calls: from 1
  (no plan, no feedback, 1 try) to 10 (plan, 3 feedback rounds, 2 tries).
- **The grid:** planning {off, on} × feedback_rounds {0, 1, 3} × retries {1, 2}, 12
  configurations.
- **The baseline:** planning off, 1 feedback round, 1 try (2 calls).

## 6. Outcome and checker

- **Accepted.** The final check of the attempt's last file passes LTS's checker at the pin
  (`tools/check.sh`):
  - lint;
  - the module built;
  - Lean compiled the file;
  - the statement guard held;
  - the axioms are within `propext`, `Classical.choice` and `Quot.sound`.

  A disproof of the formal statement is accepted as LTS accepts it, and is counted separately.
- **Consistent.** Our check on top of LTS's: lint's view of the accepted file (problem id,
  declaration, imported module, theorem, polarity) must match the task. An accepted verdict
  that does not is about another check than the one we asked for.
- **Not accepted.** A rejection, or no file. An attempt that reached its time, call or cost cap
  keeps its last file, which gets the final check like any other and can be accepted; capped
  attempts, and capped ones accepted, are counted (8.7).
- **Unverifiable,** and not accepted: the check gave no usable verdict. That is a timeout of
  check.sh itself, a memory kill, a fault, no verdict, an unknown verdict, an accepted verdict
  that is not consistent, or Lean killed by a signal again on the solo retry. Unverifiable
  verdicts are counted and get a sensitivity analysis (8.7).
- **The checker is LTS's own** script, run on the pinned checkout in a scrubbed environment with
  no keys. The adapter's verdict rule mirrors LTS's batch checker, including its single solo
  retry.
- **Before every paid run, and on every resume, the sentinel must pass** (`sentinel.py`):
  - `lake build --no-build` over every study module succeeds;
  - after 2 untimed warm-up checks (a cold file cache slows the first checks), 10 dev reference
    proofs pass again, each in at most twice its reference time plus 10 s (a faster check is
    fine: it must still pass).

## 7. Procedure

1. **Smoke stage** (paid): the 3 smoke problems × 12 configurations × 1 repetition, 36 attempts.
   It is a separate phase; selection never reads it. Then gate G1 (section 10).
2. **Grid stage:** 12 configurations × 48 dev problems × 1 repetition, 576 attempts.
3. **Confirm stage:** the 3 best feasible configurations and the baseline get 2 more repetitions
   each (at most 384 attempts).
   - "Best" is the protocol's `pass_rate` ranking.
   - Feasible: mean cost per attempt at most 3 times the baseline's.
   - The stage has no `if_budget_allows`: skipping it would let the freeze rank 12
     configurations on one repetition, a path this registration does not have.
4. **Freeze** ($0, after gate G2).
   - `analyze.py` is the gate. Before any freeze exists it applies S2 (8.8). If S2 applies, it
     writes the S2 result and exits 2, and no freeze is written. Otherwise it checks that every
     planned dev cell has a valid record, prints "the freeze may run" and exits 0; the freeze
     runs only then.
   - Among the confirmed configurations, it ranks on all 3 repetitions. It takes the highest
     accepted rate among feasible ones. Within 2 points of that rate, the lowest cost per
     accepted proof wins.
   - `freeze.json` is committed and pushed before the held-out phase. The protocol refuses
     unless it is committed and unchanged; `run_phase.sh` refuses unless the commit is on the
     remote branch.
5. **Held-out phase** (paid, once): frozen and baseline × 240 problems × 2 repetitions, 960
   attempts, in one seeded order (seed 20261218) that interleaves the arms in time.
   - It runs once; a crash or outage is resumed from the recorded cells.
   - If the freeze picked the baseline (S1), it is not run.
6. **Analysis:** `analyze.py`, unchanged (section 8).

## 8. Analysis (`analyze.py`, committed with this registration)

`analyze.py` reads `freeze.json`, `split.json`, the stage plans and the records, and writes
`analysis.json`. Its output is the registered result. Before the freeze it is gate G2 (section
7, step 4). `selftest_analyze.py` checks it on synthetic records (labelled as such): a gain,
identical arms, a frozen single-call configuration, missing and unmatched cells, harness errors,
unverifiable verdicts, S1, S2 without a freeze, and the gate with and without plans.

### 8.1 Data and missing cells

- **Valid records only.** The protocol's effective record per cell decides outcomes. A
  harness-error record has no outcome.
- **A missing cell.** A cell that fails with a harness error on 3 runs, or that the budget
  stopped, is missing. Missing cells are reported per arm, problem and repetition. Cells that
  started and wrote no record (a stopped run) are reported with the reservation they were
  charged.
- **Matching.** A problem's rates use only the repetitions with valid records in both arms. A
  problem with none is left out of H1 and reported.

### 8.2 H1

- **As in section 2.**
- **Reported beside it:**
  - the exact McNemar counts over matched attempts;
  - the baseline's unaccepted share;
  - the mean calls per attempt by arm;
  - Δ_H per extra mean call.

### 8.3 H2 and 8.4 H3

As in section 2.

### 8.5 Success criterion

As in section 2. `analysis.json` gives the criterion's inputs and its value.

### 8.6 Descriptive and exploratory (registered, not tested)

- **E1, the dev table.** For each of the 12 configurations:
  - the accepted rate;
  - cost per attempt and its ratio to the baseline's;
  - cost per accepted proof;
  - Lean seconds per accepted proof;
  - calls per attempt;
  - unverifiable verdicts;
  - refusals;
  - rounds without a file;
  - `max_tokens` stops.

  Also the mean accepted rate by knob level on the grid's repetition.
- **E2, held-out subgroups,** frozen against baseline:
  - kind;
  - the "(Lean)" flag;
  - Erdős against other sources;
  - terciles of the merged proof's size.
- **E3, rounds after the first.**
  - First-call parity: round 1's accepted rate in both arms, when the frozen configuration has
    no plan.
  - Rescue after a failed round 1, by failure class: no file, cut by a cap before its check,
    timeout, memory, no verdict, lint, statement guard, Lean killed, does not compile, axioms,
    other rejection. Configurations whose round 1 is the attempt's last have no rescue.
  - Disproofs by arm.
  - The accepted rate by quarter of the run (drift).
- **E4, a single call.** The baseline's round-1 accepted rate and cost per accepted proof on
  held-out: what one call does, read for free.
- **Cost.** By arm:
  - charges, accepted attempts, cost per attempt and per accepted proof;
  - Lean seconds per attempt and per accepted proof.

  Also all charges of the dev and held-out phases.

### 8.7 Integrity and sensitivity

- **Integrity.** By arm:
  - valid and harness-error records;
  - statuses;
  - unverifiable verdicts, refusals and `max_tokens` stops;
  - served-model mismatches;
  - capped attempts, and capped attempts accepted;
  - calls over their worst case;
  - solo retries;
  - final checks with a build lap over 30 s, and the largest lap.

  Also usable and complete problems; the missing cells, listed by arm, problem and
  repetition; the problems left out of H1; the (problem, repetition) pairs without a valid
  record in both arms; and, per arm, the records left out because the other arm has none.
- **Sensitivity of H1,** each with the same test and intervals:
  1. repetitions where either arm's attempt is unverifiable dropped, in both arms;
  2. problems with any unverifiable attempt dropped;
  3. complete cases only;
  4. problems without the "(Lean)" flag;
  5. problems without a short reference proof and without a polarity contradiction;
  6. an unstratified bootstrap.

### 8.8 Stop rules and the owner's decisions

- **S1.** The freeze picks the baseline: no configuration beat it by more than 2 points at most
  3 times its cost. The held-out phase is not run.
  - The result is "the search kept the baseline", with the dev table.
- **S2.** Fewer than 5 of the 48 dev problems were ever accepted, in any configuration and
  repetition of the grid and confirm stages. `analyze.py` checks it first, before any freeze
  exists. No freeze is written and the held-out phase is not run.
  - The result is the dev table and the cost of finding that out, with any planned dev cells
    that have no record.
  - At Haiku's likely rates on these problems, S2 is a real possibility (section 9).
- **Decision rules for the owner** after the held-out phase:

  | Reading | Decision |
  |---|---|
  | HOLDS UP, with H3 not DEARER | Adopt the frozen configuration for this model on LTS |
  | HOLDS UP, with H3 DEARER | Weigh accepted proofs against cost; adopt only if a proof is worth the extra |
  | NO DIFFERENCE, with H3 CHEAPER | Adopt it as the cheaper setup |
  | NO DIFFERENCE, otherwise | Keep the baseline |
  | REVERSED | Keep the baseline |
  | INCONCLUSIVE | Keep the baseline; a larger study is the owner's call |

  None of these is a claim until the owner approves its wording.

### 8.9 What is not done

- No model-based or human grading: the checker decides.
- No pooling across studies.
- No analysis of the proofs' mathematical content.
- No re-run of accepted proofs outside the study's checker.

## 9. Sample size and power

`power.py` simulates the whole registered procedure, S2 applied after the confirm stage as at
G2 (output: `power_output.md`, `python power.py` with its defaults: 400 simulated studies per
row, seed 20261218). Each problem has a per-round chance of an accepted file, drawn from a Beta
distribution (concentration 0.6) with the given mean. Under the alternative, a feedback round is
worth one fresh try; under the null, rounds after the first add nothing. These are planning
figures, not results.

| Scenario | Per-round rate | S2 | S1 | Holds up | No difference | Inconclusive | Reversed | Mean Δ_H | 95% half-width |
|---|---|---|---|---|---|---|---|---|---|
| rounds = fresh tries | 0.02 | 0.82 | 0.06 | 0.01 | 0.12 | 0.00 | 0.00 | +0.3 | 1.2 |
| rounds = fresh tries | 0.04 | 0.25 | 0.17 | 0.10 | 0.39 | 0.07 | 0.02 | +0.7 | 1.6 |
| rounds = fresh tries | 0.08 | 0.01 | 0.12 | 0.44 | 0.19 | 0.23 | 0.01 | +2.1 | 2.2 |
| rounds = fresh tries | 0.15 | 0.00 | 0.03 | 0.83 | 0.04 | 0.10 | 0.00 | +4.5 | 2.8 |
| rounds = fresh tries | 0.25 | 0.00 | 0.00 | 0.95 | 0.00 | 0.04 | 0.00 | +7.8 | 3.4 |
| rounds = fresh tries | 0.40 | 0.00 | 0.00 | 1.00 | 0.00 | 0.00 | 0.00 | +12.9 | 3.8 |
| null: rounds add nothing | 0.08 | 0.03 | 0.20 | 0.01 | 0.58 | 0.17 | 0.01 | +0.1 | 2.1 |
| null: rounds add nothing | 0.25 | 0.00 | 0.23 | 0.02 | 0.07 | 0.65 | 0.02 | −0.0 | 3.3 |

Points are percentage points.

- **Low rates.** At a per-round rate of 2%, the study stops at S2 in most simulations (82%). A
  real gain holds up in 44% of simulations at 8%, and in 83% or more at 15% and above.
- **The null.** HOLDS UP comes out in 1–2% of simulations, below the nominal 2.5% per side.
- **Unknown rate.** We do not know Haiku's rate on these problems. The smoke test gives a first
  look, and the grid a better one. Neither changes the design.

## 10. Smoke test and gates

- **G0** ($0, before registration):
  - the split is complete and reproduces;
  - `study check` reports no problem;
  - the sentinel passes;
  - the test suite and `selftest_analyze.py` pass.
- **G1, after the smoke test.**
  - Checks:
    - every configuration ran as registered (calls, rounds, tries);
    - refusals and `max_tokens` stops were counted;
    - every final check's build lap was under 30 s.
  - `project_cost.py --phase smoke` gives the measured cost per attempt and the projected cost
    and hours of the rest.
  - **Nothing further runs until the owner approves the search and its cap.**
  - A failure that stops a configuration from running as registered is fixed as a deviation.
    Nothing changes because of what the smoke test accepted.
- **Checkpoint** after the grid stage: the confirm stage and the held-out phase are projected
  again from the grid's records. If they would exceed the approved cap, the run stops for the
  owner.
- **G2,** before the freeze:
  - `analyze.py` applies S2 and checks that every planned dev cell has a valid record;
  - only if it prints "the freeze may run", `freeze.json` is written, committed and pushed;
  - the held-out phase is projected for the frozen configuration.
  - **The owner approves the held-out phase and its cap, or the study ends.**
- **G3:** the held-out phase runs once, then `analyze.py`.

## 11. Supervision and stop rules

Paid phases run only under `run_phase.sh` (`RUNBOOK.md`).

- **Refusals.** It refuses to start without:
  - the owner's approval for that phase (`APPROVED`);
  - an approved total cap (`CAP_USD`, at most the spec's $140);
  - the API key, checked without printing it;
  - for the held-out phase, the commit on the remote branch;
  - no other supervisor, study command, reference check or sentinel running (checked again
    before every resume);
  - a passing sentinel.
- **Watchdog stops.** Once a minute, `watch.py` checks for a reason to stop. The first one stops
  the run.
  - The kernel killed a process.
  - Less than 2 GB of disk is free.
  - The approved cap is reached. Cells that started and wrote no record count at their full
    reservation, as the protocol's budget charges them: before and after a run all of them,
    during a run those left by earlier runs (the run's own cells in flight are not yet charged).
  - A call was served by another model.
  - A final check spent over 30 s building.
- **A harness error** (exit 3, such as an API outage) is resumed after 5 minutes. The run stops
  instead when the LTS checker is broken (a check could not be stopped: the machine is unfit),
  when the run ended before any cell started (nothing recorded or reserved: not an outage),
  when a cell has failed 3 times with no valid record, or after 20 runs.
- **Leftovers.** Each check runs in a session of its own. Before every run, and on every stop
  after a run started, the supervisor kills the checks a run left behind, with their sessions.
  A process counts as a leftover only if its session's leader is a `check.sh` in the
  supervisor's own temporary directory, or is gone (an orphan of a dead check); other checks
  are logged and left alone. It removes its own temporary directories, and the
  `OMASubmission_<pid>` files of checks whose process is gone from the formal-conjectures
  checkout. A leftover that survives SIGKILL stops it.
- **Everything else stops** for the owner: another exit code, a watchdog that crashes 3 times in
  a row during a run (or once before or after one), or a TERM, HUP or INT to the supervisor. A
  stop sends the run SIGINT, then SIGKILL after 120 s.
- **Resumes.** A phase stopped by an outage or a crash is resumed from its recorded cells, with
  nothing about the design changed. A phase stopped by the cap resumes only after the owner
  approves a higher cap, recorded in `DEVIATIONS.md` and committed first. A stop on a served
  model or a build lap resumes only when the owner, having looked at the record, starts the
  supervisor again (recorded in `RUNLOG.md`): those two reasons look only at records written
  since the supervisor started.

## 12. Budget and cost projection

- **Prices** (`pricing.py`, read 2026-11-24): $0.10 per million input tokens and $0.50 per
  million output tokens. They are re-checked against the live pricing page on the day of the
  first paid call, and recorded in `price_check.md`.
- **Worst case per call:** about $0.02 at these prices, for a prompt at its 32,000-token limit
  and every output token used; about $0.20 for an attempt of 10 calls. The limit is estimated
  at 4 characters a token, and Lean's symbols can take more tokens, so this is approximate.
- **The adapter's bound** is looser: it bounds a prompt by its bytes, at the long-prompt price,
  about $0.43–0.48 a call. It sets each attempt's reservation and cost cap: the lesser of $1 and
  the configuration's calls times the bound (about $0.45 for 1 call, $0.90 for 2, $1.00 for 3
  or more). Charges are the recorded usage, not the bound.
- **The spec's cap:** `budget.max_cost_usd` $140 for all phases together.
  - $60 of it is a held-out reserve the search may not spend.
  - Each attempt reserves its cost cap while it runs. A cell that started and wrote no record
    (a stopped run) is charged that reservation for good; a re-run reserves again.
  - The owner's hard cap is $150.
- **The owner's cap** is approved at each gate as a total for all phases so far (`CAP_USD`), at
  or below the spec's cap: the watchdog compares it with all charges of the study.
- **Design projection** (before any call; assumed token counts, not measurements):

  | Phases | Attempts | Central | Pessimistic | Machine time |
  |---|---|---|---|---|
  | smoke | 36 | about $0.75 | about $1.75 (at most $3.06 if every call used its worst case) | 1–2 h |
  | all paid phases (smoke, grid 576, confirm ≤ 384, held-out 960) | ≤ 1,956 | about $33–38 | about $76–90 | about 31 h central, 56 h pessimistic |

  The smoke test replaces these with measured figures for each phase (G1).
- **Lean time,** not money, is the binding resource. On a 4-CPU machine with 2 checks at a time,
  the paid phases take days, with two pauses for the owner.

## 13. Deviations

- **Any change after the registration commit is a deviation.** That covers the split, the spec,
  the analysis, the adapter or its prompts, and the run procedure. Each is committed with its
  reason to `DEVIATIONS.md` before the phase it affects, and reported with the results.
- **Allowed before the freeze, as deviations:** only changes that make a configuration run as
  section 5 describes, such as fixing a crash, a harness error or a wrong price.
- **Never changed** on the basis of smoke or dev outcomes: the prompts, the knobs, the caps, the
  freeze rule.
- **Sealed by the freeze.** The held-out phase refuses to start if, after the freeze, any of
  these changed:
  - the split;
  - the held_out, objective or stats section of the spec;
  - the adapter's options or provenance.
- **Split edits.** `split.json` cannot change once dev records exist: its hash is in the
  provenance.

## 14. What this study cannot show

- **This setup only.** The results hold for this model at one effort, these prompts, at most 10
  calls, and these 12 configurations.
- **Failure classes are coarse.** E3's classes come from the checker's short reasons. A file that
  fails on a name Mathlib renamed (a stale name from training) is "does not compile" like any
  other compile error; the two cannot be told apart.
- **The problems are not LTS's open frontier.** They are problems LTS had already accepted a
  proof of, with a proof of at most 60 KB, in files that import no other formal-conjectures
  module. That favours easier problems. The rates say nothing about unsolved problems.
- **Exposure.** The merged proofs are public and may be in the model's training data. The
  "(Lean)" sensitivity analysis and the rescue by failure class show some of this, not all.
- **Open stratum.** "Open" problems with an accepted proof may be variants or misformalizations.
  Their results are reported as a subgroup.
- **One search.** A configuration that holds up was found by this search on 48 problems. Other
  searches might find others.
- **Unequal arms.** The arms differ in calls, checks and cost, by design. H3 and the cost table
  report what that costs.

## 15. Licences: what is committed and what is not

- **The problem texts belong to others.**
  - The catalogue's statements come from OEIS, MathOverflow and Math StackExchange (CC BY-SA
    4.0) and from sites such as erdosproblems.com, whose authors keep their rights.
  - The formal-conjectures sources and the LTS code and proofs are under Apache-2.0.
- **Never committed or published:**
  - prompts and problem texts;
  - model output: files, plans and transcripts;
  - the attempt records (`attempts.jsonl`), which hold all three;
  - the merged proofs.

  The study's `.gitignore` keeps them out.
- **Committed:**
  - ids, declarations, file paths and hashes;
  - numbers such as times, sizes and verdicts;
  - the checker's short reasons.
- **Nothing goes to Left to Solve** (no pull request, no wiki entry) without the owner.

## 16. Files and hashes

SHA-256 of each file as committed in the registration commit. This file cannot carry its own
hash; the registration commit fixes it.

**The split, as the freeze checks it** (SHA-256 of the JSON list of ids):

| What | SHA-256 |
|---|---|
| held-out ids (240) | `8a22649cdbac1297c0d8a9cbabb76b50c40edbb798e95b1e3fd575abd4faef32` |
| dev ids (48) | `ea1c157740a93dcf33a38423afac7a0fa9ae099d54ce6f36c7bd97bbe59458fc` |

**Study directory (`studies/2026-12-lts-search-haiku/`)**

| File | SHA-256 |
|---|---|
| `study.yaml` | `79d89d1910e4e09e4a861bf954c61143e4a794b2b6de7d6cf0220dc7ff21087a` |
| `split.json` | `9a16d67767b8497a284e93a444e91f0659e8750f4339f22e9bde7dd73793200b` |
| `snapshot.json` | `eae192206591272519ede8308e0ce113bf35408d4e3f9623d9aea1e2974c4b59` |
| `refs.json` | `f3e773da480b23477d732a7e81604969a4dd37a256605ebaa1d600785778e7d2` |
| `refcheck.json` | `182e7e5c7990fc49036287173a64534a185a2d2499dc21271ee0be4abc0ff648` |
| `candidates.json` | `d6f910353aeffcf38ae90c1b7d008dc2dafbffb8b0ea8473461fc31d1ab12537` |
| `select_tasks.py` | `20496c47201a4801be5f31e9681de1f1a71384e36c1603a758a835d1dcb5c4fa` |
| `fetch_refs.py` | `04bce44d96e207804d76ffcb3106d5e617ecd69c6bd4342dc2438b9182f11d0d` |
| `refcheck.py` | `74a092889b70e97e3d573e7e28fb2b025e6e15ce69b1d500c5d0f4ac338700cf` |
| `analyze.py` | `67a7cb83cd6ab70f321d871bebead3b4f72d97dfbd158a7f7eb10836fe91dc0a` |
| `selftest_analyze.py` | `b4cee719aba3c21faa8245127564617e12e93cc8c3b315eee0b47759908a8d5f` |
| `power.py` | `3bef3b0bee5411da415ba45a58f0e7d7c13123c1c8f83d2b8a67309c2051fa19` |
| `power_output.md` | `c8701aa15c0b39948cbfe908626e49fd8c156b164b898979a12836032fa1b651` |
| `project_cost.py` | `7c05bf1b13c7d80f3fdebc19ae0d433bfb4c7d966505c5b9dccd162ff60b9845` |
| `sentinel.py` | `0b64f38187664750e0a10aedbe45f2b7753edc8d19b14fcaad1f3c5dbd33a8aa` |
| `watch.py` | `039f4ebbfdcb8e4c5d47e36d340cb83762bd44bf5b1c2ad39f8235e15296ac32` |
| `run_phase.sh` | `caf642f30e1c32b9d6606a2ac7ca62dab54309782c26050f4c555aa7436cff9b` |
| `RUNBOOK.md` | `7be38ac9f7c59eb3944eb8ba3c698428e399b26ab0b7048e97742893c08b76ce` |
| `price_check.md` | `8fc7306d44e418fcf829fb51416668cbae75103fb3558a333d936f32bec2fd23` |

**Core (`src/harnesslab/`)**

| File | SHA-256 |
|---|---|
| `cli_study.py` | `f211f1184d0f50cec99715698757ee99b581c0a2d92d9df441ed594e9db4ce9a` |
| `contract.py` | `17ac355163cd9885007e29550a75158c7af193f47a4937dd14be03584b7572fe` |
| `stats.py` | `060ea80df396e279b485b2f58ff3ef6549e9fd102f5d5e17d0f5b37271d38011` |
| `spec.py` | `cb3b1fd60deb22fb13fa390f8f220f48447a7993293ae36e6e4b979cebcffd4b` |
| `protocol.py` | `506fc7e43ed33b258a31c256e842d2bfc90399d5bc3f153dc7b286bcf558c0c5` |
| `store.py` | `c8add8857e5f9c742de9f7b107a7758bd6b64c8d4fa027ff6a3f925e6742a72e` |
| `budget.py` | `71bf9694c6dba1273462e4eeb0481ba7d34a69aa79d58d3d6d3cf1dd5d233ad9` |
| `runner.py` | `bed28d781f7f124886a094975ac89b608e0e2bcb6232e7c90da738e92de02b08` |
| `search.py` | `334cd37f4837c804c0c1164efe72454f97b65088749d7d220897d02618ce3caa` |
| `objective.py` | `9e4d7c5a3e12067c13c8b796b12e528e899886f46ccfb7cd68857f0fc093441f` |

**Lean (miniF2F) adapter, which this adapter builds on (`src/harnesslab/domains/lean/`)**

| File | SHA-256 |
|---|---|
| `prover.py` | `c6aaf14a3e0e57a6a36862def6dffbce6e807d2441d9b5fc10b196f750f25882` |
| `llm.py` | `c905c7079854edb98750f2a0701a4e818807933b3c167e12882fb28c2e70589e` |
| `pricing.py` | `b15a468b82a1dce0f26493fbfff9ddaab679d0281ea228fdccbeeaee6eb965ed` |

**This adapter (`src/harnesslab/domains/lean_lts/`)**

| File | SHA-256 |
|---|---|
| `adapter.py` | `d1b8f6d758de2c7e6e679f416fdfebbc598cf3b86ee5fd731efc0d0f5cc8bef3` |
| `prover.py` | `65a36f43c329759592b109a36b18448644d74aa88a6d9fc07742a5b3da8c41ed` |
| `prompts.py` | `badee01b7e31a3705aa306f67a922eac8a10b68b437468607d6e2973dd55cecf` |
| `checker.py` | `711817cd26205e31e6c003a2a62c985128454ac07f165c43c495e12ab70a9352` |
| `verifier.py` | `7414bc905f496deff2a23bdef91b9e5f1dbdeaf80d1df743c0926d1066b53cd8` |
| `tasks.py` | `0ce1f79b629447a046d50ffda3e341a9e493adc36eaba2a5ff99e9449cf523e2` |
| `workspace.py` | `379f41938d5defb5fb1c28359d41f6402becfb99d80baf1ab38132cfcdaf2411` |

## 17. Disclosures

- **AI assistance.** This study was designed and coded, and will be run, with the help of Claude,
  a model by Anthropic. The model under test is also Anthropic's.
- **Funding:** none.
- **Competing interests:** the author is building Annealab, a commercial service for tuning the
  configuration of AI agents, on Harness Lab, the open-source software used in this study.
- **Code and records.** If results are released, the code, the ids, hashes and numbers, and the
  analysis are released with them, whatever they show. Prompts, problem texts, model output and
  transcripts are not, for the licence reasons of section 15.
