# Runbook: 2026-12-lts-search-haiku

The order of work for this study, with the four gates where it stops for the owner. The rules
are in `REGISTRATION.md`; where this file and the registration disagree, the registration wins
and the difference is a bug to fix (before the registration commit) or a deviation (after it).

Commands run from the repository root unless a step says otherwise. `S` is the study directory,
`studies/2026-12-lts-search-haiku`. `PY` is the repository's `.venv/bin/python`. The pinned Lean
toolchain must be on `PATH` (`~/.elan/bin`).

## Never

- Never print, log or commit an API key. Check it only with
  `[ -n "${HARNESSLAB_ANTHROPIC_API_KEY:-}" ]`.
- Never run a paid phase without the owner's approval for that phase and its cap.
- Never enable a refusal fallback: a refusal is a failure and is counted.
- Never commit or publish problem texts, prompts, model files, plans or transcripts. They are
  third-party texts (see `REGISTRATION.md` section 15). Only ids, hashes and numbers are
  committed. The `.gitignore` here keeps `*.jsonl` and `artifacts/` out of git.
- Never send attempts to Left to Solve (no pull request, no wiki entry) without the owner.
- Never publish anything or change the website from this study without the owner's approval of
  the claim.

## G0: ready to register ($0)

1. Workspace: the pinned LTS checkout and the formal-conjectures project with Mathlib built, at
   the adapter's default paths (or `HARNESSLAB_LTS_ROOT` and `HARNESSLAB_LTS_FC`).
2. Reference proofs (untrusted downloads, in a directory of their own):
   `PY -I S/fetch_refs.py --lts-root <LTS checkout> --out <refs dir>` writes `refs.json`.
3. Candidates: `PY -I S/select_tasks.py plan --depth 1.15` writes `candidates.json`.
4. Builds and reference checks:
   `PY -I S/refcheck.py --proofs <refs dir>` writes `refcheck.json` (about 3 hours; resumable).
5. Split: `PY -I S/select_tasks.py split --needed-out <file>`. If it lists candidates that still
   need a check (pending: a fault, or not yet reached), check them
   (`PY -I S/refcheck.py --proofs <refs dir> --candidates <file>`) and run `split` again, until
   it writes `split.json`. Then `PY -I S/select_tasks.py split --check` must say the split
   reproduces.
6. Copy `split.json`'s `smoke` ids into `study.yaml`'s smoke stage.
7. `PY -m harnesslab.cli study check S/study.yaml` reports no problem. It calls no model.
8. The sentinel passes: `(cd S && PY -I sentinel.py --proofs <refs dir>)`.
9. The tests pass: the full suite, `ruff format --check` and `ruff check`, and
   `PY S/selftest_analyze.py` (synthetic records only).
10. `REGISTRATION.md` section 16's hashes are filled in, its status line says registered, and the
    commit is pushed. That commit is the registration. `RUNLOG.md` records its hash in the next
    commit.

**Stop.** The owner approves the smoke test and its cap.

## G1: smoke test (paid, about $1)

```bash
APPROVED=smoke CAP_USD=<approved total for all phases so far> HARNESSLAB_LTS_REFS=<refs dir> \
  studies/2026-12-lts-search-haiku/run_phase.sh smoke <log>
```

It runs the 3 smoke problems with all 12 configurations once (36 attempts). Then:

1. Check that every configuration ran as registered: its calls, rounds and tries per attempt
   (`details.config`, `details.calls`, `details.rounds`); that refusals and `max_tokens` stops
   are counted; that every final check has a `check times` line with a build lap under 30 s.
2. `PY S/project_cost.py --phase smoke` gives the measured cost per attempt and the projected
   cost and hours of the grid, the confirm stage and the held-out phase.
3. Record the smoke test in `RUNLOG.md` and commit (records stay out of git).

**Stop.** The owner sees the measured cost per attempt and the projected total, and approves the
search (grid and confirm) and its cap. A smoke failure that stops a configuration from running
as registered is fixed as a deviation (`DEVIATIONS.md`, committed before the next paid run);
nothing is changed because of what the smoke test accepted.

## Search (paid)

```bash
APPROVED=grid CAP_USD=<approved total for all phases so far> HARNESSLAB_LTS_REFS=<refs dir> \
  studies/2026-12-lts-search-haiku/run_phase.sh grid <log>
```

Then the checkpoint, before the confirm stage: `PY S/project_cost.py --phase dev` re-projects
the confirm stage and the held-out phase from the grid's records. If the projection stays under
the approved cap, the confirm stage runs:

```bash
APPROVED=confirm CAP_USD=<approved total for all phases so far> HARNESSLAB_LTS_REFS=<refs dir> \
  studies/2026-12-lts-search-haiku/run_phase.sh confirm <log>
```

If it would not, stop and ask the owner.

## G2: freeze ($0)

1. The gate: `PY -I S/analyze.py`. `study freeze` checks neither of these itself.
   - S2 first (`REGISTRATION.md` section 8.8): if fewer than 5 dev problems were ever accepted,
     it writes the S2 result to `analysis.json`, prints "THE FREEZE MAY NOT RUN" and exits 2.
     No freeze is written; the study ends there.
   - Otherwise it checks that every planned dev cell has a valid record (exit 1 if not). Go on
     only if it prints "the freeze may run" and exits 0. It writes nothing then.
2. `PY -m harnesslab.cli study freeze S/study.yaml` writes `freeze.json`. If it froze the
   baseline (S1), the held-out phase is not run.
3. Commit `freeze.json` and push. The protocol refuses the held-out phase without a committed,
   unchanged freeze; `run_phase.sh` refuses it unless the commit is on the remote branch.
4. `PY S/project_cost.py --phase dev` projects the held-out phase for the frozen configuration.

**Stop.** The owner sees the dev table, the frozen configuration and the held-out projection, and
approves the held-out phase and its cap (or not; then the study ends here and says so).

## G3: held-out (paid, once)

```bash
APPROVED=heldout CAP_USD=<approved total for all phases so far> HARNESSLAB_LTS_REFS=<refs dir> \
  studies/2026-12-lts-search-haiku/run_phase.sh heldout <log>
```

Then `PY S/analyze.py` writes `analysis.json`. The registered results are its output, read as
`REGISTRATION.md` section 8 says. Report to the owner; publish nothing.

## The supervisor (`run_phase.sh`)

- **Refuses to start** without `APPROVED=<phase>`, a numeric `CAP_USD` of at most $140, the API
  key, and `HARNESSLAB_LTS_REFS`; for `heldout`, unless the commit is on the remote branch. It
  also refuses while another supervisor, study command (`harnesslab.cli` or the `harnesslab`
  script), reference check or sentinel runs.
- **Its own temporary directory.** The runs and the sentinel make their check directories in
  `$TMPDIR/harnesslab-supervisor-<hash of the study directory>`. A process counts as a leftover
  only if its session's leader is a `check.sh` there, or is gone (an orphan of a dead check);
  other checks are logged and left alone. It also removes `OMASubmission_<pid>` files of checks
  whose process is gone from the formal-conjectures checkout.
- **Start it in the foreground or with `setsid`.** A shell that starts it in the background
  ignores SIGINT for it (the log notes this); stop it with TERM then. The CLI always gets the
  default SIGINT, so the watchdog's stop reaches it.
- **Before every run**, including resumes:
  - it checks again that no other study command, reference check or sentinel runs;
  - it kills check processes a stopped run left behind, with their files; one that survives
    SIGKILL stops it;
  - it runs the sentinel and the watchdog (`--settled`), and measures the reservations already
    charged with no record (`watch.py --dangling-usd`).
- **Watchdog stops.** Once a minute, `watch.py` looks for a reason to stop. The first one stops
  the run with SIGINT, then SIGKILL after 120 s. The reasons:
  - the kernel killed a process;
  - under 2 GB of free disk;
  - the records' total charge, plus the reservations measured before the run, reaches
    `CAP_USD`;
  - a call was served by another model;
  - a final check spent over 30 s building.

  The last two look only at records written since the supervisor started: after such a stop,
  the owner looks at the record and, to go on, starts the supervisor again (noted in
  `RUNLOG.md`). The watchdog exits 10 for a reason to stop and anything else when it crashes. During a run,
  3 crashes in a row stop the run; before or after a run, one stops the supervisor.
- **Exit 3** is a harness error, such as an API outage. The run resumes after 5 minutes. It
  stops instead when the LTS checker is broken (a check could not be stopped), when the run
  ended before any cell started (nothing recorded or reserved, such as two valid records for a
  cell), when a cell has failed 3 times with no valid record, or after 20 runs.
- **Anything else stops,** and so does a TERM, HUP or INT to the supervisor: the run gets
  SIGINT, then SIGKILL after 120 s, and its leftover checks are killed. The log's last line says
  why; the owner decides what happens next.
- **Cells a stopped run left unfinished** have no record. The protocol's budget charges each its
  full reservation (its cost cap, at most $1) for good; a re-run reserves again. The watchdog
  counts those charges too: all of them before and after a run, those of earlier runs during
  one.

## If something goes wrong

- **The sentinel fails.** Do not run. Find out why: the workspace, a module that needs a
  rebuild, the machine's load. Fix the workspace, not the study. Record it in `RUNLOG.md`.
- **A kernel OOM kill.**
  - The checks it hit have records whose verdicts may be wrong; list them.
  - Changing anything (workers, memory cap) is a deviation, committed before the next run.
- **The cap is reached.** The phase stops. It resumes only after the owner approves a higher
  cap, recorded in `DEVIATIONS.md` and committed first.
