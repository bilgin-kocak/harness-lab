"""Write the reserved Zenodo DOI and the year of publication into the release files.

Run it once, after reserving the DOI in the Zenodo draft (``UPLOAD_STEPS.md``, step 2) and before
the release commit (step 3):

    python studies/2026-11-math-feedback-haiku/release/set_doi.py 10.5281/zenodo.1234567

It replaces the placeholders ``[Owner: Zenodo DOI]`` and ``[Owner: publication year]`` in the files
of ``FILES`` (the paper's data statement, the release README and the record's citation text), then
checks that none is left. ``--year`` defaults to the current year (UTC); give the year in which the
record will be published if it differs. ``--dry-run`` shows what would change and writes nothing.
It does not commit, push or contact any service.

A DOI shown by the Zenodo *sandbox* must never be written here: the sandbox's test DOIs do not
resolve, even though its API prints the same ``10.5281`` prefix as the real Zenodo.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent

DOI_TOKEN = "[Owner: Zenodo DOI]"
YEAR_TOKEN = "[Owner: publication year]"

# Files, relative to the study folder, that carry a placeholder, and how many times each must hold
# the DOI once it is written. PAPER.md holds it twice: section 9 (the placeholder) and page 1, which
# was added by hand in paper v2.2 after the DOI was filled; a new DOI must also be edited there.
EXPECTED_DOIS = {"paper/PAPER.md": 2, "RELEASE_README.md": 2, "release/build_zenodo_package.py": 1}
FILES = tuple(EXPECTED_DOIS)
# In these, no "[Owner:" text of any kind may be left. (build_zenodo_package.py names the pattern
# in its own code, so only its two tokens are checked.)
NO_OWNER_TEXT = ("paper/PAPER.md", "RELEASE_README.md")

DOI_RE = re.compile(r"10\.5281/zenodo\.[0-9]+")


def normalize_doi(raw: str) -> str:
    doi = raw.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi.org/", "doi:", "DOI:"):
        if doi.startswith(prefix):
            doi = doi[len(prefix):]
    if doi.startswith("10.5072/"):
        sys.exit("refused: 10.5072 is the Zenodo sandbox's test prefix, not a real DOI")
    if not DOI_RE.fullmatch(doi):
        sys.exit(f"refused: {raw!r} is not a Zenodo DOI of the form 10.5281/zenodo.<number>")
    return doi


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("doi", help="the reserved DOI, e.g. 10.5281/zenodo.1234567")
    parser.add_argument("--year", type=int, default=dt.datetime.now(dt.timezone.utc).year,
                        help="year of publication of the record (default: this year, UTC)")
    parser.add_argument("--dry-run", action="store_true", help="show the changes, write nothing")
    args = parser.parse_args()

    doi = normalize_doi(args.doi)
    if not 2026 <= args.year <= 2100:
        sys.exit(f"refused: year {args.year} is not plausible for this record")

    texts = {}
    total = {DOI_TOKEN: 0, YEAR_TOKEN: 0}
    for rel in FILES:
        path = STUDY / rel
        if not path.is_file():
            sys.exit(f"missing file: {rel}")
        text = path.read_text(encoding="utf-8")
        for token in total:
            total[token] += text.count(token)
        texts[rel] = text

    # Whole DOIs, not substrings: 10.5281/zenodo.123 must not match 10.5281/zenodo.1234.
    found = {rel: set(DOI_RE.findall(t)) for rel, t in texts.items()}
    other = {rel: sorted(d - {doi}) for rel, d in found.items() if d - {doi}}
    if other:
        sys.exit(f"refused: the files already hold a different DOI {other}; nothing was written. "
                 "Check them with git diff and restore the placeholders first.")
    if total[DOI_TOKEN] == 0 and total[YEAR_TOKEN] == 0:
        wrong = {rel: DOI_RE.findall(t).count(doi) for rel, t in texts.items()
                 if DOI_RE.findall(t).count(doi) != EXPECTED_DOIS[rel]}
        if not wrong:
            print(f"nothing to do: no placeholder left, and {doi} is already in every file")
            return 0
        sys.exit(f"refused: no placeholder left, but {doi} appears {wrong} times instead of "
                 f"{EXPECTED_DOIS}. Check the files with git diff.")

    for rel, text in texts.items():
        new = text.replace(DOI_TOKEN, doi).replace(YEAR_TOKEN, str(args.year))
        n_doi, n_year = text.count(DOI_TOKEN), text.count(YEAR_TOKEN)
        if n_doi or n_year:
            print(f"{rel}: DOI x{n_doi}, year x{n_year}")
        left = [t for t in (DOI_TOKEN, YEAR_TOKEN) if t in new]
        if rel in NO_OWNER_TEXT:
            left += sorted({m.group(0) for m in re.finditer(r"\[owner:[^\]]*\]", new, re.I)})
        if left:
            sys.exit(f"refused: {rel} would still hold {left}; nothing was written")
        texts[rel] = new

    # Every file must end up with the DOI as often as expected, also when a placeholder was edited
    # away by hand.
    wrong = {rel: DOI_RE.findall(t).count(doi) for rel, t in texts.items()
             if DOI_RE.findall(t).count(doi) != EXPECTED_DOIS[rel]}
    if wrong:
        sys.exit(f"refused: {doi} would appear {wrong} times instead of {EXPECTED_DOIS}; "
                 "nothing was written. Check the files with git diff.")

    if args.dry_run:
        print("dry run: nothing written")
        return 0
    for rel, text in texts.items():
        (STUDY / rel).write_text(text, encoding="utf-8")
    what = f"DOI {doi} and year {args.year}" if total[DOI_TOKEN] else f"year {args.year} (the DOI was there)"
    print(f"wrote {what}; no placeholder left. Next: UPLOAD_STEPS.md, step 3.2.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
