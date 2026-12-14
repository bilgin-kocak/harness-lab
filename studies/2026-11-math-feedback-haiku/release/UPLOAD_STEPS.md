# Putting the study on Zenodo: steps for the owner

The scripts in this folder only build and check files on this machine; they upload nothing. A
published Zenodo record is public at once, gets a registered DOI and makes the transcripts public
for the first time; treat publishing as permanent (step 5 says what can still be undone). So every
step that sends something to Zenodo is the owner's.

## 0. Before anything goes to Zenodo (owner decisions)

1. **Approve the claims.** The record's description (`description` in
   `zenodo_metadata.template.json`) states the result in the words of the paper's abstract. It
   must change if the abstract does. Approved by the owner on 2026-12-14, as it stands at commit
   `5331795`; any later change to it needs the owner's approval again.
2. **Creators.** Name, affiliation and ORCID iD for each author, in citation order. Put them in
   the template, not only in the web form, so the record's text is in git. Set on 2026-12-14:
   Kocak, Bilgin, the only creator, ORCID iD 0000-0002-8240-5604; no affiliation (the owner chose to leave it empty).
   The paper and `RESULTS.md` carry the owner's competing-interests sentence (Annealab).
3. **License.** Chosen on 2026-12-14: MIT for the code, CC BY 4.0 for the records,
   transcripts, reports and the paper's text (`LICENSE.md` in the study folder;
   `RELEASE_README.md`, section 9). The template's `license` is `cc-by-4.0` and `LICENSE_NOTE` in
   `build_zenodo_package.py` writes the same into the record's `README.md`. The web form accepts
   more than one license, and Zenodo's help gives this very case (software under MIT,
   documentation under CC-BY): declare both, *Creative Commons Attribution 4.0 International* and
   *MIT License*. The API's `license` field takes one id, so add MIT in the web form before
   publishing.
4. **Citation:** set on 2026-12-14 in `CITATION_NOTE` (`build_zenodo_package.py`): creator, year,
   title, *[Data set]*, Zenodo, DOI. The year and the DOI are placeholders until step 3.
5. **Draft labels:** removed on 2026-12-14, after the owner approved the release, from
   `paper/PAPER.md`, `RESULTS.md`, `paper/build.py` and `RELEASE_README.md`. The only placeholders
   left are `[Owner: Zenodo DOI]` (the paper's section 9, `RELEASE_README.md` twice,
   `CITATION_NOTE`) and `[Owner: publication year]` (`CITATION_NOTE`); `set_doi.py` fills both.
6. **Timing.** Publish the record before, or together with, the paper, so that the paper can
   cite its DOI. A reserved DOI (step 2) lets the paper cite it before publication.
7. **The draft package.** Steps 1 and 2 upload a package built from the current commit without
   `--release`; step 3 replaces it with the release build. From the repository root, into a new
   empty folder outside the repository (same environment as in step 3.6):

```bash
uv run python studies/2026-11-math-feedback-haiku/release/build_zenodo_package.py --version draft --transcripts <path to math-feedback-haiku_transcripts_2026-12-09.tar.gz> --out <new empty folder outside the repository> --verify
```

   Its `CHECKS.txt` lists the DOI and year placeholders as release blockers; that is expected until
   step 3. Every other check in step 3.7 should already hold.

The build lists as "release blockers" in `CHECKS.txt` the placeholders and draft labels it finds
in `RELEASE_README.md`, `paper/PAPER.md`, `RESULTS.md`, `paper/build.py`, `LICENSE_NOTE`,
`CITATION_NOTE` and the metadata template. With `--release` it checks them before anything else
and writes nothing while one is left. It does not check other files: `REGISTRATION.md` (frozen by
its hash), `RUNLOG.md`, `paper/OUTLINE.md`, `paper/drafts/PAPER_v1.md` and the pilot's
`studies/2026-11-math-pilot/REPORT.md` keep their labels as records of their time. The pilot
report's "not for quoting" label predates the owner's approval of the paper, which quotes its
estimates as exploratory.

## 1. Rehearse on the Zenodo sandbox (optional, recommended)

https://sandbox.zenodo.org is a separate copy of Zenodo for tests: its own account, its own
tokens, test DOIs that do not resolve. Do steps 2 and 4 there with the draft package (step 0.7)
(in step 4, delete the four files and upload the same ones again), and check the draft in
**Preview** (title, creators, description, files, related works). Then delete the sandbox draft.

- **Do not press Publish on the sandbox.** Published sandbox records are public: anyone can list
  them and download their files, and until the real record is published the transcripts are not
  public. To rehearse
  publishing, use a sandbox draft without the transcripts archive.
- **Skip step 3 on the sandbox:** never commit or push a DOI from the sandbox, and do not copy any
  DOI it shows (the API's `prereserve_doi` prints a real-looking `10.5281` prefix even on the
  sandbox).

## 2. Create a draft and reserve the DOI (web interface)

1. On https://zenodo.org, log in, then choose **New upload**.
2. **Files:** upload the four upload files of the draft package (step 0.7): `harness-lab-<commit>.tar.gz`,
   `math-feedback-haiku_transcripts_2026-12-09.tar.gz`, `README.md` and `SHA256SUMS`. Do not
   upload `zenodo_metadata.json`, `UPLOAD_STEPS.md` or `CHECKS.txt`.
3. **Digital Object Identifier:** answer that you do not have one yet, then **Get a DOI now!**
   (reserves it). Copy it. From here on, **do not delete this draft**: Zenodo says "If you delete
   the draft upload, the reserved DOI will be lost", and step 3 writes this DOI into the
   repository and the paper.
4. **Basic information**, from `zenodo_metadata.json`: resource type *Dataset*, title, creators,
   description, licenses (*Creative Commons Attribution 4.0 International* from the file, and add
   *MIT License*, step 0.3), keywords, version, language *English*. The description is HTML: paste
   it through the editor's source-code button (`<>`), not into the text area, then check the
   paragraphs and code formatting in **Preview**.
5. **Related works**, from `related_identifiers`: the GitHub commit; the Software Heritage
   revision, as the URL
   `https://archive.softwareheritage.org/swh:1:rev:64abcd7d920bb8f702f42db50a726fd8b899943d`
   (Zenodo has no Software Heritage identifier scheme); miniF2F-lean4; the miniF2F paper
   (arXiv:2109.00110).
6. **Save draft.** Do not press **Publish**.

## 3. Put the DOI into the repository, then rebuild the package

1. From the repository root, write the reserved DOI into the files. It refuses the sandbox's
   `10.5072` test prefix and anything that is not `10.5281/zenodo.<number>`, but it cannot tell a
   sandbox DOI printed with `10.5281` from a real one: copy the DOI only from the draft on
   zenodo.org. `--year` is the year you will publish, by default the current one; try `--dry-run`
   first if you like:

```bash
python studies/2026-11-math-feedback-haiku/release/set_doi.py 10.5281/zenodo.<number>
```

2. Check the change with `git diff`: the DOI appears in `paper/PAPER.md` (section 9; since paper
   v2.2 also on page 1, written by hand, so a new DOI must be edited there too),
   `RELEASE_README.md` (the opening paragraph and section 2.1) and `CITATION_NOTE`, with the year.
3. Rebuild the paper's PDF, so that the copy for arXiv carries the DOI:
   `python studies/2026-11-math-feedback-haiku/paper/build.py` (writes `paper/build/PAPER_full.pdf`,
   which git ignores). Then run
   `python studies/2026-11-math-feedback-haiku/release/arxiv_metadata.py`: it must end with
   "All checks passed." (`ARXIV_SUBMISSION.md`).
4. (Optional, before about 2027-02-23.) If you took the Wayback Machine snapshots of the two
   GitHub API requests, put their URLs in `provenance/README.md` in place of the "Not yet done"
   paragraph, and push the registration tag if it is still only local.
5. Commit and push. This commit is the release commit.
6. Rebuild the package at that commit, into a new empty folder **outside the repository** (the
   script refuses a folder inside any working tree of the repository, so the transcripts are not
   committed by accident). Run it with the project's environment (Python 3.12 or later with
   pydantic 2.7 or later, as `uv sync` sets up), because `--verify` runs the registered analysis
   with the same interpreter:

```bash
uv run python studies/2026-11-math-feedback-haiku/release/build_zenodo_package.py --commit <release commit> --version 1.0 --transcripts <path to math-feedback-haiku_transcripts_2026-12-09.tar.gz> --out <new empty folder outside the repository> --verify --release
```

7. Read `CHECKS.txt` in that folder. Stop unless all of these hold:
   - "release blockers: 0";
   - the registration's SHA-256 matches, and the snapshot's `analysis.json` matches the
     registered output;
   - the manifest line says 0 missing or mismatched and 0 files not listed;
   - the analysis recomputed from the snapshot alone is byte-identical;
   - the scan found no key-like string in the transcripts, and in the snapshot only under
     `tests/` (`key_pattern_files_outside_tests` is empty; the matches are the fake tokens of the
     redaction and safety tests, 22 in 9 files at commit 01c6f5c);
   - the email domains are only `anthropic.com` (`noreply@anthropic.com`), `example.invalid` and
     `example.com`, and the session-link files are the two that `RELEASE_README.md` section 10
     names.

## 4. Replace the draft's files and metadata

Keep the draft itself: it holds the reserved DOI. In it:

1. delete the four files of the draft package, and upload the four rebuilt ones;
2. copy again, from the rebuilt `zenodo_metadata.json`, every field that names the commit or the
   archive: the description (it names `harness-lab-<commit>.tar.gz` and the full commit hash), the
   version, and the GitHub link in Related works;
3. check the creators, licenses and description against what the owner approved.

## 5. Publish (treat as irreversible)

The owner approved the release on 2026-12-14; pressing **Publish** is the owner's own action in
the owner's account. Before that, set **Publication date** to the day you publish (in the year
given to `set_doi.py`): Zenodo pre-fills the day the draft was created, and the citation
shows that date.

Once published, the record and its files are public and the DOI is registered. Zenodo's help
pages say the owner can still delete the record within 30 days of publication (a tombstone page
with the citation stays) and can restrict access to its files at any time; after 30 days,
deletion needs a justified request to Zenodo support (for example, exposure of personal data).
Its pages disagree on whether you can change the files yourself after publication, so plan on a
new version with a new DOI for any fix to the files; the earlier version stays listed. The
metadata (description, related works) can be edited at any time without a new version.

## 6. After publishing

1. Check that `https://doi.org/<DOI>` opens the record and that the files download.
2. Download the files from the record and run `sha256sum -c SHA256SUMS` on them.
3. Submit the paper to arXiv: `ARXIV_SUBMISSION.md` in this folder.
4. When the paper has an arXiv id, edit the record's metadata: add a related work with relation
   *Is supplement to*, type *Preprint*, and the arXiv id; if the record has the template's notes
   (the API path sets them), update them too. This changes the metadata only, not the files, and
   keeps the DOI.

## Alternative: the deposit API instead of the web interface

Steps 2 and 4 can also be done with Zenodo's REST API. Make a personal access token (account
settings, *Applications*) with the scope `deposit:write`, which can create drafts, set metadata
and upload but cannot publish; add `deposit:actions` only to publish through the API. Keep the
token in an environment variable, never in a file in the repository and never in the shell
history:

```bash
read -rs ZENODO_TOKEN && export ZENODO_TOKEN
```

Use `https://sandbox.zenodo.org/api` with a sandbox token to rehearse (a separate account and
token), and `https://zenodo.org/api` for the real record. The requests below create a draft, set
the metadata and upload the files. None of them publishes.

```bash
API=https://sandbox.zenodo.org/api
```

Create the draft once (step 2). Its ID stays the same for step 4: do not create a new draft
then, because a new draft reserves a different DOI.

```bash
curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" -H "Content-Type: application/json" -X POST "$API/deposit/depositions" -d '{}' > deposition.json
```

```bash
python3 -c "import json; d=json.load(open('deposition.json')); print(d['id'], d['links']['bucket'], d['metadata']['prereserve_doi'])"
```

Send the metadata (`ID` is the first value printed above). In step 2, use the draft package's
`zenodo_metadata.json` (the template has no owner text and the file no `_comment` key); in step 4,
send the one built with `--release` (step 3), whose `CHECKS.txt` says "release blockers: 0". Add `"publication_date": "YYYY-MM-DD"` (the
day you will publish) to its `metadata`, or set it in the form before publishing.

```bash
curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" -H "Content-Type: application/json" -X PUT "$API/deposit/depositions/ID" --data @zenodo_metadata.json
```

Upload each of the four upload files to the bucket printed above (`BUCKET`):

```bash
for f in harness-lab-*.tar.gz math-feedback-haiku_transcripts_2026-12-09.tar.gz README.md SHA256SUMS; do curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" --upload-file "$f" "BUCKET/$f"; echo; done
```

For step 4, list the draft's files, delete the draft package's snapshot archive (a file with a new name does
not replace it; `README.md` and `SHA256SUMS` are overwritten by the upload above), send the
rebuilt `zenodo_metadata.json` again with the same PUT, and upload from the rebuilt folder:

```bash
curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" "$API/deposit/depositions/ID/files"
```

```bash
curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" -X DELETE "$API/deposit/depositions/ID/files/FILE_ID"
```

The API's `license` takes one id: add the code's MIT license in the web form. Then open the
draft in the web interface, check it, and publish there when it is approved.

## Why not GitHub's Zenodo integration

That integration archives a GitHub release of the repository: it would make a GitHub release
(a public announcement), and it cannot hold the transcripts, which are not in git. Uploading the
package as above keeps the snapshot, the transcripts and their checksums in one record.
