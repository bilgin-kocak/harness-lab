# Submitting the paper to arXiv: steps for the owner

The owner approved the release on 2026-12-14. Submitting is the owner's own action, in the owner's
arXiv account; nothing here has been submitted. arXiv's rules below were read on its help pages on
2026-12-14 (sources at the end); check them again if much time has passed.

**2026-12-16:** arXiv asked for a personal endorsement, which the owner could not get, so the paper
was posted as a Zenodo preprint instead: https://doi.org/10.5281/zenodo.25274638
(`ZENODO_PREPRINT.md`). If the paper goes to arXiv later, add the arXiv id to that preprint record
as "Is identical to". Whether arXiv accepts a paper already posted on Zenodo was not checked.

## 0. Order

1. Publish the Zenodo record first (`UPLOAD_STEPS.md`, steps 2 to 5), so that the DOI the paper
   cites resolves. arXiv freezes a version's comments at announcement.
2. Then submit to arXiv (below).
3. When arXiv announces the paper, add its arXiv id to the Zenodo record's related works
   (`UPLOAD_STEPS.md`, step 6.4).

## 1. Before the form

1. **Account and endorsement.** arXiv: "arXiv requires that users be endorsed before submitting
   their first paper to arXiv or a new category." If the account has never submitted to the chosen
   category, the form asks for an endorsement; the endorsement page says how to request one.
2. **Rate limit.** "Each author may submit up to two new submissions per calendar month" (UTC).
3. **Build and check.** From the repository root, at the latest commit of the branch (paper v2.2:
   presentation fixes after the release commit; the code and records it links are those of the
   release commit `7a841b6`):

```bash
python studies/2026-11-math-feedback-haiku/paper/build.py
```

```bash
python studies/2026-11-math-feedback-haiku/release/arxiv_metadata.py
```

   The second prints the title, author, comments and an ASCII abstract to paste, and checks them
   and the PDF; it must end with "All checks passed." On 2026-12-14, before the DOI existed, its
   only problem was the missing DOI: abstract 1,906 of 1,920 characters, ASCII after replacing the
   minus signs; PDF 29 pages, 10 fonts, all embedded TrueType, no Type 3, no JavaScript.
   After paper v2.3 (2026-12-15): abstract 1,408 characters, PDF 30 pages, all checks passed.

4. **Keep the linked commit reachable.** Page 1 and the Zenodo record link the GitHub tree at
   `7a841b6`, which today only the branch `claude/bold-goldberg-ir2hpm` holds. Before submitting,
   the owner tags it (`git tag zenodo-25195432 7a841b6f2d1f1b8084ce73a16afacd91f4595742` and
   `git push origin zenodo-25195432`; a tag push from the agent's session was refused) or merges the
   branch into `main` without squashing or rebasing.
   Done on 2026-12-15: the owner pushed the annotated tag `zenodo-25195432`; it resolves to
   `7a841b6` on GitHub.

## 2. The form

| Field | Value |
|---|---|
| License | **CC BY 4.0** (Creative Commons Attribution). It matches `LICENSE.md`. arXiv: "The license chosen is irrevocable and cannot be changed" for that version. |
| Primary category | **cs.LG** (Machine Learning): "Papers on all aspects of machine learning research ... including also robustness, explanation, fairness, and methodology." The paper is an evaluation, by a registered method, of a learned model's repair loop. |
| Cross-lists | **cs.AI** (Artificial Intelligence) and **cs.LO** (Logic in Computer Science, which "Covers all aspects of logic in computer science"; the proofs are machine-checked in the Lean proof assistant). arXiv's moderators may move a paper to another category. |
| Upload | One file: `paper/build/PAPER_full.pdf` (the paper with Appendix A). It is made from Markdown with pandoc and printed by Chromium, not from TeX. arXiv's PDF page says that "a PDF file created from a TeX/LaTeX file will typically be rejected" and asks for one PDF with all fonts embedded as outline (not Type 3) fonts and no JavaScript, which `arxiv_metadata.py` checks. Its text is real text, not images (`pdftotext` reads it). |
| Title | As printed by `arxiv_metadata.py` (the paper's title, ASCII). |
| Authors | `Bilgin Kocak`. arXiv: "Generative AI language tools should not be listed as an author." |
| Abstract | As printed by `arxiv_metadata.py`: one paragraph, ASCII (arXiv's metadata fields "only accept ASCII input"), at most 1,920 characters, without the word "Abstract". |
| Comments | As printed by `arxiv_metadata.py`: pages, figures and the Zenodo DOI. |
| Report number, journal reference, DOI | Leave empty: the paper is not published elsewhere, and the DOI field is for the article's own DOI, not the data's. |
| MSC / ACM classes | Optional; leave empty. |

## 3. Responsibility for AI-assisted text

arXiv's policy asks authors to "report in their work any significant use of sophisticated tools",
including "text-to-text generative AI", and says that each author takes "full responsibility for all
its contents, irrespective of how the contents were generated". Section 10 of the paper reports
that the study was designed, coded, run and analysed, and the paper drafted, with Claude's help.
By submitting, the owner takes that responsibility for the paper as it stands.

## 4. Preview and submit

Check the preview: the PDF opens and shows the DOI on page 1 and in section 9; the abstract shows no stray
characters. Then submit. arXiv's moderation "is not peer review", and moderators "cannot give
feedback on the submission".

## Not checked here

arXiv's size limits (`help/sizes.html`) and its format requirements page
(`help/policies/format_requirements.html`) were not read; the PDF is about 0.32 MB on 2026-12-14
(`arxiv_metadata.py` prints its size). Whether moderators
accept a browser-printed PDF is for them to decide: the PDF page says only that PDFs made from TeX
are typically rejected.

## Sources (read 2026-12-14)

- https://info.arxiv.org/help/prep.html (title, authors, abstract, comments, ASCII)
- https://info.arxiv.org/help/submit_pdf.html (PDF-only submissions, fonts, JavaScript)
- https://info.arxiv.org/help/license/index.html (licenses)
- https://info.arxiv.org/help/endorsement.html (endorsement)
- https://arxiv.org/category_taxonomy (categories)
- https://info.arxiv.org/help/moderation/index.html (generative AI tools, rate limit, moderation)
