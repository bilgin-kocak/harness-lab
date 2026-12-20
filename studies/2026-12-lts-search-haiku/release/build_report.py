"""Render the study's short report (``REPORT.md``) to PDF with pandoc and Playwright's Chromium.

Usage (repository root)::

    python studies/2026-12-lts-search-haiku/release/build_report.py OUT.pdf [--commit COMMIT]

It reads ``REPORT.md`` at the commit (default HEAD) from git, so the PDF matches a committed text,
and prints the commit in the footer of every page. ``build_zenodo_package.py`` calls ``render``.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY_REL = "studies/2026-12-lts-search-haiku"

STYLE = """<style>
body{max-width:60em;font-size:15px;line-height:1.45}
table{font-size:13px;border-collapse:collapse}
th,td{padding:3px 6px;vertical-align:top}
code{font-size:90%}
@media print{
  body{max-width:none;margin:0;padding:0;font-family:'Liberation Serif','DejaVu Serif',serif;
       font-size:10.5pt;line-height:1.35;color:#000}
  h1{font-size:16pt;line-height:1.2;margin:0 0 .6em}
  h2{font-size:12.5pt;margin:1.1em 0 .4em;break-after:avoid}
  h3,h4{font-size:11pt;margin:.9em 0 .3em;break-after:avoid}
  p,li{orphans:3;widows:3}
  p{margin:.45em 0}
  table{font-size:8.8pt;margin:.6em 0;break-inside:avoid}
  tr{break-inside:avoid}
  p:has(+ table){break-after:avoid}
  th,td{padding:2px 4px;border-bottom:.5px solid #bbb}
  code{font-family:'DejaVu Sans Mono',monospace;font-size:8.6pt}
  table code{font-size:7.6pt}
  pre{white-space:pre-wrap;word-break:break-word;font-size:8pt;background:#f6f6f6;padding:6px}
  blockquote{margin:.5em 0;padding:.3em .8em;border-left:3px solid #999;color:#333}
  a{color:#000;text-decoration:none}
}
</style>
"""

PRINT_JS = """const { chromium } = require('playwright');
const path = require('path');
const footer = process.argv[2];
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + path.resolve('REPORT.html'), { waitUntil: 'load' });
  await page.emulateMedia({ media: 'print' });
  await page.pdf({
    path: 'REPORT.pdf', format: 'A4', printBackground: true,
    margin: { top: '18mm', bottom: '18mm', left: '18mm', right: '18mm' },
    displayHeaderFooter: true,
    headerTemplate: '<div></div>',
    footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#555;font-family:serif">' +
      footer + ' · page <span class="pageNumber"></span> of <span class="totalPages"></span></div>',
  });
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def render(markdown: str, pdf: Path, commit: str) -> None:
    pandoc, node = shutil.which("pandoc"), shutil.which("node")
    if not pandoc or not node:
        raise SystemExit("REPORT.pdf needs pandoc and node with Playwright (or pass --no-pdf)")
    match = re.search(r"^# (.+)$", markdown, re.M)
    title = match.group(1).strip() if match else "Report"
    footer = f"Rendered from REPORT.md at commit {commit[:12]}"
    with tempfile.TemporaryDirectory(prefix="report-") as tmp:
        work = Path(tmp)
        (work / "REPORT.md").write_text(markdown, encoding="utf-8")
        (work / "style.html").write_text(STYLE, encoding="utf-8")
        (work / "print_pdf.js").write_text(PRINT_JS, encoding="utf-8")
        subprocess.run(
            [pandoc, "REPORT.md", "-f", "gfm-tex_math_dollars", "-t", "html5", "--standalone",
             "--include-in-header", "style.html", "--metadata", f"pagetitle={title}", "-o", "REPORT.html"],
            cwd=work, check=True,
        )
        done = subprocess.run([node, "print_pdf.js", footer], cwd=work, capture_output=True, text=True)
        if done.returncode != 0:
            err = done.stderr.strip().splitlines()
            first = next((line for line in err if "Error" in line), err[0] if err else "no message")
            raise SystemExit(f"printing REPORT.pdf failed: {first}")
        shutil.copyfile(work / "REPORT.pdf", pdf)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--commit", default="HEAD")
    args = ap.parse_args()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE, check=True,
                         capture_output=True, text=True).stdout.strip()
    commit = subprocess.run(["git", "rev-parse", "--verify", f"{args.commit}^{{commit}}"], cwd=top,
                            check=True, capture_output=True, text=True).stdout.strip()
    text = subprocess.run(["git", "show", f"{commit}:{STUDY_REL}/REPORT.md"], cwd=top, check=True,
                          capture_output=True).stdout.decode("utf-8")
    render(text, args.out.resolve(), commit)
    print(f"wrote {args.out} from REPORT.md at {commit[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
