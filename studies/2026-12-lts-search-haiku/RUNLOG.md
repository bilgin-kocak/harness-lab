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
- **Paid calls before registration:** none. (Recorded 2026-12-20, for the release: the commit time
  is 09:31:24 UTC; this machine's remote-tracking reflog has the push at 09:31:29 UTC; the first
  reservation of the smoke test started at 09:42:21 UTC.)
- 2026-12-19, 09:30 UTC: prices re-checked against the live pricing page (`price_check.md`):
  unchanged.

## Owner approvals

- 2026-12-19: the smoke test, `CAP_USD=3`.
- 2026-12-19, after G1: the search (grid and confirm) as registered, `CAP_USD=20` (the total
  for all phases so far, the smoke's $0.30 included).
- 2026-12-19, after G2: the held-out phase, `CAP_USD=35` (the total for all phases, the $13.31
  already charged included).
- 2026-12-20, after the held-out phase: the wording of the result, now `RESULTS.md`. Nothing is
  published.

## Stages

| Stage | Code commit | Started | Command | Result |
|---|---|---|---|---|
| smoke | `022e766` | 2026-12-19 09:42 UTC | `run_phase.sh smoke` (`CAP_USD=3`) | 36 of 36 cells, valid records, no harness error; 11 accepted (all on the warm-up problem); charged $0.2995; ended 09:50 UTC |
| grid | `d6de90a` | 2026-12-19 10:06 UTC | `run_phase.sh grid` (`CAP_USD=20`) | 576 of 576 cells, valid records, no harness error; 26 accepted, on 4 problems; charged $8.3560; ended 12:29 UTC |
| confirm | `89ca2cd` | 2026-12-19 12:35 UTC | `run_phase.sh confirm` (`CAP_USD=20`) | 384 of 384 cells, valid records, no harness error; 20 accepted, on 4 problems; charged $4.6526; ended 13:55 UTC |
| held-out | `543bd6d` | 2026-12-19 22:18 UTC | `run_phase.sh heldout` (`CAP_USD=35`) | 960 of 960 cells, valid records, no harness error; 21 accepted (frozen 10, baseline 11), on 9 problems; 1 unverifiable; charged $11.2398; ended 2026-12-20 01:23 UTC |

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
  (`dd5d63b71353`), against the baseline (planning off, 1 feedback round, 1 try). `freeze.json`'s
  `freeze_sha256` (the hash of its content without that field)
  `7b2d31f5523a6e640bc9d77a91c4b1fc62d712164ca3c4847a34f9b814c5f4f6`, `git_head` `1360c9d`;
  committed in `1942607` and pushed before any held-out call.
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

## Held-out phase (G3) and the registered result

- 2026-12-19 22:11 UTC: the machine had restarted; the key, the refs directory and the dev
  records were in place, and no held-out record existed. The Lean build cache was read once
  (3 min 47 s) before the start.
- 22:15 UTC: `run_phase.sh heldout` (`CAP_USD=35`) at commit `543bd6d`, which is on the remote
  branch. Sentinel OK (22:18). The run started at 22:18 with no reservation charged without a
  record, ran 960 cells and exited 0 at 01:23 UTC; the closing sentinel was OK (01:25). The
  watchdog did not fire. One commit landed during the run (`6cc3951`, 22:21 UTC): `g1_check.py`
  only, so it could read the held-out phase; the running process was not touched, and no file
  under `src/` or in section 16 has changed since the registration.
- Checks (`g1_check.py S held_out held_out`, plan from `freeze.json` and `split.json`):
  - 960 records for 960 planned cells (2 configurations x 240 problems x 2 repetitions), no
    duplicate, no harness error, every attempt completed;
  - verdicts: 938 fail, 21 pass, 1 unverifiable (`OeisA358684.a_7`, frozen, repetition 1: the
    check went over the 5,000 MB memory cap);
  - 3,339 calls (frozen 2,382, baseline 957), all served by `claude-haiku-5-5`; 0 refusals;
    241 `max_tokens` stops (frozen 157, baseline 84);
  - round outcomes: 2,529 without a file, 89 with a file, 241 cut by `max_tokens`; 449 frozen
    and 457 baseline attempts never wrote a file;
  - final checks that built: 43, largest build lap 11.3 s. 11 final checks have no build lap:
    10 files rejected by the lint before any build (as at the grid) and the memory-killed check,
    whose lap is unknown.
- Charged: $11.2398 (frozen $7.5626, baseline $3.6772). All phases: $24.5479 of the $35 cap.
  Every call's cost recomputes exactly from its usage at the registered prices; no prompt
  reached the long-prompt tier (largest 12,112 tokens). Charges plus in-flight reservations
  peaked at about $32.1 (01:15 UTC, 8 cells in flight); the watchdog counts settled charges, as
  section 11 registers.
- `analyze.py` (unchanged since the registration) wrote `analysis.json` at 01:25 UTC. The
  registered readings:

  | | Estimate | Test and interval | Reading |
  |---|---|---|---|
  | H1 | Δ_H = −0.21 points (frozen 10 of 480 accepted, baseline 11 of 480); 1 problem up, 2 down | sign-flip p = 1.0; 95% [−1.04, +0.42], 90% [−0.83, +0.42] points | NO DIFFERENCE OF 3 POINTS OR MORE |
  | H2 | Δ_H − Δ_dev = −2.29 points (Δ_dev = +2.08) | 97.5% [−7.29, +1.53] points | CONSISTENT WITH DEV |
  | H3 | cost per accepted proof $0.7563 against $0.3343, ratio 2.26 | 97.5% [1.45, 4.19] | DEARER PER ACCEPTED PROOF |

  - H1's reading rests on its 90% interval, [−0.83, +0.42] points (`analyze.py` prints the 95%
    one). It shows the frozen configuration did not raise the accepted rate by 3 points; at a
    baseline rate of 2.29% a 3-point drop was impossible, so it does not show the arms are
    equal. 231 of the 240 problems were accepted in neither arm.
  - Beside H1 (section 8.2): exact McNemar 3 (frozen only) against 4 (baseline only), p = 1.0;
    the baseline's unaccepted share 97.7%; mean calls per attempt 4.96 against 1.99; Δ_H per
    extra mean call −0.07 points.
  - H2: the +2.08-point dev advantage did not appear on held-out (−0.21). The interval is too
    wide to call that shrinkage, so H2 reads CONSISTENT WITH DEV.
  - Success criterion: the frozen configuration's dev rate was above the baseline's, so success
    needed H1 HOLDS UP. **Not met.**
  - The registered decision for this reading (section 8.8): NO DIFFERENCE, otherwise: keep the
    baseline.
  - All six sensitivity analyses of H1 read NO DIFFERENCE OF 3 POINTS OR MORE.
  - E4: the baseline's first round alone accepted 3 of 480 ($0.66 per accepted proof).
- Accepted problems: 9, of which 4 are tagged known and 5 warm-up; none is open, and there are
  no disproofs. Each has a merged LTS proof of the same polarity, so none is a new result. Two of
  them (`Erdos189.erdos_189.variants.square`, `Erdos533.erdos_533.variants.delta_four_eq_zero`)
  carry the registered polarity flag: the merged proof proves the formal statement while the
  catalogue lists the problem as disproved. No accepted file repeats, and none is a copy of the
  merged proof.
- Exploratory (not registered): the frozen configuration's dev lead (10 against 7 of 144) comes
  from one warm-up problem, `OeisA181076.a_4` (3 against 0); without it the arms are level.
- Deviations reported with these results (section 13): D1 (`DEVIATIONS.md`).
- Independent check (a read-only workflow: three checkers, an adversarial verifier for each, a
  completeness critic): no blocker. Coverage, configurations, served model, charges, the run
  order (the registered seeded shuffle) and every accepted verdict were recomputed from the raw
  records; a re-run of `analyze.py` gave a byte-identical `analysis.json`; H1, H2, H3, the
  criterion, the sensitivities and the descriptive items reproduce with independent code.
  `analysis.json` holds hashes, readings and numbers only.
- 2026-12-20: the owner approved the wording of the result (`RESULTS.md`). `analysis_stdout.txt`
  holds the lines `analyze.py` printed; the path on its last line is given relative to the
  repository.

## Release package (built locally, not uploaded)

- 2026-12-20: the files for a Zenodo record, in `release/`, written after the owner approved the
  result. Nothing is uploaded; every step that sends something to Zenodo is the owner's
  (`release/UPLOAD_STEPS.md`).
  - `redact_records.py` writes the records of the three phases without any text (section 15):
    it drops the model's files and plans, the checker's log tail, LTS's reason, the declaration,
    the imports and the API's request ids, and replaces the checker's short reasons by fixed class
    labels. It fails closed on an unknown field or a string that is not an id, a hash, a
    timestamp or a fixed label. `selftest_redact.py` checks it on synthetic records (11 checks).
  - `build_zenodo_package.py` builds the record's files (snapshot, redacted records, report PDF,
    README, checksums) and, with `--verify`, checks them; `build_report.py` renders `REPORT.md`.
  - `LICENSE.md`: MIT for the code, CC BY 4.0 for the study's other files, as for the earlier
    study; awaiting the owner's confirmation for this study.
- First build from the full records (snapshot of commit `a937ac1`): the redacted archive holds
  3,912 records (36, 960 and 960 attempts, and as many reservations, for smoke, dev and held-out),
  792,250 bytes, SHA-256 `e0bb7edc1c9d78aa1b580e11eda28097923b06b7eff1ba996cf4312ff6aa7650`; a
  second build gave the same bytes, and the builder now checks every build against that value.
  All 107,788 strings in it are ids, hashes, timestamps or fixed labels. `analyze.py`, run from
  the snapshot and the redacted records alone, gave an `analysis.json` byte-identical to the
  registered one.
- The full records (`attempts.jsonl`, with problem texts and model output) are not in the package
  and not in git.
- Review of the package (a workflow: four reviewers for redaction and privacy, a clean-room build,
  claims and metadata, and the upload steps, each with an adversarial verifier). No text from the
  records leaked: every raw text field of all 1,956 attempts was searched for in the archive, and
  the only shared strings are problem ids and the checker's fixed acceptance and memory texts.
  Fixed after it:
  - the redactor checks each field by its own rule (ids only in `task_id`, hashes of 32 or 64 hex
    digits only in hash fields, and so on), numbers by type and range, and the acceptance text as
    a literal; fields always null must stay null. Its output on the real records is unchanged
    (same SHA-256); the self-test now has 29 checks;
  - the builder fails (exit 1, "check failures") when a check fails, `--release` implies
    `--verify`, every record must be a fixed point of the redactor, the build happens in a
    temporary folder, the template and upload steps are read from the commit, and the two
    session links of the earlier study (its commit trailer) are expected, any other fails;
  - the description, the README and `UPLOAD_STEPS.md` say that the snapshot also holds the earlier
    studies' records under their own terms, and no longer say the records held the model's
    replies (they never did); `LICENSE.md` names the catalogue's labels in `split.json` and
    `snapshot.json`; `UPLOAD_STEPS.md` gained the draft build, the PDF tools, `--year` and the
    API upload line.
- `REPORT.md`: a short report, drafted with Claude's help from the registration, this log and
  `RESULTS.md`, then checked by three checkers (facts, claims, licence) against the sources; 46 of
  47 findings applied (the 47th asked for no change). Draft for the owner's approval.
- Second review of the package (a workflow: four areas, namely the first round's fixes and the
  code, the report, licence and privacy, and consistency across the texts, each with an
  adversarial verifier). It confirmed the first round's fixes and found 11 more, all fixed:
  - the redactor's digit patterns are bounded and ASCII only, each label field has its own list
    of allowed labels, and lists have a maximum length (unique where they must be); its output
    on the real records is unchanged (same SHA-256), and the self-test now has 41 checks;
  - the builder compares each record line byte for byte with the redactor's output, and when a
    check fails it leaves only `CHECKS.txt` in the output folder;
  - the texts say "prompts as sent to the model" (the fixed templates are code, under MIT), give
    the Apache-2.0 scope as code and Lean files, add the htmx exception to the description, state
    that CC BY 4.0 covers the catalogue's labels only as far as the author holds rights in them,
    and say which earlier study has its own licence file (only `2026-11-math-feedback-haiku`);
  - the creator in the metadata is "Koçak, Bilgin", as on the ORCID record and both earlier
    Zenodo records; the files and the citation keep "Kocak".
- Third check of the package (a workflow: the code, and the texts, each checked adversarially).
  It confirmed the second round's fixes but one, and found 6 minor issues, none a leak, all
  fixed:
  - the builder now compares the record files byte for byte, line breaks included (a CR, CRLF or
    other line break between records had passed); the reviewer's 15 altered copies of the
    records are all caught, and the real ones pass;
  - the redactor accepts floats only in fields of seconds, dollars and megabytes and booleans
    only in boolean fields, and checks list items before their uniqueness (an object in a list
    raised the wrong error); its docstring states what numbers and hashes can still hold; its
    output on the real records is unchanged, and the self-test has 45 checks;
  - the repository's `README.md` names this study's CC BY 4.0 files, and this log names the
    second review's areas.
- 2026-12-20: the owner approved the description in `release/zenodo_metadata.template.json`,
  `REPORT.md` and the licence split (MIT for the code, CC BY 4.0 for the study's other files).
  `REPORT.md`'s status line now says approved; the commit that makes this change is the release
  commit (`release/UPLOAD_STEPS.md`, step 3.1). Nothing is uploaded; the DOI is not yet
  reserved.
