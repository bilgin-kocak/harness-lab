"""Print the arXiv metadata for the paper and check it, and the built PDF, against arXiv's rules.

    python studies/2026-11-math-feedback-haiku/release/arxiv_metadata.py

The rules checked were read on arXiv's help pages on 2026-12-14 (``ARXIV_SUBMISSION.md`` names
them): metadata fields accept ASCII only; the abstract is at most 1,920 characters and does not
contain the word "Abstract"; the comments give the number of pages and figures; a PDF must embed
all its fonts, use outline (not Type 3) fonts and contain no JavaScript.

It reads ``paper/PAPER.md`` and ``paper/build/PAPER_full.pdf`` (made by ``paper/build.py``) and
prints the title, author, abstract and comments to paste into the form. It writes nothing and
contacts no service. Exit status 1 if a check fails or the DOI is not yet filled in.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

STUDY = Path(__file__).resolve().parent.parent
PAPER = STUDY / "paper" / "PAPER.md"
PDF = STUDY / "paper" / "build" / "PAPER_full.pdf"
ABSTRACT_LIMIT = 1920

# Characters of the paper's text that arXiv's ASCII-only fields cannot take.
ASCII_MAP = {
    "−": "-",    # minus sign
    "–": "-",    # en dash
    "—": "--",   # em dash
    "‘": "'", "’": "'", "“": '"', "”": '"',
    " ": " ",
    "±": "+/-", "≤": "<=", "≥": ">=",
}


def to_ascii(text: str) -> str:
    for char, repl in ASCII_MAP.items():
        text = text.replace(char, repl)
    return text


def main() -> int:
    paper = PAPER.read_text(encoding="utf-8")
    problems: list[str] = []

    title = paper.splitlines()[0].removeprefix("# ").strip()
    author_match = re.search(r"^\*\*(.+?)\*\*", paper, re.M)
    author = author_match.group(1) if author_match else "?"
    start = paper.index("## Abstract") + len("## Abstract")
    abstract = paper[start:paper.index("\n## ", start)]
    abstract = to_ascii(" ".join(abstract.split()))
    figures = len(re.findall(r"^!\[Figure \d+\]", paper, re.M))

    for name, text in (("title", title), ("author", author), ("abstract", abstract)):
        bad = sorted({c for c in text if ord(c) > 127})
        if bad:
            problems.append(f"{name} has non-ASCII characters {bad}; add them to ASCII_MAP")
    if len(abstract) > ABSTRACT_LIMIT:
        problems.append(f"abstract has {len(abstract)} characters, over {ABSTRACT_LIMIT}")
    if re.search(r"\bAbstract\b", abstract):
        problems.append('abstract contains the word "Abstract"')
    if title.isupper():
        problems.append("title is all upper case")

    doi_match = re.search(r"https://doi\.org/(10\.5281/zenodo\.[0-9]+)", paper)
    doi = doi_match.group(1) if doi_match else None
    if doi is None:
        problems.append("the paper has no Zenodo DOI yet (run release/set_doi.py first)")

    pages = "?"
    if PDF.is_file():
        print(f"PDF: {PDF.stat().st_size:,} bytes")
    if not PDF.is_file():
        problems.append(f"no PDF at {PDF.relative_to(STUDY)}: run paper/build.py")
    else:
        if shutil.which("pdfinfo"):
            info = subprocess.run(["pdfinfo", str(PDF)], capture_output=True, text=True).stdout
            m = re.search(r"^Pages:\s+(\d+)", info, re.M)
            pages = m.group(1) if m else "?"
        else:
            problems.append("pdfinfo not found: count the PDF's pages by hand")
        if shutil.which("pdffonts"):
            rows = subprocess.run(["pdffonts", str(PDF)], capture_output=True, text=True).stdout
            # Columns: name, type, encoding, emb, sub, uni, object ID (two numbers).
            rows = rows.splitlines()[2:]
            type3 = [r.split()[0] for r in rows if "Type 3" in r]
            not_embedded = [r.split()[0] for r in rows if len(r.split()) >= 7 and r.split()[-5] != "yes"]
            if type3:
                problems.append(f"the PDF uses Type 3 fonts (arXiv asks for outline fonts): {type3}")
            if not_embedded:
                problems.append(f"fonts not embedded in the PDF: {not_embedded}")
            print(f"PDF fonts: {len(rows)}; Type 3: {len(type3)}; not embedded: {len(not_embedded)}")
        else:
            problems.append("pdffonts not found: check the PDF's fonts by hand")
        raw = PDF.read_bytes()
        if b"/JavaScript" in raw or b"/JS " in raw or b"/JS(" in raw:
            problems.append("the PDF contains JavaScript")
        if doi and shutil.which("pdftotext"):
            text = subprocess.run(["pdftotext", str(PDF), "-"], capture_output=True, text=True).stdout
            if not re.search(re.escape(doi) + r"(?![0-9])", text.replace("\n", "")):
                problems.append("the PDF does not show the DOI: rebuild it with paper/build.py")

    comments = (f"{pages} pages, {figures} figures. Pre-registered study; records, transcripts and "
                f"code: https://doi.org/{doi or '<DOI>'}")

    print("Title:    " + title)
    print("Authors:  " + author)
    print("Comments: " + comments)
    print(f"Abstract ({len(abstract)} of {ABSTRACT_LIMIT} characters, one paragraph):")
    print(abstract)
    print()
    if problems:
        print("PROBLEMS:")
        print("\n".join(f"  - {p}" for p in problems))
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
