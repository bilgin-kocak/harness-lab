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

## Stages

| Stage | Code commit | Started | Command | Result |
|---|---|---|---|---|
| smoke | `022e766` | 2026-12-19 09:42 UTC | `run_phase.sh smoke` (`CAP_USD=3`) | 36 of 36 cells, valid records, no harness error; 11 accepted (all on the warm-up problem); charged $0.2995; ended 09:50 UTC |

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
