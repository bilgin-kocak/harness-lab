# Results: does a configuration chosen by a registered search hold up on fresh Left to Solve problems? (Claude Haiku 5.5, lean-lts)

- **Status: on 2026-12-20 the owner approved the wording of these results, given in Turkish. This
  page renders it in English and adds the provenance lines below. Nothing is published.**
- **Registration:** `REGISTRATION.md` (commit `022e766`, 2026-12-19), before any paid call.
- **Registered result:** `analysis.json` and `analysis_stdout.txt` (the path on its last line made
  relative to the repository), the output of `analyze.py` run unchanged (its SHA-256 matches
  section 16).
- **Run details:** `RUNLOG.md`. Records (`*.jsonl`) and model output stay out of git (section 15).
- **Exploratory (not registered):** anything marked so was looked at after the data were seen. It
  changes no registered reading.

## 1. Bottom line

The configuration the registered search chose on the dev problems (planning on, 3 feedback
rounds, 1 try) did not beat the baseline (planning off, 1 feedback round, 1 try) on the fresh
held-out problems. The result is negative under the registered rule, and the registered decision
is to keep the baseline.

## 2. The run

- 960 of 960 cells ran: 240 problems × 2 repetitions × 2 arms. No harness error, no refusal.
- All 3,339 calls were served by `claude-haiku-5-5`.
- The held-out phase cost $11.24. All phases together cost $24.55, against the owner's cap of $35.
- One attempt, in the frozen arm, was unverifiable: its check went over the 5,000 MB memory cap.
  The two registered sensitivity analyses that leave it out give the same reading. Exploratory
  (not registered): counting it as accepted would not change the result either (11 against 11).

## 3. Registered results

| | Result | Reading |
|---|---|---|
| H1 (primary) | Frozen 10 of 480 attempts accepted, baseline 11. Difference −0.21 points, sign-flip p = 1.0, 90% interval [−0.83, +0.42] points | NO DIFFERENCE OF 3 POINTS OR MORE |
| H2 | The +2.08-point dev advantage did not appear on held-out (−0.21); held-out minus dev −2.29 points, 97.5% interval [−7.29, +1.53] points | CONSISTENT WITH DEV |
| H3 | Cost per accepted proof $0.756 against $0.334, ratio 2.26, 97.5% interval [1.45, 4.19] | DEARER PER ACCEPTED PROOF |

- **The success criterion is not met.** The frozen configuration was better on dev, so success
  needed H1 to read HOLDS UP (a significant gain on held-out).
- All six sensitivity analyses give the same reading.

## 4. How to read it

- **H1 does not mean "the configurations are equal."** In 231 of the 240 problems neither arm had
  an accepted attempt. With the baseline already at 2.29%, a 3-point drop was impossible. The
  result shows only that the frozen configuration did not raise the accepted rate by 3 points.
- **H2 does not mean "the dev advantage held."** Its interval is too wide to detect shrinkage.
- **The choice rested on a weak basis (exploratory, not registered).** The frozen
  configuration's dev lead (10 against 7 of 144 attempts) comes from one warm-up problem,
  `OeisA181076.a_4` (3 against 0). Without that problem the two arms are level on dev.
- **No new mathematical result.** The 21 accepted attempts fall on 9 problems: 5 warm-up, 4
  known, 0 open. Every one of them already has a merged proof on LTS.
- The only deviation to report with these results is D1 (`DEVIATIONS.md`).

## 5. Verification

- A read-only workflow ran three checkers, an adversarial verifier for each and a completeness
  critic. It found no blocker.
- Every number was recomputed from the raw records with independent code and agreed. A re-run of
  `analyze.py` produced a byte-identical file.
- Settled charges plus in-flight reservations peaked at about $32.1. The watchdog counts settled
  charges only, as registered.
