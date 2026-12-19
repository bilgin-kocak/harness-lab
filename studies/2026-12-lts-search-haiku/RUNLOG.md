# Run log

Times are UTC. Records (`*.jsonl`) stay out of git (`REGISTRATION.md` section 15); this log
holds what is needed to follow the run without them.

## Preparation ($0)

- 2026-12-17: workspace verified at the adapter's default paths: `lake build --no-build` of a
  study module and `FormalConjecturesUtil` up to date; `inspect_workspace` found no problem.
- 2026-12-17: `fetch_refs.py` fetched the 1,991 merged proofs of the pool at the LTS pin into a
  directory outside the repository and wrote `refs.json`.
- 2026-12-17: `select_tasks.py plan --depth 1.15` wrote `candidates.json` (339 representatives).
- 2026-12-17: `refcheck.py` built the 339 candidates' modules (batches of 24, no failure) and
  checked their merged proofs: 333 passed, 6 were unverifiable (4 over the 5,000 MB cap, 2 over
  300 s). No fault, no stop.
- 2026-12-17: `select_tasks.py split --needed-out` asked for 16 alternates (the other eligible
  problems of 4 files whose representative did not qualify); `refcheck.py --candidates` built
  and checked them: all 16 passed (2 of them peaked over 2,500 MB, so are not eligible).
- 2026-12-17: `select_tasks.py split` wrote `split.json` (48 dev, 240 held-out, smoke ids in
  `study.yaml`); `split --check` reproduces it.
- 2026-12-17: `study check` found no problem. The test suite passed (833 passed, 25 skipped),
  and so did the lean-lts real-Lean tests (6) and `selftest_analyze.py` (26 checks, synthetic
  records only).
- 2026-12-17, sentinel (`sentinel_log.txt`):
  - 19:35 UTC: OK (rule then: 0.5 to 2 times the reference time; one proof at 0.51).
  - The rule became "at most twice plus 10 s": the lower bound guarded nothing (a pass is still
    needed) and the reference times were taken under load.
  - 20:14 UTC: FAILED. The first two proofs took 69 s and 68 s (reference 20 s and 17 s), the
    rest were normal, `lake build --no-build` took 14.5 s (7.7 s before). The machine was idle.
  - 20:17 UTC, run again: OK, the same two proofs in 22 s each. A cold file cache after a
    quiet spell, so the sentinel now warms up with 2 untimed checks first.
  - 20:20 UTC, with the warm-up: OK (warm-up 23 s and 22 s; every proof within 1.05 to 1.35
    times its reference time, but one at 0.48, the proof whose reference check ran slow).

## Registration

- **Commit:** `022e7669906d5d695f96c2e52a59dbfeb6fc8dd3` (2026-12-19, pushed before the first paid
  call).
- **Paid calls before registration:** none.
- 2026-12-19, 09:30 UTC: prices re-checked against the live pricing page (`price_check.md`):
  unchanged.

## Owner approvals

- 2026-12-19: the smoke test, `CAP_USD=3`.
- 2026-12-19, after G1: the search (grid and confirm) as registered, `CAP_USD=20` (the total
  for all phases so far, the smoke's $0.30 included).
- 2026-12-19, after G2: the held-out phase, `CAP_USD=35` (the total for all phases, the $13.31
  already charged included).

## Stages

| Stage | Code commit | Started | Command | Result |
|---|---|---|---|---|
| smoke | `022e766` | 2026-12-19 09:42 UTC | `run_phase.sh smoke` (`CAP_USD=3`) | 36 of 36 cells, valid records, no harness error; 11 accepted (all on the warm-up problem); charged $0.2995; ended 09:50 UTC |
| grid | `d6de90a` | 2026-12-19 10:06 UTC | `run_phase.sh grid` (`CAP_USD=20`) | 576 of 576 cells, valid records, no harness error; 26 accepted, on 4 problems; charged $8.3560; ended 12:29 UTC |
| confirm | `89ca2cd` | 2026-12-19 12:35 UTC | `run_phase.sh confirm` (`CAP_USD=20`) | 384 of 384 cells, valid records, no harness error; 20 accepted, on 4 problems; charged $4.6526; ended 13:55 UTC |

## Smoke test (G1)

- The machine had restarted 4 minutes before (an empty file cache). Before the supervisor
  started, the formal-conjectures project's `.olean` files were read once into the file cache
  (3 minutes). The study's files were not changed.
- Supervisor: started with `setsid`; SIGINT was not ignored. The sentinel passed before the run
  (09:39 UTC, every proof within 0.34 to 0.92 times its reference time) and after it (09:50 UTC).
  The watchdog never objected.
- G1 checks (`g1_check.py`, written after the registration; it only reads the records):
  - every record's configuration matches the stage plan; no attempt used more rounds than its
    configuration allows; the 30 attempts that ran out used every try and round; planning
    configurations made one plan call per try;
  - refusals: 0; `max_tokens` stops: 0;
  - all 131 calls were served by `claude-haiku-5-5`;
  - every final check (12) has a build lap, at most 6.2 s.
- Round outcomes: 21 rounds gave a file and 84 gave none.
  - All 84 were on the two Erdős problems. On both, every round of every configuration ended with
    an explanation and no file (the prompt allows "explain briefly why you cannot"). The model
    called Erdős 701 open, and Erdős 785 (Chen-Fang variant) a published theorem it could not
    formalize.
  - The warm-up problem got a file in every round, and 11 of 12 configurations were accepted. The
    baseline was the one rejected: its single file did not compile.
  - Accepted proofs of a warm-up problem are not new results: these problems have merged proofs.
- Measured (`project_cost.py --phase smoke`): $0.0083 per attempt on average (by configuration
  $0.0043 to $0.0142), 131 calls, 507,129 output tokens. All 12 configurations are feasible
  (at most 3 times the baseline's cost).
- Projection from these records (the smoke's own method; nothing here is a result):

  | Phase | Central | Pessimistic |
  |---|---|---|
  | grid (576 cells) | $4.79, 1.3 h | $9.88, 2.7 h |
  | confirm (<= 384 cells) | $2.02, 0.6 h | $8.48, 1.9 h |
  | held-out (960 cells), dearest frozen configuration | $9.95, 2.5 h | $22.39, 4.2 h |
  | all paid phases after smoke | $16.76, 4.4 h | $40.74, 10.2 h |

  These figures are far below the design projection (section 12), mainly because rounds without
  a file make no Lean check and cost little. Dev problems on which the model writes files will
  cost more per attempt than the smoke's mean.

## Grid stage and checkpoint

- The machine had restarted again before the run; the `.olean` files were read into the file
  cache again (7 s). The sentinel passed before (10:04 UTC) and after (12:29 UTC) the run; the
  watchdog never objected.
- Checks on the grid records (`g1_check.py . dev grid`): every configuration as planned; no
  harness error, no refusal; 183 `max_tokens` stops (counted as rounds without a file); all 2,377
  calls served by `claude-haiku-5-5`; every final check that built has a build lap of at most
  6.3 s. One final check has no build lap: its file was rejected by the lint (`sorry`) before any
  build.
- Rounds: 1,709 without a file, 183 stopped at `max_tokens`, 59 with a file. On the 5 open
  problems no round gave a file (210 rounds). On the 39 known problems 16 rounds gave a file.
- Accepted: 26 attempts on 4 problems, 3 warm-up problems and 1 known problem
  (`Erdos507.erdos_507.variants.upper_trivial`, once). All 4 have merged proofs on LTS. No
  unverifiable verdict.
- Checkpoint (`project_cost.py --phase dev`, then the protocol's own ranking, read-only): the
  confirm stage will run planning with 3 feedback rounds and 1 try, planning with 1 feedback
  round and 2 tries, planning with no feedback and 1 try, and the baseline. Charged so far
  $8.66.
  - This set at its grid means costs about $4.70 for the confirm stage ($7.05 at 1.5 times), so
    about $13.40 to $15.70 in all: under the approved $20.
  - `project_cost.py`'s pessimistic figure for the confirm stage is $29.25: the 3 dearest
    feasible configurations, each at its dearest problem's cost times 1.25 on every problem.
    The confirm stage repeats the same 48 problems, so this bound was not taken as the
    projection. The watchdog stops the run at $20 in any case; a stopped confirm stage would
    leave planned cells without a record and the freeze could not run (gate G2).
  - The confirm stage runs under the approved cap.

## Confirm stage and gate G2

- The sentinel passed before (12:33 UTC) and after (13:55 UTC) the run; one run, exit 0, no
  watchdog stop, no reservation left without a record.
- Checks (`g1_check.py . dev confirm`): every configuration as planned; no harness error, no
  refusal; 98 `max_tokens` stops; all 1,408 calls served by `claude-haiku-5-5`; build laps at
  most 5.8 s.
- The confirm stage ran the 4 configurations the protocol chose from the grid: planning with 3
  feedback rounds and 1 try, planning with 1 feedback round and 2 tries, planning with no
  feedback and 1 try, and the baseline. Charged in all (smoke, grid, confirm): $13.3081.
- Held-out re-projection the checkpoint asks for (from the grid's records, `project_cost.py
  --phase dev`): if the configuration later frozen is frozen, $11.47 central (3.0 h) and $62.44
  pessimistic.
- Gate G2 (`analyze.py`, exit 0): "S2 does not apply: 5 of 48 dev problems were ever accepted";
  no planned dev cell without a valid record; "the freeze may run. Nothing written."
- Independent verification before the freeze (3 checkers, 3 adversarial verifiers and a critic,
  each recomputing from the raw records; read-only). No finding blocks the freeze:
  - all 996 paid records complete and consistent; every call's cost recomputes exactly from its
    usage; no dangling reservation; no call reached the long-prompt tier;
  - the confirm set and the freeze ranking reproduce, by independent code and by the
    protocol's own;
  - all 57 accepted verdicts are consistent LTS acceptances; every accepted problem has a
    merged LTS proof of the same polarity, so none is a new result;
  - what the owner should know (major, not blocking): S2 is avoided with no margin (two of the
    5 problems rest on one accepted attempt each); freezing rather than keeping the baseline (S1)
    turns on one attempt (the baseline is 0.0008 below the 2-point band); 44 of the 46 dev
    acceptances are on 3 warm-up problems.
  - The checkpoint's reading of "the projection" is recorded as `DEVIATIONS.md` D1.
- The confirm plan was committed before the freeze, so the freeze's recorded commit holds it.

## Freeze

- 2026-12-19 14:31 UTC: `study freeze --yes` froze planning on, 3 feedback rounds, 1 try
  (`dd5d63b71353`), against the baseline (planning off, 1 feedback round, 1 try). `freeze.json`
  sha256 `7b2d31f5523a6e640bc9d77a91c4b1fc62d712164ca3c4847a34f9b814c5f4f6`, `git_head`
  `1360c9d`; committed in `1942607` and pushed before any held-out call.
- The ranking it applied (the 4 confirmed configurations, 3 repetitions, 144 attempts each):

  | Configuration | Accepted | Rate | $/attempt | $/accepted |
  |---|---|---|---|---|
  | planning, 3 feedback rounds, 1 try (frozen) | 10 | 0.0694 | 0.0155 | 0.2236 |
  | planning, 1 feedback round, 2 tries | 8 | 0.0556 | 0.0189 | 0.3399 |
  | baseline | 7 | 0.0486 | 0.0084 | 0.1724 |
  | planning, no feedback, 1 try | 6 | 0.0417 | 0.0058 | 0.1399 |

  Within 2 points of the best rate only the second configuration, dearer per accepted proof.
- Held-out projection for the frozen configuration (`project_cost.py --phase dev`, all dev
  records): $11.48 central (3.1 h), $61.80 pessimistic (each arm at its dearest dev problem's
  cost times 1.25 on every problem). At the two arms' dev means, 480 attempts each cost $11.47;
  at 1.5 times, $17.20. Charged so far: $13.31.
- The held-out phase waits for the owner's approval and cap.
