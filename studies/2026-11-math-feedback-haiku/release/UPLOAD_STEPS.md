# Putting the study on Zenodo: steps for the owner

Nothing here has been uploaded. `build_zenodo_package.py` only builds files on this machine. A
Zenodo record, once published, is public and permanent, and it makes the transcripts public for
the first time. So every step that sends something to Zenodo is the owner's.

## 0. Before anything goes to Zenodo (owner decisions)

1. **Approve the claims.** The record's description (`zenodo_metadata.json`, `description`)
   states the result. It repeats the paper's abstract in short form and must change if the paper
   does.
2. **Creators.** Name, affiliation and ORCID iD for each author. The order is the citation order.
3. **License** for the records, transcripts and reports (`RELEASE_README.md`, section 9). Zenodo
   takes one license per record. The code in the snapshot keeps its MIT `LICENSE` file whatever
   the record's license is; say so in the description if the two differ.
4. **Relabel "not for circulation"** in `paper/PAPER.md`, `RESULTS.md` and `paper/build.py`
   once the text is approved, because the snapshot will carry those files.
5. **Timing.** Publish the record before, or together with, the paper, so that the paper can
   cite its DOI. A reserved DOI (step 2 below) lets the paper cite it before publication.

## 1. Rehearse on the Zenodo sandbox (optional, recommended)

https://sandbox.zenodo.org is a separate copy of Zenodo for tests: its own account, its own
tokens, DOIs that do not resolve, records that can be thrown away. Do steps 2 to 5 there first,
and check the record page (title, creators, description, files, related links) before doing them
on zenodo.org.

## 2. Create a draft and reserve the DOI (web interface)

1. On https://zenodo.org, log in, then choose **New upload**.
2. **Files:** upload the four files of the package: `harness-lab-<commit>.tar.gz`,
   `math-feedback-haiku_transcripts_2026-12-09.tar.gz`, `README.md` and `SHA256SUMS`. Do not
   upload `zenodo_metadata.json`, `UPLOAD_STEPS.md` or `CHECKS.txt`.
3. **Digital Object Identifier:** answer that you do not have one yet, then **Get a DOI now!**
   (reserves it). Copy it.
4. **Basic information**, from `zenodo_metadata.json`: resource type *Dataset*, title, creators,
   description, license, keywords, version, language *English*.
5. **Related works**, from `related_identifiers` (the GitHub commit, the Software Heritage
   revision, miniF2F-lean4, the miniF2F paper).
6. **Save draft.** Do not press **Publish**.

## 3. Put the DOI into the repository, then rebuild the package

1. Fill the `[Owner: DOI/URL]` placeholders: `paper/PAPER.md` section 9 and
   `RELEASE_README.md` section 2.1 (and `CITATION.cff` if the record should be cited there).
2. Commit and push. This commit is the release commit. Push the registration tag if it is still
   only local (`provenance/README.md`).
3. Rebuild the package at that commit, into a new empty folder:

```bash
python3 studies/2026-11-math-feedback-haiku/release/build_zenodo_package.py --commit <release commit> --version 1.0 --transcripts <path to math-feedback-haiku_transcripts_2026-12-09.tar.gz> --out <new empty folder> --verify
```

4. Read `CHECKS.txt` in that folder: the registration hash matches, the manifest has 0
   mismatches, the analysis recomputed from the snapshot is byte-identical, and the scan found
   no keys. Stop if any of these fails.

## 4. Replace the draft's files and metadata

In the draft: delete the four rehearsal files, upload the four rebuilt ones, and update the
version and the GitHub link (`related_identifiers`) to the release commit.

## 5. Publish (irreversible)

Press **Publish** only after the owner has approved the text. After that the files of this
version cannot be changed or removed by you: a fix means a new version with a new DOI, and the
old version stays public. The metadata (description, related works) can still be edited.

## 6. After publishing

1. Check that `https://doi.org/<DOI>` opens the record and that the files download.
2. Download the files from the record and run `sha256sum -c SHA256SUMS` on them.
3. When the paper has an arXiv id, edit the record's metadata: add a related work with relation
   *Is supplement to*, type *Preprint*, and the arXiv id. This changes the metadata only, not the
   files.

## Alternative: the deposit API instead of the web interface

The same steps can be done with Zenodo's REST API. Make a personal access token (account
settings, *Applications*) with the scopes `deposit:write` and `deposit:actions`, and keep it in
an environment variable, never in a file in the repository and never in the shell history:

```bash
read -rs ZENODO_TOKEN && export ZENODO_TOKEN
```

Use `https://sandbox.zenodo.org/api` with a sandbox token to rehearse, and
`https://zenodo.org/api` for the real record. The requests below create a draft, add the
metadata and upload the files. None of them publishes.

```bash
API=https://sandbox.zenodo.org/api
```

```bash
curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" -H "Content-Type: application/json" -X POST "$API/deposit/depositions" -d '{}' > deposition.json
```

```bash
python3 -c "import json; d=json.load(open('deposition.json')); print(d['id'], d['links']['bucket'], d['metadata']['prereserve_doi'])"
```

Remove the `_comment` key from `zenodo_metadata.json` and replace every `OWNER:` value first;
then send it (`ID` is the first number printed above):

```bash
curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" -H "Content-Type: application/json" -X PUT "$API/deposit/depositions/ID" --data @zenodo_metadata.json
```

Upload each of the four files to the bucket printed above (`BUCKET`):

```bash
for f in harness-lab-*.tar.gz math-feedback-haiku_transcripts_2026-12-09.tar.gz README.md SHA256SUMS; do curl -sS -H "Authorization: Bearer $ZENODO_TOKEN" --upload-file "$f" "BUCKET/$f"; echo; done
```

Then open the draft in the web interface, check it, and publish there when it is approved. The
API's publish action (`POST .../actions/publish`) does the same and is just as irreversible.

## Why not GitHub's Zenodo integration

That integration archives a GitHub release of the repository: it would make a GitHub release
(a public announcement), and it cannot hold the transcripts, which are not in git. Uploading the
package as above keeps the snapshot, the transcripts and their checksums in one record.
