# Putting the study on Zenodo: steps for the owner

The scripts in this folder only build and check files on this machine; they upload nothing. A
published Zenodo record is public at once and gets a registered DOI; treat publishing as permanent
(step 5 says what can still be undone). Every step that sends something to Zenodo is the owner's.

## What the record holds

| File | What it is |
|---|---|
| `harness-lab-<commit>.tar.gz` | the repository at the release commit (`git archive`, committed files only) |
| `lts-search-haiku_records-redacted.tar.gz` | the attempt and reservation records of all three phases, with all text removed (`redact_records.py`) |
| `REPORT.pdf` | the short report, rendered from `REPORT.md` at the release commit |
| `README.md` | what the files are, how to check them and recompute the analysis, licences, citation |
| `SHA256SUMS` | checksums of the four files above |

Of this study, the record holds no problem text, prompt as sent to the model, model output, transcript, checker log or
merged LTS proof (`REGISTRATION.md`, section 15). The full records hold these; they stay with the
owner and are never uploaded. The snapshot is the whole repository, so it also holds the earlier
studies (`studies/2026-11-*`), whose committed records include their model output and miniF2F
statements, as in the earlier record 10.5281/zenodo.25195432. `studies/2026-11-math-feedback-haiku`
is under its own `LICENSE.md`, the other earlier studies under the root `LICENSE` (they have no
licence file of their own); material from others in them, such as the miniF2F statements (MIT,
from miniF2F-lean4), keeps its licence.

## 0. Before anything goes to Zenodo (owner decisions)

1. **Approve the description.** `description` in `zenodo_metadata.template.json` states the result
   in the meaning the owner approved on 2026-12-20 (`RESULTS.md`). Any change to it needs the
   owner's approval again.
2. **Approve the report.** `REPORT.md` is a draft for the owner's approval. When it is approved,
   its status line changes (step 3.1); the build lists the draft label as a release blocker until
   then.
3. **Licences for this study.** The same split as the earlier study: MIT for the code, CC BY 4.0
   for the study's other files, including the redacted records and the report (`LICENSE.md` in
   the study folder). The template's `license` is `cc-by-4.0`; add *MIT License* in the web form
   (the API's `license` field takes one id). The problem ids, paths and hashes refer to
   formal-conjectures and Left to Solve (both Apache-2.0 for their code and Lean files);
   `LICENSE.md` says so, and the record holds none of their texts.
4. **Creators.** Koçak, Bilgin, the only creator (as the ORCID record and both earlier Zenodo
   records have it; the files and the citation keep "Kocak"), ORCID iD 0000-0002-8240-5604, no
   affiliation. The form fills an affiliation from ORCID; remove it. The description carries the competing-interests sentence of
   `REGISTRATION.md`, section 17.
5. **Related works**, in the template: the GitHub tree at the release commit (*Is derived from*),
   the two pinned sources, formal-conjectures and Left to Solve (*References*), and the earlier
   study's two records, 10.5281/zenodo.25195432 (data and code) and 10.5281/zenodo.25274638
   (preprint) (*References*).
6. **The draft package.** Steps 1 and 2 upload a draft package; step 3 replaces it with the
   release build. Build the draft from the repository root, in the project's environment (step
   3.2), into a new folder **outside the repository**. `--records` is the study folder with the
   full records on the machine that has them, or the redacted archive the author handed over
   (its SHA-256 is checked against the one `build_zenodo_package.py` records). Add `--no-pdf` if
   pandoc, node or Playwright are missing (step 3.2); the draft then has four files:

```bash
uv run python studies/2026-12-lts-search-haiku/release/build_zenodo_package.py --version draft --records <study folder or lts-search-haiku_records-redacted.tar.gz> --out <new folder outside the repository> --verify
```

   Its `CHECKS.txt` lists as release blockers the citation's DOI placeholder, the version
   "draft", REPORT.md's draft status line (and the left-out PDF with `--no-pdf`); that is expected
   until step 3. It must say "check failures: 0", and every check of step 3.3 except "release
   blockers: 0" must already hold before anything is uploaded.

The script refuses to build when this study's `release/` folder in the working tree differs from
the commit it builds: the template, the upload steps and the redactor it uses are the commit's.

## 1. Rehearse on the Zenodo sandbox (optional)

https://sandbox.zenodo.org is a separate copy of Zenodo for tests, with its own account and
tokens. Do steps 2 and 4 there with the draft package, check the draft in **Preview**, then delete
it. Do not press **Publish** on the sandbox (published sandbox records are public), and never copy
a DOI from it: the API's `prereserve_doi` prints a real-looking `10.5281` DOI even there.

## 2. Create a draft and reserve the DOI (web interface)

1. On https://zenodo.org, log in, then choose **New upload**.
2. **Files:** upload the files that `CHECKS.txt` lists as `upload:` (five, or four without
   `REPORT.pdf`). Do not upload `zenodo_metadata.json`, `UPLOAD_STEPS.md` or `CHECKS.txt`.
3. **Digital Object Identifier:** answer that you do not have one yet, then **Get a DOI now!**
   Copy it. From here on, do not delete this draft: a deleted draft loses its reserved DOI.
4. **Basic information**, from `zenodo_metadata.json`: resource type *Dataset*, title, creators,
   description, licences (*Creative Commons Attribution 4.0 International*, and add *MIT
   License*), keywords, version, language *English*. The description is HTML: paste it through
   the editor's source-code button (`<>`), then check it in **Preview**.
5. **Related works**, from `related_identifiers` (step 0.5).
6. **Save draft.** Do not press **Publish**.

## 3. Rebuild the package with the DOI

1. After the owner approves the report and the description: change `REPORT.md`'s status line from
   draft to approved (with the date), commit and push. That commit is the release commit.
2. From the repository root, in the project's environment, build into a new folder **outside the
   repository** (the script refuses a folder inside any working tree). The environment needs:
   - Python 3.12 or later with pydantic 2.7 or later, as `uv sync` sets up;
   - for `REPORT.pdf`: `pandoc`, `node`, and the npm package `playwright` that `require()` can
     find (for example with `NODE_PATH` set to the global `node_modules`) with its Chromium
     (`npx playwright install chromium`). Test them first:
     `uv run python studies/2026-12-lts-search-haiku/release/build_report.py <some folder>/test.pdf --commit <release commit>`.

   `--records` is the draft's redacted archive (or the study folder with the full records).
   `--year` is the year you will publish; the README's citation carries it:

```bash
uv run python studies/2026-12-lts-search-haiku/release/build_zenodo_package.py --commit <release commit> --version 1.0 --year <publication year> --doi 10.5281/zenodo.<number> --records <path to lts-search-haiku_records-redacted.tar.gz> --out <new folder outside the repository> --release
```

3. `--release` runs every check of `--verify` and exits 1 if one fails; then the folder holds
   only `CHECKS.txt`, so no file can be uploaded by mistake. Read `CHECKS.txt` in that folder. Stop unless all of these hold:
   - "check failures: 0" and "release blockers: 0";
   - the records archive's SHA-256 matches the recorded value;
   - the registration's SHA-256 matches, and the snapshot's `analysis.json` matches the
     registered output;
   - the snapshot's study folder has no records, Lean files, artifacts, transcripts or reference
     proofs (`[]`);
   - the redacted records: 3912 records, each byte-identical to the redactor's output, problems
     `[]`;
   - the analysis recomputed from the snapshot and the redacted records alone is byte-identical,
     and only the last printed line (the output path) differs from `analysis_stdout.txt`;
   - the snapshot scan: `key_pattern_files_outside_tests` `[]` (the matches are fake tokens in
     the tests), email domains only `anthropic.com` (`noreply@anthropic.com`), `example.invalid`
     and `example.com`, and `unexpected_session_link_files` `[]`. Its `session_link_files` are
     the earlier study's two files, `studies/2026-11-math-feedback-haiku/snapshot_heldout.sh` and
     `studies/2026-11-math-feedback-haiku/provenance/swh_revision_64abcd7.json` (a commit
     trailer, kept on purpose by that study and already public in its record);
   - the redacted-records scan: no key-like string, no email and no session link.

## 4. Replace the draft's files and metadata

Keep the draft itself: it holds the reserved DOI. In it:

1. delete the draft's `harness-lab-<commit>.tar.gz`, `README.md`, `SHA256SUMS` and, if the draft
   has one, `REPORT.pdf`, and upload the rebuilt ones (the records archive is the same file and
   can stay);
2. copy again, from the rebuilt `zenodo_metadata.json`, every field that names the commit or an
   archive: the description, the version and the GitHub link in Related works;
3. check the creators, licences and description against what the owner approved.

## 5. Publish (treat as irreversible)

Pressing **Publish** is the owner's own action in the owner's account. Before that, set
**Publication date** to the day you publish, in the year given to `--year` (the README's citation
carries that year; if publishing slips into another year, rebuild with the new `--year` and
replace `README.md` and `SHA256SUMS` first). Zenodo pre-fills the day the draft was created.

Once published, the record and its files are public and the DOI is registered. Zenodo's help
pages say the owner can still delete the record within 30 days of publication (a tombstone page
stays) and can restrict access to its files at any time; after that, deletion needs a justified
request to Zenodo support. Plan on a new version with a new DOI for any fix to the files. The
metadata can be edited at any time without a new version.

## 6. After publishing

1. Check that `https://doi.org/<DOI>` opens the record and that the files download.
2. Download the files from the record and run `sha256sum -c SHA256SUMS` on them.
3. Record the DOI in `RUNLOG.md` and, if wanted, in `RESULTS.md` and `studies/README.md`.

## Alternative: the deposit API

The earlier study's `release/UPLOAD_STEPS.md` (folder `studies/2026-11-math-feedback-haiku/`)
gives the `curl` requests for Zenodo's deposit API (a token with the scope `deposit:write`, which
cannot publish). They apply here, except the upload loop, which for this record is:

```bash
for f in harness-lab-*.tar.gz lts-search-haiku_records-redacted.tar.gz REPORT.pdf README.md SHA256SUMS; do curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" --upload-file "$f" "BUCKET/$f"; echo; done
```

In step 4, delete the draft's old snapshot archive first: a file with a new name does not replace
it, while `REPORT.pdf`, `README.md` and `SHA256SUMS` are overwritten under the same names and the
records archive stays.
