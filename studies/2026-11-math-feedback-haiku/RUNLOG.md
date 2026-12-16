# Run log

Times are UTC.

## Registration

- **Commit:** `64abcd7d920bb8f702f42db50a726fd8b899943d`, committed 2026-11-25 07:22:20Z and
  pushed to `claude/bold-goldberg-ir2hpm` at 07:22:23Z (the remote-tracking reflog's push entry).
- **REGISTRATION.md at that commit:** SHA-256
  `6a9a3ed682b77ad4861ec2c453e2ff044c022b6de6802508d157a058cbd754b0`.
- **Paid calls before registration:** none.

## Owner approvals

- 2026-11-25: "yes, run the smoke test". Prices were re-checked first (`price_check.md`).
- 2026-11-25: "yes, run the setup check and freeze", given the smoke costs and projections above.
- 2026-11-25: "yes, start the held-out run", given a projection of $10-14 and the $35 cap.

## Stages

| Stage | Code commit | Started | Command | Result |
|---|---|---|---|---|
| smoke | 5a787d8 | 2026-11-25T08:38:00Z | `harnesslab study search studies/2026-11-math-feedback-haiku/study.yaml --stage smoke --yes` | 12/12 cells, $0.0546; every call served by claude-haiku-5-5; 0 refusals, token-cap stops or harness errors |
| setup | a9398f8 | 2026-11-25T14:10:30Z | `harnesslab study search studies/2026-11-math-feedback-haiku/study.yaml --stage setup --yes` | 120/120 cells, $0.2701, 14:10-14:38; every call served by claude-haiku-5-5; 0 refusals, token-cap stops or harness errors |
| freeze | d3deb77 | 2026-11-25T14:39:02Z | `harnesslab study freeze studies/2026-11-math-feedback-haiku/study.yaml --yes` | F frozen (8fadd8740a41), chosen by held_out.fixed_frozen; freeze.json committed in 61beca4 |
| held-out | e939c64 (+ run scripts) | 2026-11-25T17:17:06Z (supervisor started 17:17:01Z) | `run_heldout.sh` (resumes after outages per section 8) and `snapshot_heldout.sh` (hourly record snapshots) | stopped 2026-11-26T01:23:33Z: the kernel's out-of-memory killer killed the process (exit 137) at 2,202/4,080 valid records, $9.21 recorded plus $3.20 charged for 4 interrupted cells; see below and DEVIATIONS.md D1 |
| held-out, resumed | 15f7689 | 2026-11-26T02:15:32Z | `run_heldout.sh` as changed by D1 (run log `held_out_run_log_2.txt`; the first run's is `held_out_run_log_1.txt`) and `snapshot_heldout.sh` | complete 2026-11-26T09:08:30Z in one run (exit 0): 4,080/4,080 valid records, 0 harness errors, all calls served by `claude-haiku-5-5`. Since the resume the kernel had 8 out-of-memory events (02:26, 03:07, 03:48, 04:04, 04:50, 05:46, 07:04, 08:00Z): each killed one Lean process of 13.27-13.67 GB, and two of them (02:26, 04:04) also a small one (184 MB, 167 MB). The held-out process was not killed again. See `oom_kernel_log.txt` and `d1_report.md` |

## Smoke test check (2026-11-25)

The transcripts show every arm running as REGISTRATION.md 5.2 describes:
- All four arms sent the identical first request (system and message) on each of the 3 problems.
- R4's later requests were identical to its first.
- F's later rounds showed "did not check" and Lean's report.
- P's later rounds showed "did not check" and "Lean did not accept this proof.", never Lean's report.
- B made one call.

`project_cost.py` projects the held-out phase at $18.56 from these 12 cells (two of the three smoke
problems are hard) and at $13.77 from the pilot's costs. Both fit the $30 reserve. The upper bound,
every call at the dearest call measured, is $90.36, above the $35 cap.

The first 4 cells waited about 7 minutes for Lean's one-time self-check on a cold file cache, so the
script's 58 h time estimate is inflated. From the pilot's throughput (360 cells in 73 minutes) and
the warm smoke cells (about 87 s each on mostly hard problems), the held-out phase should take about
14-25 hours.

No deviation.

## Setup check and freeze (2026-11-25)

- **Setup check:** every arm ran on all 30 dev problems. Every call was served by
  claude-haiku-5-5, with no refusals, token-cap stops or harness errors. The setup records select
  nothing. The ranking the freeze command prints is for the record only.
- **Freeze checks against REGISTRATION.md, all passing:**
  - frozen F, chosen by fixed_frozen; comparators R4 and P; baseline B;
  - 5 repetitions, order seed 20261125;
  - the 204 held-out IDs' hash and the prompts hash as registered;
  - the placebo sentence and Haiku prices in provenance.
- **The held-out phase's own checks** (`freeze_problems`): none fail.
- **The cells it would run:** 4,080, 1,020 per arm, interleaved.
- **Projection for the held-out phase:**
  - cost: $10.04 from the smoke and setup costs, or $13.77 from the pilot's;
  - budget: ceiling $35, with $0.32 spent;
  - time: about 16-19 h (setup throughput 4.3 cells/min).
- **Deviations:** none.

## Held-out stop and resume (2026-11-26)

- **01:23:33Z.** The kernel's out-of-memory killer killed the held-out process (exit 137). The
  supervisor stopped, as written, because it resumed only after exit 3.
- **Records at the stop:**
  - 2,202 valid records and 0 harness-error records;
  - every call served by claude-haiku-5-5;
  - $9.2054 recorded, plus 4 interrupted cells charged $0.80096 each.
- **Spend charged so far:** $12.73 across all phases (smoke $0.0546, setup $0.2701, held-out
  $9.2054, interrupted $3.2038).
  - At the cost per record so far, the 1,878 cells left cost about $7.85, for about $20.6 in all.
  - Each further kill of the held-out process charges about $3.20. So about 4 more kills would
    reach the $35 cap, and section 8 would apply.
- **Cause:** proofs of `mathd_numbertheory_451` whose Lean check grew to 13.2-13.9 GB of the
  14.3 GB limit (the kernel's kB are KiB). The evidence:
  - the kernel lines and matching records are in `oom_kernel_log.txt`;
  - the full reports are in `held_out_snapshot/kernel_oom_boot_2026-11-25T17-15-47.txt`.
- **The interrupted cells' transcripts at the stop.** A cell that runs again appends to the same
  file, so these sizes mark where its first attempt ends:
  - `held_out/artifacts/mathd_numbertheory_451/59eb7f95143b9fcf/4/transcript.jsonl`, 85,999 bytes
    (its `proof.lean` is 844 bytes, written at 01:19:24);
  - `held_out/artifacts/aime_1999_p11/8fadd8740a416895/4/transcript.jsonl`, 55,263 bytes;
  - `held_out/artifacts/imo_1969_p2/40ca2d6a9288fc1d/4/transcript.jsonl`, 43,272 bytes;
  - `held_out/artifacts/amc12_2001_p5/59eb7f95143b9fcf/2/transcript.jsonl`, 17,659 bytes.
- **What the kill left behind:**
  - no Lean or lake process;
  - two Lean temp directories (`/tmp/harnesslab-lean-gcl536fs`, 01:19:25, and
    `/tmp/harnesslab-lean-msfvl12d`, 01:23:11), whose cleanup never ran.
- **Decision:** resume, as section 8 requires, under DEVIATIONS.md D1, which is committed before
  the resume.
  - D1 was reviewed independently (registration, supervisor script, validity), and its findings
    were applied. The supervisor was tested on synthetic runs (a kernel kill, a manual kill, an
    outage).
  - No outcome by arm was looked at.
- **While the phase runs:** only the supervisor, the snapshot loop and the progress check run in
  this session (D1).
- **To stop the run by hand:** kill the supervisor (its PID is in `<run log>.pid`), then the
  `harnesslab.cli study heldout` process. A `kill -9` of the CLI alone also stops it, since the
  kernel log shows no kill.

## After the held-out phase (2026-11-26)

- **During the resumed phase**, nothing ran in this session beyond the supervisor, the snapshot
  loop and the two-hourly progress checks, which read record counts, spend, served models, the
  kernel's kill lines (times and sizes) and the number of records of `mathd_numbertheory_451`. The
  04:12 check wrongly recorded no kills since the resume (the kernel had 4 events by then); the
  06:08 check corrected it. No outcome by arm was looked at before 09:08:30Z.
- **09:09-09:11.** The snapshot loop was stopped; the records were compressed (raw SHA-256:
  attempts `19d0bd50669ae3605aa06e4b4d6a564801b33db2d8a00ff259efe3e4ddec8436`, reservations
  `4de42ac4abc3fba7bd057646d9d086214c38b1b08080e717b98d91e764dad67d`), checked against the raw
  files, and committed with the run logs and kernel evidence (b1ff975).
- **09:12-09:14.** All 17 registered files matched their SHA-256; `analyze.py` ran unchanged and wrote
  `analysis.json` (54afe9a).
- **09:15-10:05.** Exploratory, not registered: `d1_report.py` (D1's reports); `recheck.py`, Lean
  re-checks of 379 cells of the problems that differ and 240 sampled cells (all 619 verdicts
  repeat); an independent verification by four reviewers with their own code (statistics,
  crash evidence, record integrity, registration), each finding then checked by a second reviewer.
  Their confirmed findings are corrected in 5ea302d and after.
- **09:59-11:10.** The 19 memory-touched final checks re-checked one at a time
  (`recheck.py killed --workers 1 --order light-first`): 2 now pass (`aime_1990_p15` F,
  `imo_2019_p1` B), 17 of `mathd_numbertheory_451` fail again (16 killed by the kernel at 14.0 GB,
  1 times out). Until about 10:20 light commands also ran (`d1_report.py`, edits, a commit,
  progress checks); after that nothing else. `recheck_killed.json`, `recheck_kernel_oom.txt`.
- **11:12-11:42.** A second independent review (three reviewers, each finding checked by another)
  fact-checked the written reports; its confirmed findings are corrected in the next commit.
- **Spend:** no paid call after 09:08:30Z. Total $17.33 in records, $20.54 with the interrupted
  cells, against the $35 cap.
- **Results:** `RESULTS.md`, a draft for the owner. Nothing is published.
- **12:16:57.** The session's machine restarted (a new container; the kernel log from the run is
  gone, but its out-of-memory reports were already saved in the study directory).
- **12:21-13:43.** Owner's go-ahead ("do your step 1"): would F's 4 unsettled proofs of
  `mathd_numbertheory_451` check within 300 s with enough memory? No machine with more than 16 GB
  was available, so a temporary 24 GB swap file was added and `recheck_heavy_cpu.py` measured CPU
  time, one proof at a time. A first version stopped on user plus system time; it was stopped after
  F's repetition 0 and discarded (`recheck_heavy_cpu_v1_discarded.json`), because under swap system
  time includes paging. The second counted user time only: each of the 4 passed 330 s of user CPU
  without finishing (`recheck_heavy_cpu.json`). The independent review of the paper outline
  (about 12:24-12:43) ran during the first version, before the second started at 12:43. The swap was turned off afterwards; the swap file
  (`/swapfile-recheck`, 24 GB) is still on the container's disk.
- **Paper:** `paper/OUTLINE.md`, an outline and abstract for the owner, reviewed independently.
  Nothing is published.
- **13:58-15:59.** A fact-check of the new text found its conclusion stated too firmly: the runs
  stopped at 330 s against a 300 s limit, a margin of about 10% that an inflation of user time by
  memory pressure, or a faster CPU, could void. The text was changed to "very likely", and the swap
  file was turned on again at 14:00 and a longer measurement started: F's repetitions 0-4, to
  450 s of user CPU (`recheck_heavy_cpu_450.json`). None finished: each passed 450 s of user CPU
  in one thread (1,372-1,496 s of wall-clock time each), memory 25.8-26.5 GB and still growing
  when stopped.
  While it ran, only light commands ran in the session (file edits, a commit, progress checks).
  The swap was turned off at 15:59.
- **15:59-16:40.** Was the run's machine faster than the container measured? `recheck_speed.py`
  re-timed, one at a time, 72 of the run's final checks (20 s or more of Lean time, not of
  `mathd_numbertheory_451`, not overlapping a check of it; the rule was written in the script
  before it ran, and the script was committed unchanged in 229b64f before any result was looked
  at) and compared each with its recorded time (`recheck_speed.json`). The run took a median of
  0.99 times as long (10th to 90th percentile 0.93 to 1.13, smallest 0.84); all 72 verdicts
  repeated. While it ran, only light commands ran in the session (file edits, two commits
  (229b64f, b643d72), progress checks).
- **16:42-17:11.** A fact-check of the step 1 text (three checkers: numbers, reasoning, method;
  each finding then judged by two reviewers trying to refute it) reported 13 findings: 8
  confirmed, 3 split, 2 refuted. Corrected in the next commit: the 450 s measurement started at
  14:00, not 13:58; `lean_workers: 3` is a cap, not the run's load (a Lean slot was free when 70
  of the 72 re-timed checks started); "would have needed more than 300 s" had lost its hedge; a
  sentence on the swap threshold read backwards; the speed ratio comes from ordinary checks, so
  carrying it over to this memory-heavy proof is now stated as an assumption; the swap threshold
  ("by half") is now stated at the median speed ratio, with the 6 longest re-timed checks (0.97 to
  1.07); and the 15:59-16:40 entry undercounted the commits. The 2 refuted findings asked to
  combine the smallest per-check ratio with the swap threshold (the reviewers found that spread
  to be noise from the short checks) and to count 5 measurements instead of 9; neither was
  applied.
- **17:4x-18:5x. Paper draft** (owner: "ok, draft the full paper from the outline"). `paper/PAPER.md`
  written from `paper/OUTLINE.md` and the sources it names; `paper/make_figures.py` (standard library,
  SVG) and `paper/build.py` (inlines the registration from git, checked against its SHA-256, and
  `DEVIATIONS.md`; renders HTML with pandoc into the git-ignored `paper/build/`). First draft
  516c835 (17:58). Every citation was located and quoted by one agent and re-checked by a second
  (`paper/REFERENCES_CHECK.md`); the check found that Li and Li (2026) had pre-registered their
  primary endpoint, so the paper no longer counts pre-registration as new. Seven reviewers (numbers
  twice, registration fidelity, claim strength, referee, figures, prompts) reviewed the draft, each
  finding checked by a refuter; the confirmed findings are applied in 6ab2cdc through 519558a. Two
  of them also corrected `RESULTS.md`, `d1_report.md` and the post-phase note in `DEVIATIONS.md`
  (wording only; no record or number changed). No model call of the study was made; nothing is
  published.
- **2026-11-27. Paper v2** (owner: "fresh redraft"). `paper/PAPER.md` rewritten from the outline to
  about eight pages plus appendices (main-text prose 5,470 words against v1's 8,350), keeping every
  verified number, checked citation, figure and review correction of v1; detail moved to the
  appendices. v1 as reviewed is kept in `paper/drafts/PAPER_v1.md`. v2 commit 68bd982. Four reviews
  of v2 (regression against v1, numbers, claims and registration, referee), each finding checked by
  a refuter, confirmed 35 findings (several duplicates across reviews), mostly qualifiers the
  compression had dropped; all are applied (1f40800, 9014ff3, 8a42f64). Two also corrected the
  wording of `RESULTS.md` and `d1_report.md` (the 82 earlier checks include 33 ended by the memory
  events). Final v2 main-text prose: 5,830 words, against v1's 7,710.
- **2026-12-09 to 2026-12-14. Paper v2.1, after an outside reader's comments.** The owner shared an
  outside reader's review of the v2 PDF (author unknown). Its 15 claims were checked against the
  files by agents with a refuter each: mostly accurate, with three errors worth noting (it called
  the registered reading "no significant difference"; it read the D1 exclusion as dropping the
  affected records and missed that the recounts tip toward a positive difference; it assumed the
  draft was private, but the repository is public).
  - **Transcripts backup (2026-12-09).** `held_out/artifacts` and `smoke/artifacts` (git-ignored, the
    only copy) packed into `math-feedback-haiku_transcripts_2026-12-09.tar.gz`, 64,702,265 bytes,
    SHA-256 `88a87fe4015a2b6ff1c23038fccb41b53684ff44bb01f78c242c0a85e42a0beb`, with a manifest of
    15,846 files (all verified after extraction); sent to the owner. Not uploaded anywhere.
  - **Registration record (2026-12-14; owner: not lodged on OSF; "archive and tag").** GitHub's
    event list and activity log for the push saved in `provenance/`. Software Heritage archived the
    repository (save request 2759763, snapshot `swh:1:snp:d5eb2fa0be344897deb6ec9d1caa5327f1bfbcf1`),
    holding the registration commit and `REGISTRATION.md` with its registered SHA-256. The Wayback
    Machine was not reachable from the session, and the git access refused to push the annotated tag
    `prereg-math-feedback-haiku` (HTTP 403); both are left to the owner (`provenance/README.md`).
    GH Archive's files for 07:00 and 08:00 UTC on 2026-11-25 hold no event of this repository.
  - **Paper v2.1.** Abstract (close to the line in both directions; D1 committed mid-run; within
    arXiv's 1,920 characters), Section 4 (not lodged; the GitHub records and Software Heritage), the
    cost of the interrupted attempts ($3.20 was the budget's worst-case count; their 8 recorded
    calls cost $0.035), thinking (the API's default omits the text; Anthropic references added),
    Appendix A notes, Appendix D's row for the 8 time-matched pairs, figures stacked so their labels
    print at 7.5 pt or more. `RELEASE_README.md` drafted for the release package (not released).
    A review in three lenses, each finding checked by a refuter, confirmed 21 findings (10 refuted);
    all are applied. `RESULTS.md`, `d1_report.md` and `OUTLINE.md` corrected in wording only; no
    record or registered number changed. No model call was made; nothing was published beyond the
    pushes to this public branch.
- **2026-12-14. Zenodo package, prepared and not uploaded (owner: "Zenodo paketini hazırla").**
  `release/` holds `build_zenodo_package.py` (builds the record's files locally: a `git archive`
  snapshot, the transcripts archive after its SHA-256 check, a README with the miniF2F notice, and
  `SHA256SUMS`; with `--verify` it re-checks them from extracted copies), the metadata template and
  `UPLOAD_STEPS.md` for the owner. Rehearsal builds at `3d437df` and `01c6f5c` passed every check:
  `REGISTRATION.md` and `analysis.json` match their registered hashes; the transcripts manifest has
  15,846 files, none missing, mismatched or unlisted; the analysis recomputed from the snapshot
  alone is byte-identical; key-like strings appear only in the fake tokens under `tests/`. They
  list 11 release blockers (owner placeholders and draft labels) for the owner. Two review rounds,
  each finding checked by a refuter: round 1 had 30 findings, 27 confirmed or partly and 3 refuted
  (Z11, K4, K5) (the subject of commit `01c6f5c`, "30 of 33", is wrong); round 2 had 21, 17
  confirmed or partly and 4 refuted. All confirmed findings are applied. The record's description
  now follows the paper's abstract, including the D1 deviation and which way the recounts point;
  the sandbox rehearsal must not publish, because published sandbox records are public. No model
  call was made and nothing was sent to Zenodo.
- **2026-12-14. License and creator (owner: "Lisans CC-BY-4.0 olsun, yazar olarak beni ekle").**
  `LICENSE.md` added to this directory: MIT for the code (`*.py`, `*.sh`, `src/`), CC BY 4.0 for
  the records, transcripts, reports and paper text; the miniF2F statements keep their MIT notice
  and the saved API responses in `provenance/` are not covered. The Zenodo template's creator is
  "Kocak, Bilgin" and its license `cc-by-4.0`; the ORCID iD and affiliation are still to come.
  A review of the license change (one reviewer, one refuter) confirmed 7 of 8 findings, all
  applied: `LICENSE.md` now says it governs the study's files and marks material by others
  (quotations, model replies, Lean and kernel messages); the root `README.md` names the
  exception; the record's license note names the htmx library and the rest of the snapshot; the
  upload steps name MIT in step 2 and point to the right steps.
- **2026-12-14. Author (owner: "Kod MIT kalsın, makaleye de adımı yaz", with the ORCID iD).** The
  owner confirmed MIT for the code. The paper's author line is "Bilgin Kocak" with ORCID iD
  0000-0002-8240-5604 (its check digit verified locally; nothing was looked up online), and the
  Zenodo template's creator has the same iD. No affiliation was given, so the template has none
  and the paper's "Funding and affiliations" placeholder stays for the owner.
- **2026-12-14. Funding and the record's description (owner: "Fon yok, kurum da yok; açıklamayı
  onaylıyorum").** The paper's Section 10 and `RESULTS.md` now say no funding was received. The
  owner approved the Zenodo description as it stands at `5331795`. The affiliation is left open
  while the owner considers naming Annealab; the paper and `RESULTS.md` keep a placeholder for the
  affiliation and any competing interests.
- **2026-12-14. Affiliation and competing interests (owner: "Kurumu boş bırak, çıkar çatışması
  cümlesini ekle").** No affiliation, in the paper or the Zenodo template. The paper's Section 10
  and `RESULTS.md` now say: "Competing interests: the author is building Annealab, a commercial
  service for tuning the configuration of AI agents, on Harness Lab, the open-source software used
  in this study." The approved Zenodo description is unchanged.
- **2026-12-14. Publish-ready (owner: "please do not ask everything ready paper for publish").**
  Commit `3ff486c` removes the draft labels from the paper, `RESULTS.md`, `paper/build.py` and
  `RELEASE_README.md`. The paper's status note became the end of its section 9 (sources of the
  numbers, the exploratory label, the citation checks); its Wayback placeholder now says the
  Wayback Machine could not be reached from this environment on 2026-12-14, so no third-party copy
  was made; the earlier report's reference is final. The only placeholder left is the Zenodo DOI
  (and the record's year in `CITATION_NOTE`), which exists only once the owner reserves it:
  `release/set_doi.py` writes it into every file at once and refuses a sandbox or malformed DOI
  (tested on a copy with a fake DOI; nothing was written to the repository). New:
  `release/arxiv_metadata.py` (prints and checks the arXiv metadata and the PDF) and
  `release/ARXIV_SUBMISSION.md` (arXiv's rules as read on its help pages that day). The PDF's
  figures printed as Type 3 fonts (the OpenType CFF Inter, and the stroked label halo); they now
  use Liberation Sans and a background box behind each value label. `make_figures.py` printed the
  same numbers before and after. The PDF has 29 pages and 10 fonts, all embedded TrueType.
- **2026-12-14. Review of `3ff486c` and an end-to-end test.** Four reviewers, each with a refuter:
  28 findings, 26 confirmed or partly and 2 refuted (several repeat one another). Applied: the
  paper's sources sentence no longer says "every number" comes from the listed files (it now also
  names the records, `RELEASE_README.md`, `provenance/`, `RUNLOG.md` and the pilot report's path);
  the citation-check sentence names the three references not in `paper/REFERENCES_CHECK.md`
  (Anthropic 2026a and 2026b, our earlier report); the Wayback sentence says no third-party copy
  was made *then* and points to `provenance/README.md`; `set_doi.py` compares whole DOIs (a DOI
  that was a prefix of a wrongly written one passed as present) and fills a year left alone;
  the upload steps gain step 0.7 (build the draft package without `--release`, which steps 1 and
  2 need) and say which metadata file the API path sends in steps 2 and 4; Figure 1's caption is
  kept on its figure's page; "bitmap" is dropped (Chromium's Type 3 glyphs were vector outlines);
  the PDF size is about 0.32 MB, not 0.45. Correction to the entry above: `set_doi.py` refuses
  the sandbox's `10.5072` prefix and malformed DOIs; it cannot tell a sandbox DOI printed with
  `10.5281` from a real one. End-to-end test in a throwaway detached worktree (never pushed,
  removed): `set_doi.py` with the fake DOI `10.5281/zenodo.0000000`, then
  `build_zenodo_package.py --verify --release` gave "release blockers: 0" and every check passed,
  and `arxiv_metadata.py` printed "All checks passed." after the PDF rebuild.
- **2026-12-14. Check of the fixes in `a6a4156`** (two checkers, each with a refuter): 3 findings,
  all confirmed or partly, all applied. `set_doi.py` now checks, on every path and before writing,
  that each file ends up holding the DOI as often as expected (the paper once, `RELEASE_README.md`
  twice, `CITATION_NOTE` once), so a placeholder edited away by hand is caught; the paper's sources
  sentence names `REGISTRATION.md` and `DEVIATIONS.md`; `RELEASE_README.md` section 10 names the
  six token formats the release build re-scans and the two names it does not. The draft package
  built at `a6a4156` as step 0.7 says passed every check, with only the DOI and year placeholders
  as release blockers.
- **2026-12-14. DOI reserved (owner: "here is the doi 10.5281/zenodo.25195432").** The owner reserved
  the DOI in a Zenodo draft on zenodo.org. `set_doi.py 10.5281/zenodo.25195432 --year 2026` wrote it
  into `paper/PAPER.md` (section 9), `RELEASE_README.md` (twice) and `CITATION_NOTE`, with the year
  2026; `git diff` showed those five lines only. The PDF was rebuilt and `arxiv_metadata.py` passed.
  The next commit is the release commit (`UPLOAD_STEPS.md`, step 3.5).
- **2026-12-14. Release package built at the release commit `7a841b6`** with `--verify --release`:
  release blockers 0; registration and `analysis.json` hashes match; the transcripts' manifest has
  0 missing, mismatched or unlisted files; `analyze.py` from the snapshot alone reproduces
  `analysis.json` byte for byte; key-like strings only under `tests/` (22 in 9 files, the fake
  test tokens); emails only `anthropic.com`, `example.invalid`, `example.com`; session links only in
  the two files `RELEASE_README.md` names. The four upload files and the description were sent to
  the owner for the Zenodo draft (DOI 10.5281/zenodo.25195432). Nothing was uploaded from here.
- **2026-12-14. Zenodo draft checked against the package.** The owner uploaded the four files to the
  draft; the MD5 sums Zenodo shows match the built files (snapshot `5dfcc413…`, transcripts
  `0530fb57…`, README `49e04556…`, SHA256SUMS `c81b5263…`). The form had filled the creator from
  ORCID as "Koçak, Bilgin" with an affiliation; the owner chose "Kocak" (as in the paper and files)
  and no affiliation, so the creator is edited in the form and nothing is rebuilt.
- **2026-12-14. Correction to the entry above (owner: "I dont want to change Koçak, Bilgin ... since
  it came from Orcid").** The Zenodo record keeps the creator as filled from ORCID, "Koçak,
  Bilgin"; the paper, the record's README citation and `LICENSE.md` keep "Kocak". The same ORCID iD
  links both. Nothing is rebuilt; the owner removes the affiliation in the form.
- **2026-12-14. Published on Zenodo (owner: "I have published").** https://doi.org/10.5281/zenodo.25195432
  resolves (doi.org 302 to the record); the record's API reports status published, version 1.0,
  publication date 2026-12-14, creator "Koçak, Bilgin" with the ORCID iD and no affiliation,
  license CC BY 4.0, and the four files with the MD5 sums of the built package. The files were
  downloaded again from the record and `sha256sum -c SHA256SUMS` passed for both archives and the
  README. The record was published without the description, keywords, language, the MIT license,
  copyright and related works; the owner is to add them by editing the record's metadata, which
  does not change the files or the DOI.
- **2026-12-14. Zenodo metadata added after publication** (record revision 4, same DOI and files).
  Read back from the record's API: the description's text equals the approved one (ignoring markup
  and spacing; six paragraphs); licenses CC BY 4.0 and MIT; copyright "Copyright (C) 2026 Bilgin
  Kocak"; language English; the four related works as in the template; 9 of the 10 keywords
  ("Claude Haiku 5.5" missing, the owner was told).
- **2026-12-14. An outside review checked; presentation fixes to the paper (v2.2).** The owner
  pasted a review of the paper written by ChatGPT. Separate agents recomputed its numbers from the
  records and transcripts, and a second agent tried to refute each result. All of its numbers
  reproduce. Most of them were already in the paper (83.82%, +8.2 of +9.6, 138 of 204, cost per
  verified proof 0.93, the two problems carrying H1, Li and Li, Verma). Its cost split by first-call
  outcome (51 F attempts whose first reply gave no proof, 46 of them stopped at the token limit,
  took 84% of F's later-call spend for 5% of the rescues) also reproduces. The same pattern holds in
  R4 and P, so it is not specific to feedback, and the rule it suggests was chosen in-sample. It is
  not added; it is offered to the owner as a hypothesis for a new study. The two rendering defects it
  names are real: pandoc 3.1.3's gfm reader turned "$...$" spans into TeX math (Appendix B, page 25),
  and a line starting "1)" became a numbered list (Appendix D, page 28). Fixed, with no number or
  claim changed: every `$` in `PAPER.md` escaped and pandoc run with `gfm-tex_math_dollars`; that line
  re-wrapped; `&nbsp;` in a few table cells; tables kept on one page; a literal ```` ``` ```` shown as
  code; Appendix E's heading and a first paragraph say the checks were done by separate Claude agents
  and the Lean re-checks by the registered verifier; page 1 links the DOI and the code and records at
  commit 7a841b6; `set_doi.py` now expects the DOI twice in `PAPER.md`. Still 29 pages; the arXiv
  checks pass. The `PAPER.md` in the Zenodo snapshot (7a841b6) keeps the old formatting. The
  suggested changes to the abstract, Section 5.4, two worked examples, branding and affiliation, and
  the website title and post change claims or framing; they are drafted for the owner and not
  applied.
- **2026-12-14. v2.2 fixes checked.** Two agents rebuilt the paper from a9a81b2 and compared old and new
  PDFs word by word: every difference is one of the intended fixes, no number changed, 29 pages, no
  table split, no math span, no stray list. Their findings are applied: Appendix E no longer calls
  `recheck.py` the registered verifier (it is a script written after the run that runs the registered
  verifier), says "own code" only for the recomputation and the first round of reviews, and drops a
  repeated sentence; page 1 links the repository tree at 7a841b6 and names the study folder; the
  Appendix A note says "every review described in Appendix E"; `set_doi.py`, `UPLOAD_STEPS.md`,
  `RELEASE_README.md` and `ARXIV_SUBMISSION.md` note the second DOI on page 1 and v2.2. Open, for
  the owner: commit 7a841b6 is held only by this branch; `ARXIV_SUBMISSION.md` step 1.4 asks the owner
  to tag it or merge the branch without squashing before the arXiv submission (a tag push from here
  was refused earlier).
- **2026-12-15. Owner-approved text from the outside review (owner: "kısa özeti, 5.4 cümlesini ve iki
  örneği ekle, maliyeti ekleme").** Applied as drafted: the shorter abstract (1,329 characters after
  the arXiv mapping), the new opening of Section 5.4 (the reading does not show that feedback never
  helps; the close-to-the-line caveat with its qualifier), and a "Two examples" paragraph at the end
  of Section 5.3 (exploratory, not registered: `mathd_numbertheory_175` and `amc12a_2021_p14`). The
  cost split by first-call outcome is not added, as the owner decided. The paper is now 30 pages.
  An independent check of the new text against the records and transcripts is running; its result
  is logged below.
- **2026-12-15. v2.3 text checked; corrections applied.** Two agents checked the new text clause by
  clause against the records, transcripts, `analysis.json` and `d1_report.json`. In the abstract:
  P is now described as "like F" (it also shows the failed proof); the out-of-memory sentence comes
  before "close to the line", whose evidence is the recount; the 53% is of (problem, repetition)
  pairs in which no cell started while that problem was running, as in Section 6; the pilot's +5.8
  is named as F − R4. In "Two examples": the threshold sentence says what was observed (Lean printed
  no message about it on these failures; the cause is in the Lean and Mathlib sources and in the
  pass once the option was raised); "these proofs had further errors" is limited to the 9 proofs
  whose errors were all logged; F is described as shown its failed proof with the first three errors
  and their proof lines; "kept" is defined; and two facts are added: identical requests sometimes
  ended differently, so P's 4 of 5 against F's 5 of 5 is within sampling, and P's one attempt that
  reached F's induction proof and error, not shown the line, changed another step and failed. The
  5.4 opening was found exact. The published Zenodo description is not changed: every statement in
  it is still in the paper, and nothing in the new abstract contradicts it. Abstract 1,394
  characters; PDF 30 pages; arXiv checks pass.
- **2026-12-15. Final check of the v2.3 corrections.** A further agent recounted every changed
  sentence from the records, the final-check logs and the transcripts and could not refute any.
  Two wordings were tightened: the abstract's 53% now reads "while a cell of that one problem was
  running" (the antecedent was ambiguous), and Example 1 says "no logged output of these failures
  carries a message saying so" (two R4 proof texts were checked only in the loop, where only the
  first error is kept). Abstract 1,408 characters; PDF 30 pages; arXiv checks pass.
- **2026-12-15. Tag push refused again.** At the owner's request ("can you do it for me") the
  annotated tag `zenodo-25195432` at 7a841b6 was made and pushed from this session; the push was
  refused with HTTP 403 by the session's network policy, as on 2026-11-25. It was not retried or
  worked around, and the local tag was deleted. No computer of the owner's was available to this
  session. The owner pushes the tag from their own machine (`release/ARXIV_SUBMISSION.md`, step
  1.4) or merges the branch into `main` without squashing.
- **2026-12-15. Release commit tagged (owner: "gönderdim").** The owner pushed the annotated tag
  `zenodo-25195432` from their own machine. `git ls-remote` shows it on GitHub, peeling to
  7a841b6f2d1f1b8084ce73a16afacd91f4595742, the commit the paper's page 1 and the Zenodo record
  link; the tree URL at that commit answers HTTP 200. The commit no longer depends on the branch.
- **2026-12-15. arXiv needs a personal endorsement; Zenodo preprint prepared as the alternative.**
  The owner registered on arXiv (affiliation "Independent") and reached the endorsement page; he
  knows no eligible endorser. Since 2026-01-21 arXiv no longer endorses on an institutional email
  alone (it also needs earlier arXiv authorship in the endorsement domain). Other servers were read:
  Preprints.org asks for Word or LaTeX files and advises against posting one paper to several
  servers; TechRxiv and OSF Preprints could not be read from here. `release/ZENODO_PREPRINT.md`
  gives the values for posting the paper as a separate Zenodo preprint record, linked both ways to
  the data record. Nothing was uploaded from here.
- **2026-12-16. Paper posted as a Zenodo preprint; one link on the data record is wrong.** The
  owner published the preprint, https://doi.org/10.5281/zenodo.25274638 (concept DOI
  10.5281/zenodo.25274637). Before publishing, the preview showed a second file,
  `ZENODO_PREPRINT.md` (the form values, uploaded by mistake); the owner removed it on request.
  Checked from here on 2026-12-16: Zenodo's public API (read by a web-fetch agent; direct requests
  from this container got Zenodo's "unusual traffic" 403) lists one file,
  `Kocak_2026_feedback_or_just_another_try.pdf`, 325,480 bytes, md5
  2c9b76bbdb97f7823b67001c0387ef62, the same as `paper/build/PAPER_full.pdf` (v2.3); DataCite
  shows resource type Preprint, the creator with ORCID and no affiliation, issued 2026-12-16,
  version 1, language en, CC BY 4.0 plus the copyright line, the 10 keywords, "IsSupplementedBy"
  10.5281/zenodo.25195432 (Dataset) and the GitHub tag URL (Software), and both description
  paragraphs equal to `release/ZENODO_PREPRINT.md`. On the data record (10.5281/zenodo.25195432),
  the new "IsSupplementTo" relation (resource type Preprint) carries the data record's own DOI,
  10.5281/zenodo.25195432, not the preprint's; the owner was asked to change it to
  10.5281/zenodo.25274638. Not yet fixed when this entry was written.
- **2026-12-16. Data record's link to the preprint corrected.** The owner edited the data record.
  DataCite (record updated 2026-12-16T07:20:46Z) now shows "IsSupplementTo" 10.5281/zenodo.25274638
  (Preprint) on both 10.5281/zenodo.25195432 and its concept DOI 10.5281/zenodo.25195431; the four
  earlier related works, the 10 keywords, the three rights entries and version 1.0 are unchanged.
  The two records now link to each other both ways.
- **2026-12-16. Study page on annealab.com, LinkedIn draft.** With the owner's approval of the text,
  annealab.com gained a `/research` page and a short callout in the home page's Domains section
  (annealab repository, commits 0231be0 to 702ab54, fast-forwarded to main; live at
  https://www.annealab.com/research, checked 2026-12-16). The text was checked against this paper by
  separate Claude agents: 24 confirmed findings (wording stronger than the paper or a missing
  caveat; no wrong numbers) were fixed before approval. The page states the registered reading, the
  placebo result, the close-to-the-line caveat as exploratory, the out-of-memory events, the
  mid-run deviation, the limits of Section 8 and the disclosures of Section 10. A LinkedIn post
  with both DOIs was drafted for the owner to post; nothing was posted from here.
