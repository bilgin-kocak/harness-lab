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

## Registration

- **Commit:** [to be filled in by the commit after the registration].
- **Paid calls before registration:** none.

## Owner approvals

None yet.

## Stages

| Stage | Code commit | Started | Command | Result |
|---|---|---|---|---|
