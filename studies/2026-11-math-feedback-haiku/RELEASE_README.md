# Release package: the Haiku feedback study (`2026-11-math-feedback-haiku`)

**Release approved by the owner on 2026-12-14.** The release is the Zenodo record
https://doi.org/10.5281/zenodo.25195432: the transcripts archive, a snapshot of the repository at the
release commit, a README and checksums (`release/UPLOAD_STEPS.md`). The repository is public, so
every file of this package that git tracks is also readable on the branch
`claude/bold-goldberg-ir2hpm`: the records, reservations, analysis, code, reports and paper, and
since 2026-12-14 also this README and `provenance/`. Software Heritage keeps a permanent
copy of the repository as it stood on 2026-12-14 before these were added (snapshot
`swh:1:snp:d5eb2fa0be344897deb6ec9d1caa5327f1bfbcf1`): the records, the analysis and the v2 paper.
The transcripts archive (section 2.1) is not in git; it is published only in the Zenodo record.

- Written 2026-12-14. Every count, size and hash below was measured on that day on the files named,
  unless it says it was taken from another file.
- The study: `REGISTRATION.md` (registered 2026-11-25), results in `RESULTS.md`, the paper in
  `paper/PAPER.md`.

## 1. What this package is, and what it is not

This package is everything the registration promised to release (`REGISTRATION.md` section 12: "all
code, records, transcripts of prompts and outputs, and the analysis ... whatever they show"). It
holds the harness code, the frozen configuration, one record per attempt for every phase (smoke
test, setup check, held-out run), the transcript of every model call that returned in the smoke test and the
held-out run, Lean's output for every final check that ran Lean, the run logs and kernel evidence
of the out-of-memory events, the registered analysis script with its output, and the exploratory
reports. The model was Claude Haiku 5.5 (`claude-haiku-5-5`). It attempted 204 miniF2F problems in
Lean 4, five times each, in four arms (B, F, R4, P): 4,080 held-out attempts.

**It is not a rerunnable experiment.** Model sampling cannot be seeded: the requests carry no seed
(`src/harnesslab/domains/lean/llm.py`, `build_request_kwargs`), and the `seed` field in each record
is not sent to the model. A new run would give different replies. The reproducible object is the
records and transcripts: from them anyone can recompute every registered number (section 7) and
re-check any recorded proof with Lean.

## 2. Inventory

### 2.1 The transcripts archive (not in git)

Git ignores `artifacts/` (`.gitignore`), so the transcripts are packaged in one archive.

| File | Bytes | SHA-256 |
|---|---|---|
| `math-feedback-haiku_transcripts_2026-12-09.tar.gz` | 64,702,265 | `88a87fe4015a2b6ff1c23038fccb41b53684ff44bb01f78c242c0a85e42a0beb` |

- **Contents:** 15,847 files.
  - `MANIFEST.sha256` (2,241,388 bytes, SHA-256
    `5940f37a498198174f911a02787a29add014e5342eaab39ea89f152adbff15ae`) lists the other 15,846
    files with their SHA-256.
  - `held_out/artifacts/`: 15,798 files, 105,415,261 bytes.
  - `smoke/artifacts/`: 48 files, 363,047 bytes.
- **Checked on 2026-12-14:** the archive's SHA-256 matches the value above. Extracted into an empty
  folder, all 15,846 files match the manifest, and the manifest lists exactly the files in the
  archive. The same manifest also matches the files now in this directory.
- **To check a copy:**

  ```bash
  sha256sum math-feedback-haiku_transcripts_2026-12-09.tar.gz   # 88a87fe4...0beb
  mkdir check && tar -xzf math-feedback-haiku_transcripts_2026-12-09.tar.gz -C check
  cd check && sha256sum -c --quiet MANIFEST.sha256 && echo all files match
  ```

- **Where to put it:** extracted in this study directory, it restores `held_out/artifacts/` and
  `smoke/artifacts/` at the paths the records use. No analysis or report script in this directory
  reads it.
- **Layout:** `<phase>/artifacts/<problem>/<first 16 hex digits of config_hash>/<repetition>/`.
  The held-out run has 204 problems × 4 arms × 5 repetitions = 4,080 cell folders. Each holds:

  | File | What it holds | Held-out count |
  |---|---|---|
  | `transcript.jsonl` | One JSON line per model call: `call` (try, round, served model, request id, stop reason, token usage, `cost_usd`, latency, budget bounds), `request` (system prompt, messages, tools), `response` (content blocks, stop reason) | 4,080 files, 5,167 lines, 97,467,738 bytes |
  | `proof.lean` | The attempt's final proof | 3,908 (the other 172 attempts gave no proof) |
  | `verify/candidate.lean` | The file the independent verifier compiled | 3,905 |
  | `verify/lean.jsonl` | Lean's JSON output for that check | 3,905 (25 are empty: 15 checks the kernel killed, 10 timeouts) |

  - 5,167 lines = the 5,159 calls in the records + the 8 calls of the interrupted attempts
    (section 4).
  - 3 cells have a proof but no `verify/`: the verifier rejected the proof for the word `sorry`
    before compiling it (F `amc12a_2021_p25` rep 0, F `amc12a_2020_p25` rep 3, P `amc12a_2021_p12`
    rep 2).
  - The smoke test's 12 cells hold the same 4 files each: 12 transcripts, 20 calls.
- **Where it is:** the Zenodo record https://doi.org/10.5281/zenodo.25195432, with a snapshot of the
  repository, a README and checksums. `release/build_zenodo_package.py` builds and checks those
  files; `release/UPLOAD_STEPS.md` gives the steps. Before the upload its known copies were the one
  sent to the owner on 2026-12-09 and one in the preparing session's temporary folder.

### 2.2 Records (in git)

Each `.jsonl.gz` holds one JSON record per line. The harness reads the `.gz` files directly.

| File | Bytes | Records | What it holds |
|---|---|---|---|
| `held_out/attempts.jsonl.gz` | 2,924,087 | 4,080 | One record per held-out attempt: 1,020 per arm, 0 harness errors. Raw SHA-256 `19d0bd50669ae3605aa06e4b4d6a564801b33db2d8a00ff259efe3e4ddec8436`, as `RUNLOG.md` records |
| `held_out/reservations.jsonl.gz` | 131,642 | 4,084 | One line per cell started, with what it was allowed to spend. The 4 lines with no record are the interrupted cells. Raw SHA-256 `4de42ac4abc3fba7bd057646d9d086214c38b1b08080e717b98d91e764dad67d` |
| `held_out_snapshot/attempts.jsonl.gz` | 2,849,568 | 3,869 | An hourly snapshot of the records (file dated 08:15Z), before the run ended |
| `held_out_snapshot/reservations.jsonl.gz` | 132,850 | 3,877 | The same snapshot's reservations |
| `smoke/attempts.jsonl.gz` | 11,533 | 12 | Smoke test: 3 problems × 4 arms × 1 |
| `smoke/reservations.jsonl.gz` | 661 | 12 | |
| `smoke/plans/smoke.json` | 1,880 | | The smoke stage's plan |
| `dev/attempts.jsonl.gz` | 90,983 | 120 | Setup check: 30 dev problems × 4 arms × 1 |
| `dev/reservations.jsonl.gz` | 4,045 | 120 | |
| `dev/plans/setup.json` | 2,599 | | The setup stage's plan |

### 2.3 Registration, design and freeze

| File | Bytes | What it holds |
|---|---|---|
| `REGISTRATION.md` | 26,148 | The pre-registration (commit `64abcd7`) |
| `study.yaml` | 3,093 | The spec: model settings, arms, stages, budget, held-out design |
| `split.json` | 45,054 | The 30 dev and 204 held-out problems, each with its file and SHA-256, the dataset pin, and the 8 sensitivity exclusions |
| `select_tasks.py` | 6,264 | Wrote `split.json` |
| `power.py` | 3,978 | The power simulation (no API calls) |
| `project_cost.py` | 4,271 | The cost projection |
| `RELATED_WORK.md` | 5,052 | Related work, as registered |
| `price_check.md` | 1,133 | The price check before the first paid call |
| `freeze.json` | 12,328 | The freeze: arms, config hashes, adapter provenance, sealed sections (`freeze_sha256` `53b8f9bbef4c9bf8bf033fccfcfeb42cca6a6d9e9a01ba13eef2901ec9a6d973`) |

All 17 files whose SHA-256 `REGISTRATION.md` section 11 lists (7 here, 10 under `src/`) still match
those hashes.

### 2.4 Run logs, deviation and kernel evidence

| File | Bytes | What it holds |
|---|---|---|
| `RUNLOG.md` | see the note on sizes | Every stage, approval and post-run step, with times |
| `DEVIATIONS.md` | 11,938 | D1 (resuming after the kernel killed the run) and the note written after the phase |
| `run_heldout.sh` | 4,569 | The held-out supervisor, as changed by D1 |
| `snapshot_heldout.sh` | 1,944 | The hourly record snapshots |
| `held_out_run_log_1.txt` | 2,422 | Supervisor log of the first run |
| `held_out_run_log_2.txt` | 4,177 | Supervisor log of the resumed run |
| `oom_kernel_log.txt` | 21,193 | The kernel's kill lines, matched to records |
| `held_out_snapshot/kernel_oom_boot_2026-11-25T17-15-47.txt` | 124,413 | The kernel's full out-of-memory reports from the run |

### 2.5 Analysis and exploratory reports

| File | Bytes | What it holds |
|---|---|---|
| `analyze.py` | 23,565 | The registered analysis (section 7) |
| `analysis.json` | 45,045 | **The registered result** (SHA-256 `cab6a8170487696bc2ba000bf4573fa083e5150d27b860e8941f88190c83e0af`) |
| `analysis_stdout.txt` | 8,262 | Its printed summary |
| `d1_report.py`, `d1_report.json`, `d1_report.md` | 26,457; 73,553; see 2.6 | D1's promised reports (exploratory) |
| `recheck.py`, `recheck_differing.json`, `recheck_sample.json`, `recheck_killed.json`, `recheck_kernel_oom.txt` | 8,578; 254,160; 154,232; 12,282; 75,872 | Lean re-checks of recorded proofs (exploratory) |
| `recheck_heavy_cpu.py`, `recheck_heavy_cpu.json`, `recheck_heavy_cpu_450.json`, `recheck_heavy_cpu_v1_discarded.json` | 10,398; 9,317; 14,193; 2,931 | CPU-time measurements of F's proofs of `mathd_numbertheory_451` (exploratory) |
| `recheck_speed.py`, `recheck_speed.json` | 6,081; 55,504 | Re-timing of 72 final checks (exploratory) |
| `RESULTS.md` | see 2.6 | The results report |

There is no `results.json` (the protocol's own descriptive report) in this directory. The registered
output is `analysis.json`.

### 2.6 Paper

`paper/PAPER.md` (the paper), `paper/OUTLINE.md` (the outline, kept as written), `paper/REFERENCES_CHECK.md` (70,596 bytes),
`paper/drafts/PAPER_v1.md` (71,258 bytes), `paper/figures/*.svg` (3 figures),
`paper/make_figures.py` and `paper/build.py`.

**Note on sizes.** `RUNLOG.md` (appended to at each step), `RESULTS.md`, `d1_report.md`,
`paper/PAPER.md`, `paper/OUTLINE.md`, the figures and `paper/make_figures.py` were revised on
2026-12-14 (paper v2.1, then the figures' font for print, then paper v2.2's presentation fixes) and change with each revision, and `paper/build.py` lost its draft
labels for release the same day, so their sizes are not given. At commit `0a37ae2` they were:
`RUNLOG.md` 15,022 bytes, `RESULTS.md` 29,632, `d1_report.md` 12,920, `paper/PAPER.md` 63,380,
`paper/OUTLINE.md` 19,170, `paper/make_figures.py` 12,153, `paper/build.py` 5,708.

### 2.7 Code

- The harness is `src/harnesslab/` in the same repository (221 tracked files, 1,538,526 bytes at
  this writing). The Lean adapter is `src/harnesslab/domains/lean/`, the study protocol
  `src/harnesslab/study/`.
- The code files this README cites (`domains/lean/llm.py`, `prover.py`, `adapter.py`;
  `study/protocol.py`, `spec.py`, `runner.py`, `store.py`) are byte-identical at the registration
  commit (`64abcd7`), the held-out run's commits (`e939c64`, `15f7689`) and now.
- Dependencies are in `pyproject.toml` and `uv.lock` (Python 3.12 or later).

### 2.8 Not part of the package

- `paper/build/`: generated HTML and PDF, ignored by git; rebuilt by `paper/build.py`.
- `__pycache__/` and `.lock`: local files, ignored by git.
- `dev/artifacts/`: 151 empty folders and no files (section 5). Git does not track empty folders.

### 2.9 Provenance, license and release files (in git)

- `provenance/`: saved GitHub API responses that record the registration's push, and Software
  Heritage records of the repository's archiving (`provenance/README.md`). Added on 2026-12-14;
  see section 10 for what it names.
- `LICENSE.md`: the license of this directory's files (section 9).
- `release/`: `build_zenodo_package.py` (builds and checks the Zenodo record's files),
  `zenodo_metadata.template.json`, `set_doi.py` (writes the reserved DOI into the files),
  `UPLOAD_STEPS.md`, `arxiv_metadata.py` (prints and checks the arXiv metadata and the PDF) and
  `ARXIV_SUBMISSION.md`.

## 3. How the records map to arms

Every record names its arm twice: `config_label` and `config_hash`. The hashes are in `freeze.json`
(`baseline`, `frozen`, `comparators`). An artifact folder uses the hash's first 16 hex digits.

| Arm | `config_label` | `config_hash` | Folder | Knobs set (all else as B) | Calls at most | Per-attempt limit and reservation |
|---|---|---|---|---|---|---|
| B | `baseline` | `993d6730d926ebc731c14c0292c67a1b95e94a43e1cd935cc062b1439551bf16` | `993d6730d926ebc7` | none | 1 | $0.20024 |
| F | `F` | `8fadd8740a416895ef13cf487e9d99db140b538c8e7b71371f5c52e2f7b7ed28` | `8fadd8740a416895` | `feedback_rounds: 3` | 4 | $0.80096 |
| R4 | `R4` | `40ca2d6a9288fc1d181d0473be3efa4224251cbc9b42c53346804e1f10b3b551` | `40ca2d6a9288fc1d` | `retries: 4` | 4 | $0.80096 |
| P | `P` | `59eb7f95143b9fcfb6ed55261eb29b51a7bb9f44f5188f603a0fca17c5704807` | `59eb7f95143b9fcf` | `feedback_rounds: 3`, `feedback_content: placebo` | 4 | $0.80096 |

- B's knobs: `planning: false`, `retrieval: none`, `tactic_tools: none`, `context_limit_tokens:
  12000`, `feedback_rounds: 0`, `retries: 1`, `feedback_content: lean`.
- Held-out: 1,020 records per hash, and all 4,080 carry `freeze_sha256` `53b8f9bb…d973`. Smoke (3
  per hash) and setup check (30 per hash) use the same four hashes. They ran before the freeze, so
  their records have no `freeze_sha256`.

**Fields that could mislead.**

- **`attempt.details.limits.max_calls_per_attempt` is 12 in every record** (all 4,212: held-out,
  smoke and setup check), though F, R4 and P had a cap of 4 calls and B 1.
  - Why: 12 is the adapter's outer limit (`study.yaml`, `max_calls_per_attempt: 12`, shared with the
    earlier studies; `REGISTRATION.md` 5.1). It is checked before each call (`prover.py` line 486).
  - The cap of 4 comes from the loop itself. `prover.py` (`_attempt`, line 299) runs `retries`
    tries of `1 + feedback_rounds` rounds each. With no tool knob on, a round is exactly one call.
    So F and P make at most 1 × 4 calls, R4 4 × 1, B 1 × 1.
  - The limit of 12 never bound. The most calls in any record is 4 for F, R4 and P, and 1 for B.
    Every attempt stopped by an in-loop pass or by running out of rounds (`stop` is `inloop_pass`
    or `exhausted` in all 4,080).
- **B and R4 show `feedback_content: "lean"`.**
  - Why: with `feedback_knob: true`, the adapter's baseline configuration includes
    `feedback_content: "lean"` (`adapter.py` line 382). R4 is built on the baseline (`study.yaml`:
    `base: baseline, set: {retries: 4}`), so it inherits the value.
  - It has no effect for them. The value changes a prompt in one place only (`prover.py` lines
    324-328), where it words the note for the next round of the same try. Elsewhere it is only
    validated (line 141) and copied into `details.config` (line 679). With `feedback_rounds: 0` a try has one round, and
    the notes start empty at each new try (line 304). So B's and R4's prompts never show Lean's
    report.
  - Checked in the transcripts: every one of R4's 1,389 held-out requests is identical to the first
    request of its file. No B or R4 request contains "did not check" or the placebo sentence.
- **Cost fields.** `reserved_usd` and `attempt.details.limits.cost_limit_usd` are worst-case bounds
  (calls at most × the worst case of one call; `adapter.py`, `max_attempt_cost_usd`), not
  spending. `charged_usd` is what an attempt cost at list prices; it equals `metrics.cost_usd` in
  all 4,080 held-out records. Each call's `worst_case_usd` and `input_bound_tokens` are budget
  bounds too.
- **Lean times.** `metrics.lean_seconds` counts only the in-loop checks (it is 0 in every B record).
  The final check's time is `metrics.verify_seconds`, which equals `verdict.duration_s` and includes
  the wait for a Lean slot. `verdict.details.durations` splits it into `lean_s` and `wait_s`. For
  example, F's `aime_1990_p15` repetition 3 shows 585.3 s: 571.8 s of Lean and 13.5 s of waiting.
- **`seed`** is a per-cell number the harness records. The Lean adapter does not pass it to the
  model.
- **Setup-check records** have `phase: "dev"` and `stage: "setup"`.
- **The 4 interrupted cells.** Their records are the re-runs' (`started_at` 02:15:34-02:15:36Z on
  2026-11-26). Their first attempts have no record (section 4).
- **`verdict.reason` "lean exited with code 137"** marks a final check the kernel killed for memory
  (15 held-out records: F 5, B 4, R4 3, P 3). Like a timeout, it counts as not verified.

## 4. The 4 interrupted attempts

At 01:23:33Z on 2026-11-26 the kernel killed the held-out process. Four cells were in progress.
They have no record from that attempt, the budget charged each its full reservation, and each ran
again first on resuming. A re-run appends to the same `transcript.jsonl`. So each of these 4
transcripts begins with the interrupted attempt's calls, which have no record, followed by the
re-run's calls.

| Arm | Problem | Rep | Transcript (under `held_out/artifacts/`) | First attempt ends at byte | File now | Calls: first attempt + re-run | Cost of the first attempt's calls |
|---|---|---|---|---|---|---|---|
| P | `mathd_numbertheory_451` | 4 | `mathd_numbertheory_451/59eb7f95143b9fcf/4/transcript.jsonl` | 85,999 | 167,639 | 4 + 4 | $0.012795 |
| F | `aime_1999_p11` | 4 | `aime_1999_p11/8fadd8740a416895/4/transcript.jsonl` | 55,263 | 112,143 | 2 + 2 | $0.010138 |
| R4 | `imo_1969_p2` | 4 | `imo_1969_p2/40ca2d6a9288fc1d/4/transcript.jsonl` | 43,272 | 72,481 | 1 + 1 | $0.008954 |
| P | `amc12_2001_p5` | 2 | `amc12_2001_p5/59eb7f95143b9fcf/2/transcript.jsonl` | 17,659 | 104,979 | 1 + 4 | $0.002887 |

- **The offsets** are from `RUNLOG.md` ("Held-out stop and resume"). Checked against the files:
  each falls exactly at a line boundary. The lines before it have request ids that are not in the
  cell's record. The lines after it are exactly the record's calls, in order. In all, 8 calls
  have no record.
- **To split a file:** `head -c 85999 transcript.jsonl` gives the first attempt, and
  `tail -c +86000 transcript.jsonl` the re-run (use each row's offset, and offset + 1).
- **`proof.lean` and `verify/` in these 4 cells are the re-runs'.** Each `proof.lean` equals the
  last proof in the re-run's part of the transcript, and the files are dated 02:16-02:26Z.
  - The first attempt of the `mathd_numbertheory_451` cell had written an 844-byte `proof.lean`
    (`RUNLOG.md`); the re-run replaced it with a 1,248-byte one. The first attempt's last proof in
    the transcript is 844 bytes too, so that proof is still readable there.
  - No first attempt left `verify/` files: the adapter writes them only after a final check
    returns (`adapter.py` line 487), and none had returned.
  - Whether the other three first attempts had written a `proof.lean` is not recorded.
- **Outcomes of the re-runs** (from the records): F `aime_1999_p11` and R4 `imo_1969_p2` verified;
  P `mathd_numbertheory_451` not verified (its final check was killed again); P `amc12_2001_p5` not
  verified (a Lean error).

## 5. The setup check (`dev/`) and the smoke test (`smoke/`)

- **The setup check kept no transcripts, by design.** The line that decides it is
  `src/harnesslab/study/protocol.py` line 653:
  `keep_artifacts=self.spec.keep_dev_artifacts or stage.phase == "smoke"`.
  - `keep_dev_artifacts` defaults to false (`src/harnesslab/study/spec.py` line 246), and
    `study.yaml` does not set it. The setup stage's phase is `dev`, so nothing was kept.
  - The held-out phase always keeps them (`protocol.py` line 1014, `keep_artifacts=True`).
  - The runner deletes each empty cell folder (`src/harnesslab/study/runner.py` line 424), but not
    its parents. So `dev/artifacts/` holds 151 empty folders (itself, 30 problem folders and 120
    arm folders) and no files.
  - The 120 setup records still hold each round's proof and the in-loop verdict, but not the
    prompts or replies. They made 145 calls and cost $0.270119. 114 of 120 attempts verified.
- **`smoke/`** holds the smoke test: 3 dev problems (`mathd_numbertheory_30`, `amc12a_2008_p15`,
  `amc12a_2019_p21`) × 4 arms × 1 repetition, run 2026-11-25 08:38-08:50Z.
  - 12 records (`smoke/attempts.jsonl.gz`), 12 reservations and the plan.
  - The 12 cell folders are in the archive: 48 files, 12 transcripts, 20 calls. They cost
    $0.054594, and 9 of 12 attempts verified.
  - `RUNLOG.md` ("Smoke test check") says what the transcripts were checked for: an identical first
    request in every arm, R4's later requests identical to its first, Lean's report in F, the
    placebo sentence in P, and one call for B.

## 6. Thinking in the transcripts

- **What the harness sent.** `src/harnesslab/domains/lean/llm.py` line 130:
  `"thinking": {"type": "adaptive"}`, with `"output_config": {"effort": "medium"}`. The thinking
  parameter has no other key. **The requests did not set a display option.** The code is the same
  at the registration commit and in the run's commits. `freeze.json` records it as
  `"thinking": "adaptive"` in the adapter's provenance.
- **The transcripts do not record this parameter.** Their `request` field holds only `system`,
  `messages` and `tools` (all 5,187 lines), and the word "adaptive" appears in none of them. So the
  parameter is known from the code and the provenance, not from a transcript.
- **What came back.**
  - Held-out: 4,727 thinking blocks in 5,167 calls; 440 calls returned no thinking block.
  - Smoke: 20 thinking blocks in 20 calls.
  - **Every one of the 4,747 thinking blocks has empty text** (`"thinking": ""`) and a `signature`.
    No `redacted_thinking` block occurs.
  - The signatures are opaque base64 strings of 912 to 89,280 bytes (median 5,840). They take
    77,820,656 bytes in all: 77,583,560 of the 97,467,738 bytes of held-out transcripts (80%), and
    237,096 of the 325,164 bytes of smoke transcripts.
- **So the transcripts hold the prompts, the replies' text and the token counts, not the model's
  reasoning.** The requests set no `display` option, and Anthropic's documentation says that for Claude Haiku
  5.5 the default is "omitted": thinking blocks come back with an empty `thinking` field and the
  encrypted thinking in `signature`, and the thinking tokens are still billed
  (https://platform.claude.com/docs/en/build-with-claude/thinking, "Controlling thinking display",
  read 2026-12-14). The model can also skip thinking, which is why 440 held-out calls have no
  thinking block.
- No thinking block is sent back in a later request. Every one of the 5,187 requests is a single
  user message of plain text, with no tools (each round is a fresh request).

## 7. Recomputing the registered analysis

From the repository root, with Python 3.12 or later and `pydantic` 2.7 or later (for example after
`uv sync`):

```bash
python studies/2026-11-math-feedback-haiku/analyze.py --out /tmp/analysis.json
cmp /tmp/analysis.json studies/2026-11-math-feedback-haiku/analysis.json && echo identical
```

- **The registered command** (`REGISTRATION.md` section 6) is
  `python studies/2026-11-math-feedback-haiku/analyze.py`. Without `--out` it overwrites the
  study's `analysis.json`, so use `--out` to compare.
- **What it reads:** `held_out/attempts.jsonl.gz` (read directly; the harness refuses if an
  uncompressed `attempts.jsonl` also exists), `freeze.json` and `split.json`. The two spend totals in its cost section also need
  `smoke/attempts.jsonl.gz` and `dev/attempts.jsonl.gz` (together $0.324713), and each phase's
  `reservations.jsonl.gz` (the 4 held-out reservations with no record add $3.20384). A missing file
  is read as empty and raises no error, so all of these must be present for the output to match
  `analysis.json`. It needs no transcripts, no Lean, no network and no API key. It prints a summary and writes one JSON file.
- **Compare against `analysis.json`,** the registered result, and the printed summary against
  `analysis_stdout.txt`.
- **Checked on 2026-12-14** (Python 3.12.3, pydantic 2.13.5, about 70 s), with the output written
  to a temporary folder outside the repository. The output was **byte-identical** to
  `analysis.json` (both SHA-256 `cab6a817…e0af`). The printed summary was identical to
  `analysis_stdout.txt` except its last line, which names the output path.

## 8. Upstream data: miniF2F in Lean 4

- **Source:** `yangky11/miniF2F-lean4`, https://github.com/yangky11/miniF2F-lean4, pinned at commit
  `5746b7d6c47855ce1294bed87329618ff7f1bc31` (dated 2026-03-25). `split.json` and `freeze.json`
  record the same repository and commit.
- **License:** MIT. Read from the `LICENSE` file at the pinned commit, in the checkout the harness
  used. Its copyright line is exactly:

  > Copyright (c) Meta Platforms, Inc. and affiliates.

  `split.json` records the license as "MIT (Copyright (c) Meta Platforms, Inc. and affiliates)".
  The full notice is in Appendix A below.
- **What of it is in this package:** the problem statements. Each appears in the first request of
  every transcript and in each `verify/candidate.lean`. `split.json` gives each problem's file path
  and SHA-256. The MIT license asks that its notice go with copies or substantial portions, so ship
  Appendix A (or the upstream `LICENSE`) with the archive. The archive itself does not contain it.
- **Not checked here:** the port's README links to `openai/miniF2F`, `facebookresearch/miniF2F`
  and the miniF2F paper (arXiv 2109.00110). Their licenses were not read for this README.

## 9. License

**Chosen by the owner on 2026-12-14: MIT for the code, CC BY 4.0 for the rest.** `LICENSE.md` in
this directory sets it out: the `*.py` and `*.sh` files and `src/` keep the repository's MIT
`LICENSE` (`pyproject.toml` says `license = "MIT"`); the records, the transcripts archive, the
reports and the paper's text are under Creative Commons Attribution 4.0 International. The
miniF2F statements inside keep their own MIT notice (section 8), and the saved API responses in
`provenance/` are not covered. Before `LICENSE.md` was added, the repository's only license file
for these files was its root MIT `LICENSE`; the only other license file in the repository covers a
bundled web library (`src/harnesslab/web/static/htmx.LICENSE`, Zero-Clause BSD). Not checked
here: whether the model provider's terms say anything about publishing model outputs.

## 10. Privacy

**Scanned on 2026-12-14** (counts only; no match was printed). Patterns: `sk-ant-`, `sk-` at a word
start, `api_key=`, `Bearer`, `ghp_`, `github_pat_`, `x-api-key`, `ANTHROPIC_API_KEY`, email
addresses, local paths (`/home/`, `/root/`, `/tmp/`) and request ids (`req_…`).

| Scanned | Key or token patterns | Emails | Local paths | Request ids |
|---|---|---|---|---|
| The archive's 15,846 files (`held_out/artifacts`, `smoke/artifacts`; 105,778,308 bytes) | 0 | 0 | `/home/` 0, `/root/` 0, `/tmp/` 6,949 in 3,892 files, all `verify/lean.jsonl` | 5,187 (one per call) |
| The 55 files of this directory tracked by git, `.gz` decompressed (54,915,474 bytes) | 0 | 1: `noreply@anthropic.com` | `/home/` 1, `/tmp/` 15 in 2 files | 10,198 in the 4 record files |
| `provenance/` (6 files) | 0 | 5, all `noreply@anthropic.com` | 0 | 0 |
| The rest of the repository, which a snapshot of it also carries (473 tracked files outside this directory at commit `9858583`, `.gz` decompressed) | Only the fake tokens of the redaction and safety tests, in 9 files under `tests/` | 9: `noreply@anthropic.com` 1, `example.invalid` 6, `example.com` 2 | `/home/` 0, `/root/` 0, `/tmp/` 25 (in `docs/`, `tests/` and other studies), `/Users/alice` and `/Users/bob` 18 (fixtures in `tests/test_safety.py`) | 1,339, in other studies' records |

Claude session links (`claude.ai/code/session_`) were counted separately: 0 in the archive, 1 in
the tracked files (`snapshot_heldout.sh` line 31, the trailer it writes) and 1 in `provenance/`
(the commit message saved in `swh_revision_64abcd7.json`).

**What remains, on purpose:**

- **Container paths.** Lean's messages name its temporary check file
  (`/tmp/harnesslab-lean-<random>/Candidate.lean`). The last line of `analysis_stdout.txt` names
  the folder `analysis.json` was written to. `RUNLOG.md` names two Lean temporary folders, and
  `paper/REFERENCES_CHECK.md` a temporary clone.
- **Request ids** (`req_…`) of every call, in the records and transcripts.
- **`noreply@anthropic.com`** in the `Co-Authored-By` trailer that `snapshot_heldout.sh` writes. All
  204 commits on the branch carry that trailer, and 179 a `Claude-Session:` link.
- **Git history: already public, and cannot be withdrawn.** The repository and its history are
  public on GitHub, and Software Heritage archived them on 2026-12-14. Of the 204 commits on this
  branch, 50 have a `gmail.com` author address: the owner's own commits on `main`. The other 154,
  this study's commits, are authored as `noreply@anthropic.com`. A scan before release can still
  keep findings out of the transcripts archive and out of later commits, not out of this history.
- **`provenance/`** saves GitHub API responses that name the repository's owner account.

**A scan for key-like strings (`sk-ant-`, `sk-`, `api_key=`, `Bearer`, `ghp_`, `github_pat_`),
email domains and session links is re-run on the exact archive and the exact release commit** by
`release/build_zenodo_package.py --verify` (its `CHECKS.txt`, `release/UPLOAD_STEPS.md` step 3).
Not re-counted: the names `x-api-key` and `ANTHROPIC_API_KEY` (a real key in either place starts
with `sk-ant-`, which is counted), and local paths and request ids, which remain on purpose. The counts above describe
the files on 2026-12-14, while several files were still being edited.

## 11. Known issues

- **The out-of-memory events** (figures from `DEVIATIONS.md`, `d1_report.md` and `RESULTS.md`; the
  15 exit-137 verdicts and the late timeouts below were checked in the records). The run's processes
  shared a 14.3 GB memory limit. Final checks of one problem, `mathd_numbertheory_451`, grew to
  13.2-13.9 GB, and the kernel killed Lean processes in 18 events. Once (01:23:33Z) it also killed
  the held-out process, which interrupted 4 cells (section 4). The run resumed under deviation D1,
  committed after 2,202 of 4,080 records. The memory events set 17 of the 20 final verdicts of
  `mathd_numbertheory_451`, and two verdicts on other problems whose proofs pass when re-checked
  alone (F `aime_1990_p15`, B `imo_2019_p1`). The records stay as recorded: a killed check counts as
  not verified. Details: `DEVIATIONS.md` (D1 and its note after the phase), `paper/PAPER.md` section
  6 and Appendix D, `d1_report.md`, `RESULTS.md` section 7.
- **Late timeouts.** The registered verifier timeout is 300 s. While the held-out process stalled
  under memory pressure, it fired late in 3 final checks: 487.5 s (R4 `mathd_numbertheory_451`
  rep 2), 571.8 s (F `aime_1990_p15` rep 3) and 720.7 s (B `mathd_numbertheory_451` rep 0) of
  Lean time, from the records' `verdict.details.durations.lean_s`. None passed.
- **The $3.20 charge versus what the calls cost.** The budget charged each interrupted cell its full
  reservation: 4 × $0.80096 = $3.20384. The 8 calls their transcripts record cost $0.0347737 at
  list prices (the sum of their `cost_usd`). A call still running at the kill would not be in the
  transcript, so whether more was billed is not known. Spend: $17.334865 in the records (smoke
  $0.054594, setup check $0.270119, held-out $17.010152), $20.538705 with the $3.20384.
- **Documents revised after the run.** `RESULTS.md`, `d1_report.md`, `paper/PAPER.md`,
  `paper/OUTLINE.md`, the figures and `paper/make_figures.py` were revised on 2026-12-14 (paper
  v2.1; then the figures' font, so that the PDF embeds outline fonts, with the same numbers), and the paper, `RESULTS.md`, `paper/build.py` and this README lost their draft labels
  for release the same day. The records, transcripts, analysis and evidence files did not change.

## 12. Release steps

1. **Final text: done on 2026-12-14.** The owner approved the release; the paper, `RESULTS.md`,
   `paper/build.py` and this README lost their draft labels. The Zenodo DOI exists only once the
   owner reserves it; `release/set_doi.py` writes it, with the year of publication, into every
   file that needs it at once.
2. **License: done on 2026-12-14** (section 9): MIT for the code, CC BY 4.0 for the rest
   (`LICENSE.md`); the Zenodo record's README carries the miniF2F notice.
3. **Privacy scan** on the exact archive and the exact release commit: key-like strings, email
   domains and session links, by `release/build_zenodo_package.py --verify` (section 10).
4. **Zenodo (the owner's account):** reserve the DOI, run `release/set_doi.py`, commit and push
   (the release commit), build with `--verify --release`, upload and publish
   (`release/UPLOAD_STEPS.md`, steps 2 to 6). The record names the release commit: the snapshot's
   folder name and the GitHub link in its metadata.
5. **arXiv (the owner's account), after the Zenodo record:** `release/ARXIV_SUBMISSION.md`.
6. Before about 2027-02-23, when GitHub's event list drops the registration's push: take the
   Wayback Machine snapshots and push the tag `prereg-math-feedback-haiku`
   (`provenance/README.md`). Optional: the paper says none was made on 2026-12-14 and points to
   `provenance/README.md` for any taken later.
7. Keep the release commit reachable from `main` with a merge commit (no squash, no rebase), or at
   least with a tag, so that the commits named in the paper stay in the history.

## Appendix A. miniF2F-lean4's license (MIT), as in its `LICENSE` at `5746b7d`

```text
MIT License

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
