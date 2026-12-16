# Posting the paper as a preprint on Zenodo

Use this if arXiv is not available (no endorser). It gives the paper its own DOI at once, with
no endorsement or screening. The data record (https://doi.org/10.5281/zenodo.25195432) stays as
it is; the two records are linked both ways. Uploading and publishing are the owner's actions.
Values as of paper v2.3 (commit 229b64e); written 2026-12-15.

**Status (2026-12-16): published** by the owner as https://doi.org/10.5281/zenodo.25274638
(concept DOI 10.5281/zenodo.25274637). Checked from here: one file,
`Kocak_2026_feedback_or_just_another_try.pdf`, 325,480 bytes, md5 2c9b76bbdb97f7823b67001c0387ef62
(the same bytes as the v2.3 build); resource type Preprint; the title, creator with ORCID, date,
version, language, CC BY 4.0 and copyright, the 10 keywords, the two related works and both
description paragraphs as below. Step 2.1 done on 2026-12-16: the data record now has "Is
supplement to" 10.5281/zenodo.25274638 (Preprint).

## 1. New upload (zenodo.org → New upload)

| Field | Value |
|---|---|
| Files | `paper/build/PAPER_full.pdf`, renamed to `Kocak_2026_feedback_or_just_another_try.pdf` (one file) |
| Digital Object Identifier | "No" (let Zenodo assign one); "Get a DOI now!" is not needed, the PDF does not print its own DOI |
| Resource type | Publication → Preprint |
| Title | Feedback or just another try? A pre-registered test of Lean's error report against fresh tries, with Claude Haiku 5.5 on miniF2F |
| Publication date | the day you publish |
| Creators | Koçak, Bilgin, ORCID 0000-0002-8240-5604, no affiliation (as on the data record) |
| Description | the abstract below, then the line under it |
| License | Creative Commons Attribution 4.0 International |
| Copyright | Copyright (C) 2026 Bilgin Kocak |
| Keywords | automated theorem proving; Lean 4; miniF2F; large language models; proof repair; placebo control; evaluation; feedback; pre-registration; Claude Haiku 5.5 |
| Language | English |
| Version | 1 |
| Related works | "Is supplemented by", `10.5281/zenodo.25195432`, scheme DOI, resource type Dataset; and "Is supplemented by", `https://github.com/bilgin-kocak/harness-lab/tree/zenodo-25195432`, scheme URL, resource type Software |
| Funding, communities | leave empty |

Description, paragraph 1 (the paper's abstract):

> In a pre-registered study, a loop showing Claude Haiku 5.5 its failed Lean 4 proofs with Lean's error report (F) verified 93.43% of attempts on 204 miniF2F problems, against 92.06% for fresh tries at the same four-call cap (R4): +1.4 points (90% CI +0.20 to +2.65; sign-flip p = 0.093). The registered rule reads this as no difference of 3 points or more in the overall verified rate. As R4 left only 7.9% unverified, that margin is wide; the reading does not show that feedback never helps. With a placebo (P) like F but with Lean's report replaced by a fixed sentence, F − P (+1.4, Holm p = 0.125) and P − R4 (0.0) read the same way, so nothing is attributed to Lean's report. Over one call (83.82%), fresh tries gave +8.2 of F's +9.6 points (descriptive). Arms ran five times per problem, interleaved (4,080 attempts); the 90% CI excludes our exploratory pilot's +5.8 points for F − R4. Out-of-memory events ended 19 final checks, 17 on one problem no arm proved, and the run resumed under a deviation committed mid-run. Every registered reading stands, but F − R4 is close to the line: in exploratory analyses it would read "difference (positive)" if two of F's memory-ended checks had passed (one passes when re-checked; one very likely could not pass in 300 s), and it reads "inconclusive" on the 53% of (problem, repetition) pairs in which no cell started while a cell of that one problem was running.

Description, paragraph 2:

> Records, transcripts and code: https://doi.org/10.5281/zenodo.25195432. This study was designed,
> run and analysed, and the paper drafted, with the help of Claude, a model by Anthropic; the model
> under test is also Anthropic's (Section 10 of the paper).

## 2. After publishing

1. Open the data record (10.5281/zenodo.25195432) → Edit → Related works → add "Is supplement
   to", the preprint's DOI, scheme DOI, resource type Publication / Preprint → Publish. This
   edits metadata only; the files and the DOI stay.
2. Send the preprint's DOI to the session so the run log records it and both links are checked.

## 3. If arXiv becomes possible later

Zenodo's policy: "Content found to already have an external DOI will have the Zenodo DOI
invalidated and the record updated to indicate the original external DOI" (about.zenodo.org/policies,
read 2026-12-15). That concerns depositing work that already has a DOI elsewhere; posting on Zenodo
first and on arXiv later is the other order. If the paper later goes to arXiv, add the arXiv id to
the preprint record as "Is identical to". Whether arXiv accepts a paper already posted on Zenodo was
not checked.
