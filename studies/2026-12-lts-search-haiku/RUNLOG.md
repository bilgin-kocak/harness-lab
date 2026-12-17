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

- **Commit:** [to be filled in by the commit after the registration].
- **Paid calls before registration:** none.

## Owner approvals

None yet.

## Stages

| Stage | Code commit | Started | Command | Result |
|---|---|---|---|---|
