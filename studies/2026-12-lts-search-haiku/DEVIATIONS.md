# Deviations from the registration

Any change after the registration commit (`REGISTRATION.md` section 13) is recorded here, with
its reason, and committed before the phase it affects. Each entry says when it applies, how it was
decided (what was and was not looked at) and what it changes.

The study was registered on 2026-12-19 (commit `022e766`). No change to the split, the spec, the
analysis, the adapter, its prompts or the run procedure has been made since.

## D1. The grid checkpoint's projection (a reading of the procedure, recorded after the fact)

- **When:** 2026-12-19, between the grid stage (ended 12:29 UTC) and the confirm stage (started
  12:35 UTC). Recorded here after the confirm stage, at gate G2, because an independent review
  pointed out that it had only been written in `RUNLOG.md`.
- **What the registration says:** section 10, "the confirm stage and the held-out phase are
  projected again from the grid's records. If they would exceed the approved cap, the run stops
  for the owner." It does not say which projection.
- **What was done:** the confirm stage ran under the owner's approved total of $20. With $8.66
  charged, the protocol's actual confirm set at its grid means projected about $4.70 ($7.05 at
  1.5 times), under the cap. `project_cost.py`'s pessimistic figure, $29.25 for the confirm stage
  (each of the 3 dearest feasible configurations at its dearest problem's cost times 1.25, on
  every problem), would have exceeded it, and was not taken as the projection.
- **How it was decided:** from the grid's costs only, before any confirm record existed; the
  watchdog stopped any run at $20 in any case. Nothing about which configurations were accepted
  entered the decision.
- **What it changed:** nothing in the records or the analysis. The confirm stage charged $4.65;
  the total is $13.31. The held-out re-projection the checkpoint also asks for is in `RUNLOG.md`
  (gate G2).
