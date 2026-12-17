# The `lean-lts` adapter (version 1)

Status: code and tests only. No model has been run on these tasks, so there are no results.

`lean-lts` is a second Lean domain. Its tasks are the catalogued problems of the Left to Solve
(LTS) repository: open conjectures, known results and warm-up problems stated in Lean by
google-deepmind/formal-conjectures (FC). An attempt is one complete Lean file. It passes only when
LTS's own checker, `tools/check.sh`, accepts it at the pinned commit.

## What is pinned

All pins live in `src/harnesslab/domains/lean_lts/workspace.py`. `inspect_workspace` refuses to
run when any of them differs.

| Thing | Pin |
|---|---|
| LTS repository | commit `0b985ef97b04` (2026-12-17) |
| formal-conjectures | commit `9097e2f90e66`, the catalogue's `upstreamCommit` |
| Lean | `leanprover/lean4:v4.33.1` |
| Mathlib | rev `0df444a360ea`, from FC's lake manifest |
| Checker files | SHA-256 of `tools/check.sh`, `lint.py`, `oma_guard.lean`, `oma_audit.lean`, `oma_stage.lean`, `large_proofs.txt` and `data/catalog.json`, `placeholders.json`, `extra.json` |
| FC build files | SHA-256 of `lakefile.toml` and `lake-manifest.json` |
| Control proofs | SHA-256 of 8 warm-up proofs merged on LTS |

## How a file is checked

The checker is not copied into this repository. It runs from a sparse checkout of LTS at the pin,
exactly as LTS runs it:

1. Each check gets a private temporary root: `tools` and `data` link to the pinned checkout, and
   the file is written to `proofs/<id>.lean`.
2. `bash tools/check.sh proofs/<id>.lean verdict.json` runs in that root with `OMA_FC` set and a
   reduced environment (no API keys, no proxy variables).
3. The process runs in its own session. It is killed on the wall-clock limit, or when the
   session's anonymous memory (RssAnon + RssShmem, which does not count Mathlib's mapped `.olean`
   files) passes the cap.
   - A kill reaches every process of the session. check.sh starts Lake and Lean under GNU
     `timeout`, which gives them process groups of their own, so killing check.sh's group alone
     would leave Lean running.
   - A check returns only once its session is empty.
   - The runner needs Linux, because it reads `/proc`.
4. The verdict is `accepted`, `rejected` or `fault`. A pass also needs the verdict to match the
   task: same problem, same declaration and module, `OMA.solution` or `OMA.disproof`, and LTS's
   exact accepted reason. Anything else accepted is `unverifiable`, never a pass.

Timeouts, memory kills, faults and a missing verdict are `unverifiable`, not failures and not
passes.

If Lean was killed by a signal, check.sh reports `does not compile (exit N: killed)`. LTS does
not charge that to the author; it checks the file again, alone. The adapter does the same: it
checks the file once more with no other check running. If Lean is killed again, the result is
`unverifiable`. The first run's reason, times, memory and log tail are kept with the verdict, and
the verdict's duration counts both runs. A check waiting to run alone holds no slot, and checks
queued after it do not start before it.

If a process of a check survives 30 s of kills, the check is `stuck`. The runner then starts no
further check, every later attempt is `unavailable` and every later verdict raises a harness
error, so the study stops. check.sh's output goes to a file, not a pipe, so a surviving process
cannot keep the check from returning.

LTS's own limits stay LTS's verdicts. For example, `timeout: over 30 minutes` is a rejection on
LTS, so it is a failure here.

### Self-check

Before its first attempt, and before any model call, the adapter checks two files. The control
proof `ComplexityTheory.coP_eq_P` must pass, and a file that cannot compile must fail.

If either check gives another result, the attempt is `unavailable`: no model call is made and
nothing is charged. The core records no outcome for it, stops the phase, and runs the cell again
once the checker is fixed. The failure is final for the adapter: every later attempt is
`unavailable` in the same way, and every later verdict raises a harness error. A broken workspace
therefore cannot turn attempts into silent failures. The self-check does not count against any
attempt's time.

### Checks done here (no model, $0)

| Check | Result |
|---|---|
| 8 merged warm-up proofs | All accepted. 12–56 s each; peak anonymous memory about 550–750 MB. |
| 7 broken files | All rejected. `sorry`, `axiom`, `native_decide`, a string literal and a changed target were caught by lint; a shadowed statement by LTS's statement guard; a wrong proof by Lean. |
| A check killed by the memory cap or the time limit | No Lean or Lake process left. With the earlier kill (check.sh's process group only), `lake env lean` kept running. |

`tests/test_domain_lean_lts_real.py` repeats these checks, plus the adapter path with a scripted
model. It runs only when `HARNESSLAB_LTS_ROOT` and `HARNESSLAB_LTS_FC` point to a prepared
workspace. `tests/test_domain_lean_lts.py` covers the rest with fakes: no network, no key and no
Lean.

## Scope of version 1

- Included: catalogue problems of kind `open`, `known` or `warmup`.
- Excluded: value problems, whose answer is a placeholder; reductions; and new statements under
  `statements/`.
- A split that lists a value problem is refused before anything runs. Tasks are loaded
  (`load_tasks`) per phase, as the core asks for them. Before the freeze, held-out tasks are
  touched only by `audit_split`, which checks that each one's source still has its pinned hash;
  nothing from them reaches a prompt or the cost bound.
- The search space has 12 configurations: planning (off/on), in-loop check rounds (0, 1 or 3) and
  tries (1 or 2).
- A planning call asks for an informal plan only, not a file.
- Time spent waiting for a free checker slot does not count against an attempt's time.
- The cost bound per attempt covers the largest problem loaded so far, which is always sent
  whole. The held-out phase loads its tasks before its first reservation, so its bound covers them.
- A task's kind is the one LTS's lint uses. Lint makes an `open` main statement whose Erdős
  problem is settled `known`; the catalogue's raw kind is kept as `catalogue_kind`. Some of
  these were disproved, so the prompt says "proved or disproved" and does not suggest which.
- Problems LTS already had a merged proof of at the pin are tagged `solved_on_lts`. The prompt
  for an open problem says only that no proof or disproof was known when it was stated.
- Prompts give the FC source file whole. `audit_split` reports:
  - a dev prompt (source file, title or informal statement) that names a held-out declaration;
  - a dev task whose FC file also states a held-out problem;
  - a held-out declaration in the fixed prompt texts;
  - a held-out task that no longer loads.
- Every fixed text the model sees is hashed into the provenance: round notes, the checker
  feedback template and its length limit.

## Snapshot and licences

`python -m harnesslab.domains.lean_lts.tasks snapshot` writes `snapshot.json`. It holds ids,
declarations, modules, file paths, kinds, whether LTS had a proof at the pin, and the SHA-256 of
each FC source file. It holds no problem texts.

The snapshot is built only from checkouts at the pins: the catalogue, placeholders and extra
files must have their pinned SHA-256. A split is refused if its snapshot names other pins.

`inspect_workspace` also refuses checkouts with local changes to tracked files.

The reason is licensing. In LTS's NOTICE:

- texts from the OEIS, MathOverflow and Mathematics Stack Exchange are CC BY-SA 4.0;
- texts from erdosproblems.com and other sources belong to their authors;
- code and Lean files are Apache 2.0.

Texts are read at run time from the local checkout, so any study that publishes prompts must
follow those terms.

Merged LTS proofs are used only as the self-check control. Their authors are named in their
headers.

## What this does not do

- It does not submit anything to LTS, and it does not open pull requests.
- It does not send attempt logs anywhere.
- Before any paid run: run a 3-problem smoke test, report the measured cost per attempt and the
  projected total, and get approval. Refusals count as failures, and no fallback model is used.
