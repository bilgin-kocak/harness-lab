#!/usr/bin/env python3
"""Build the files for the study's Zenodo record, locally. Nothing is uploaded.

Usage (from anywhere inside the repository):

    python3 studies/2026-11-math-feedback-haiku/release/build_zenodo_package.py \
        --transcripts PATH/math-feedback-haiku_transcripts_2026-12-09.tar.gz \
        --out NEW_EMPTY_FOLDER_OUTSIDE_THE_REPOSITORY \
        [--commit COMMIT] [--version VERSION] [--verify] [--release]

It writes into --out:

- ``harness-lab-<short commit>.tar.gz``: ``git archive`` of the repository at --commit (default
  HEAD), under the prefix ``harness-lab-<short commit>/``. Only committed files; no git history.
- the transcripts archive, copied after its SHA-256 is checked against the value recorded in
  ``RELEASE_README.md`` (git ignores the transcripts, so they are not in the snapshot);
- ``README.md`` for the record: the files, their sizes and SHA-256, how to verify them, how to
  recompute the registered analysis, and the miniF2F license notice;
- ``SHA256SUMS`` for the files to upload;
- outside the upload set: ``zenodo_metadata.json`` (filled from ``zenodo_metadata.template.json``,
  ready for the deposit API), ``UPLOAD_STEPS.md`` and ``CHECKS.txt``.

``CHECKS.txt`` lists the release blockers: the owner placeholders and draft labels it finds in
the files named in ``BLOCKER_FILES`` and in the record's own text (``LICENSE_NOTE``,
``CITATION_NOTE`` and the metadata template). With --release the script checks them first and
writes nothing if there are any. Other files (``REGISTRATION.md``, which is frozen, ``RUNLOG.md``,
``paper/OUTLINE.md``, ``paper/drafts/``, the pilot's ``REPORT.md``) are not checked; they keep their
labels as records.

With --verify it also extracts both archives into a temporary folder, scans them for key-like
strings, emails and session links, checks the transcripts' ``MANIFEST.sha256``, checks that the
snapshot's ``analysis.json`` is the registered output, and runs the registered analysis from the
extracted snapshot alone and compares its output with that file byte for byte.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY_REL = "studies/2026-11-math-feedback-haiku"
TRANSCRIPTS_NAME = "math-feedback-haiku_transcripts_2026-12-09.tar.gz"
TRANSCRIPTS_SHA256 = "88a87fe4015a2b6ff1c23038fccb41b53684ff44bb01f78c242c0a85e42a0beb"
REGISTRATION_SHA256 = "6a9a3ed682b77ad4861ec2c453e2ff044c022b6de6802508d157a058cbd754b0"
ANALYSIS_SHA256 = "cab6a8170487696bc2ba000bf4573fa083e5150d27b860e8941f88190c83e0af"

# LICENSE_NOTE states the owner's choice of 2026-12-14. CITATION_NOTE's DOI and year are filled by
# release/set_doi.py before the release commit (UPLOAD_STEPS.md, step 3). Both go into the record's
# README.md.
LICENSE_NOTE = (
    "The code (the `*.py` and `*.sh` files and `src/`) is under the MIT license (`LICENSE` at the\n"
    "repository's root), except the bundled htmx library (Zero-Clause BSD,\n"
    "`src/harnesslab/web/static/htmx.LICENSE`). Everything else of this study, including the\n"
    "records, the transcripts archive, the reports and the paper's text, is under Creative Commons\n"
    "Attribution 4.0 International (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/), except\n"
    "the saved API responses in `provenance/` and material by others. The rest of the snapshot keeps\n"
    "the repository's MIT `LICENSE`. `LICENSE.md` in the study folder gives the details."
)
CITATION_NOTE = (
    "Kocak, Bilgin ([Owner: publication year]). Feedback or just another try? Records, transcripts\n"
    "and code of a pre-registered test of Lean's error report against fresh tries (Claude Haiku 5.5,\n"
    "miniF2F) [Data set]. Zenodo. https://doi.org/[Owner: Zenodo DOI]\n"
    "\n"
    "The paper's sources are in the snapshot's `paper/` folder; its citation is added to this record\n"
    "as a related work once the paper has an identifier."
)

# Texts of the commit that must not go out as they are (UPLOAD_STEPS.md, step 3).
BLOCKER_FILES = ("RELEASE_README.md", "paper/PAPER.md", "RESULTS.md", "paper/build.py")
BLOCKER_PATTERNS = {
    "owner placeholder": re.compile(r"\[owner:|owner to (?:fill in|choose)", re.I),
    "not for circulation": re.compile(r"not\s+for\s+circulation", re.I),
    "draft status line": re.compile(r"status:\s*(?:\*\*)?\s*draft|^\*\*Draft\.", re.I | re.M),
    "transcripts said to be unpublished": re.compile(
        r"not\s+(?:uploaded|public)\s+anywhere|nothing\s+has\s+been\s+uploaded", re.I
    ),
}

KEY_PATTERNS = {
    "sk-ant-": re.compile(rb"sk-ant-[A-Za-z0-9_-]{8,}"),
    "sk- token": re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9]{20,}"),
    "ghp_": re.compile(rb"ghp_[A-Za-z0-9]{20,}"),
    "github_pat_": re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    "Bearer token": re.compile(rb"Bearer\s+[A-Za-z0-9._-]{20,}"),
    "api_key=": re.compile(rb"api_key\s*=\s*['\"]?[A-Za-z0-9_-]{16,}"),
}
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SESSION_LINK = re.compile(rb"claude\.ai/code/session_[A-Za-z0-9]+")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def git_show(top: Path, commit: str, rel: str) -> bytes:
    return subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=top, check=True, capture_output=True).stdout


def human(n: int) -> str:
    return f"{n:,} bytes ({n / 1e6:.1f} MB)"


def minif2f_notice(release_readme: str) -> str:
    """The MIT notice of miniF2F-lean4, from RELEASE_README.md appendix A of the same commit."""
    m = re.search(r"^## Appendix A\..*?^```text\n(.*?)^```", release_readme, re.S | re.M)
    if not m or "MIT License" not in m.group(1):
        raise SystemExit("RELEASE_README.md at this commit has no appendix A with the miniF2F MIT notice")
    return m.group(1).rstrip("\n")


def readme_text(commit: str, short: str, version: str, files: list[tuple[str, int, str]], notice: str) -> str:
    repo_dir = f"harness-lab-{short}"
    rows = "\n".join(f"| `{name}` | {size:,} | `{digest}` |" for name, size, digest in files)
    return f"""# Feedback or just another try? Data and code of a pre-registered study

Claude Haiku 5.5 on 204 miniF2F problems in Lean 4: Lean's error report against fresh tries.
Record version {version}, built from commit `{commit}` of
https://github.com/bilgin-kocak/harness-lab.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
{rows}

- **`{repo_dir}.tar.gz`**: the repository at commit `{short}` (committed files only, no git
  history). The study is `{repo_dir}/{STUDY_REL}/`: the registration (`REGISTRATION.md`), the
  deviation (`DEVIATIONS.md`), one record per attempt (`attempts.jsonl.gz` in `smoke/`, in `dev/`
  for the setup check, and in `held_out/`; `held_out_snapshot/attempts.jsonl.gz` is a partial copy
  of the held-out records saved before the run ended, not a separate phase), the registered
  analysis (`analyze.py`) and its output (`analysis.json`), the reports, the paper's sources
  (`paper/`), the authors' saved copies of GitHub's records of when the registration was pushed
  (`provenance/`) and a detailed guide to all of it (`RELEASE_README.md`). The harness code the
  analysis uses is in `{repo_dir}/src/harnesslab/`.
- **`{TRANSCRIPTS_NAME}`**: the transcript of every model call that returned in the smoke test
  and the held-out run, and Lean's output for each final check that ran Lean
  (`held_out/artifacts/`, `smoke/artifacts/`). A call still running when the out-of-memory kill
  stopped the run would have no transcript (`RELEASE_README.md`, section 11). Git ignores these
  files, so they are not in the snapshot. `MANIFEST.sha256` inside lists the SHA-256 of each of
  its other files.

## Verify the files

```bash
sha256sum -c SHA256SUMS
```

```bash
mkdir transcripts && tar -xzf {TRANSCRIPTS_NAME} -C transcripts
```

```bash
(cd transcripts && sha256sum -c --quiet MANIFEST.sha256 && echo "all files match")
```

## Recompute the registered analysis

It needs Python 3.12 or later with `pydantic` 2.7 or later; no transcripts, no Lean, no network
and no API key. In a virtual environment, for example:

```bash
python3 -m venv .venv && .venv/bin/python -m pip install 'pydantic>=2.7'
```

```bash
tar -xzf {repo_dir}.tar.gz
```

```bash
.venv/bin/python {repo_dir}/{STUDY_REL}/analyze.py --out analysis_recomputed.json
```

```bash
cmp analysis_recomputed.json {repo_dir}/{STUDY_REL}/analysis.json && echo identical
```

It takes one to two minutes and prints nothing for about a minute partway through. Always pass
`--out`: without it the script overwrites the study's `analysis.json`. The registered output
`analysis.json` has SHA-256 `{ANALYSIS_SHA256}`, and the registration `REGISTRATION.md`
`{REGISTRATION_SHA256}`.

## What the records are, and what they are not

Model sampling cannot be seeded, so a new run gives different replies. The records and
transcripts, not a rerun, are the reproducible object. `RELEASE_README.md` in the study folder
explains how records map to arms, the 4 attempts interrupted by an out-of-memory kill (their
transcripts begin with the interrupted attempts' calls, 8 in all, which have no record), why the
transcripts hold no thinking text, and what the privacy scan left in.

## License

{LICENSE_NOTE}

The miniF2F problem statements in both archives (the first request of every transcript, each
`verify/candidate.lean`, and some recorded proofs) come from `yangky11/miniF2F-lean4` at commit
`5746b7d6c47855ce1294bed87329618ff7f1bc31` and keep its license:

```text
{notice}
```

## Citation

{CITATION_NOTE}
"""


def fill_template(template: str, values: dict[str, str]) -> dict:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    left = re.findall(r"\{\{[a-z_]+\}\}", template)
    if left:
        raise SystemExit(f"unfilled template fields: {left}")
    data = json.loads(template)
    data.pop("_comment", None)  # the template's note to the owner; the API rejects unknown keys
    return data


def release_blockers(top: Path, commit: str, generated: dict[str, str]) -> list[str]:
    found: list[str] = []
    for rel in BLOCKER_FILES:
        text = git_show(top, commit, f"{STUDY_REL}/{rel}").decode("utf-8")
        for label, pattern in BLOCKER_PATTERNS.items():
            lines = sorted({text.count("\n", 0, m.start()) + 1 for m in pattern.finditer(text)})
            if lines:
                found.append(f"{STUDY_REL}/{rel}: {label}, line(s) {lines}")
    for name, text in generated.items():
        n = text.count("OWNER:") + len(re.findall(r"\[owner:", text, re.I))
        if n:
            found.append(f"{name}: {n} owner placeholder(s) left")
    return found


def scan(root: Path) -> dict[str, object]:
    counts: dict[str, int] = {name: 0 for name in KEY_PATTERNS}
    key_files: set[str] = set()
    emails: dict[str, int] = {}
    session_files: list[str] = []
    files = 0
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        files += 1
        data = path.read_bytes()
        if path.suffix == ".gz":
            try:
                data = gzip.decompress(data)
            except OSError:
                pass
        for name, pattern in KEY_PATTERNS.items():
            found = len(pattern.findall(data))
            counts[name] += found
            if found:
                key_files.add(str(path.relative_to(root)))
        for m in EMAIL.findall(data):
            domain = m.split(b"@", 1)[1].decode("ascii", "replace").lower()
            emails[domain] = emails.get(domain, 0) + 1
        if SESSION_LINK.search(data):
            session_files.append(str(path.relative_to(root)))
    outside_tests = sorted(f for f in key_files if "tests" not in Path(f).parts[:2])
    return {
        "files": files,
        "key_patterns": counts,
        "key_pattern_files": sorted(key_files),
        "key_pattern_files_outside_tests": outside_tests,
        "email_domains": emails,
        "session_link_files": session_files,
    }


def verify(repo_archive: Path, transcripts: Path, short: str) -> list[str]:
    lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zenodo-verify-") as tmp:
        tmp_path = Path(tmp)
        with tarfile.open(repo_archive) as tar:
            tar.extractall(tmp_path / "repo", filter="data")
        with tarfile.open(transcripts) as tar:
            tar.extractall(tmp_path / "transcripts", filter="data")
        root = tmp_path / "repo" / f"harness-lab-{short}"
        study = root / STUDY_REL

        # scan first, so that nothing the checks below write is counted
        for label, path in (("snapshot", tmp_path / "repo"), ("transcripts", tmp_path / "transcripts")):
            result = scan(path)
            lines.append(f"scan of the {label} ({result['files']} files, .gz decompressed): {json.dumps(result)}")

        reg = sha256(study / "REGISTRATION.md")
        lines.append(f"REGISTRATION.md SHA-256 {reg}: {'matches' if reg == REGISTRATION_SHA256 else 'DIFFERS'}")
        registered = sha256(study / "analysis.json")
        lines.append(
            f"snapshot analysis.json SHA-256 {registered}: "
            f"{'matches the registered output' if registered == ANALYSIS_SHA256 else 'DIFFERS from the registered output'}"
        )

        manifest = tmp_path / "transcripts" / "MANIFEST.sha256"
        listed: set[str] = set()
        bad = 0
        for line in manifest.read_text().splitlines():
            digest, name = line.split(None, 1)
            name = name.lstrip("*")
            listed.add(name)
            target = tmp_path / "transcripts" / name
            if not target.is_file() or sha256(target) != digest:
                bad += 1
        present = {
            str(p.relative_to(tmp_path / "transcripts"))
            for p in (tmp_path / "transcripts").rglob("*")
            if p.is_file() and p != manifest
        }
        lines.append(
            f"transcripts MANIFEST.sha256: {len(listed)} files listed, {bad} missing or mismatched, "
            f"{len(present - listed)} files in the archive not listed"
        )

        recomputed = tmp_path / "analysis_recomputed.json"
        run = subprocess.run(
            [sys.executable, "-B", str(study / "analyze.py"), "--out", str(recomputed)],
            cwd=tmp_path, capture_output=True, text=True,
        )
        if run.returncode != 0:
            lines.append(f"analyze.py FAILED (exit {run.returncode}): {run.stderr[-2000:]}")
        else:
            same = recomputed.read_bytes() == (study / "analysis.json").read_bytes()
            lines.append(
                f"analyze.py from the snapshot alone: output {'byte-identical to' if same else 'DIFFERS from'} "
                f"the snapshot's analysis.json (SHA-256 {sha256(recomputed)})"
            )
            expected = (study / "analysis_stdout.txt").read_text().splitlines()
            got = run.stdout.splitlines()
            differing = [i + 1 for i, (a, b) in enumerate(zip(expected, got)) if a != b]
            lines.append(
                f"printed summary: {len(got)} lines against {len(expected)} in analysis_stdout.txt; "
                f"lines that differ: {differing} (the last line names the output path)"
            )
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--transcripts", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--commit", default="HEAD")
    ap.add_argument("--version", default="draft")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--release", action="store_true", help="stop if any release blocker is left")
    args = ap.parse_args()

    top = Path(git("rev-parse", "--show-toplevel", cwd=HERE)).resolve()
    out = args.out.resolve()
    worktrees = [
        Path(line[len("worktree "):]).resolve()
        for line in git("worktree", "list", "--porcelain", cwd=top).splitlines()
        if line.startswith("worktree ")
    ]
    inside = next((w for w in [top, *worktrees] if out.is_relative_to(w)), None)
    if inside is not None:
        raise SystemExit(
            f"--out must be outside every working tree of the repository ({inside}), "
            "so the transcripts cannot be committed"
        )
    commit = git("rev-parse", "--verify", f"{args.commit}^{{commit}}", cwd=top)
    short = commit[:7]
    if hashlib.sha256(git_show(top, commit, f"{STUDY_REL}/REGISTRATION.md")).hexdigest() != REGISTRATION_SHA256:
        raise SystemExit(f"REGISTRATION.md at {short} does not have the registered SHA-256")
    if hashlib.sha256(git_show(top, commit, f"{STUDY_REL}/analysis.json")).hexdigest() != ANALYSIS_SHA256:
        raise SystemExit(f"analysis.json at {short} is not the registered output")
    if sha256(args.transcripts) != TRANSCRIPTS_SHA256:
        raise SystemExit(f"{args.transcripts} does not have the recorded SHA-256 {TRANSCRIPTS_SHA256}")
    notice = minif2f_notice(git_show(top, commit, f"{STUDY_REL}/RELEASE_README.md").decode("utf-8"))
    template = (HERE / "zenodo_metadata.template.json").read_text(encoding="utf-8")
    template_body = json.dumps(json.loads(template)["metadata"], ensure_ascii=False)
    blockers = release_blockers(
        top, commit,
        {"LICENSE_NOTE and CITATION_NOTE": LICENSE_NOTE + CITATION_NOTE, "zenodo_metadata.template.json": template_body},
    )
    if args.release and blockers:
        print("\n".join(f"  - {b}" for b in blockers), file=sys.stderr)
        print(f"--release: {len(blockers)} release blocker(s) left; nothing written", file=sys.stderr)
        return 1

    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)

    repo_archive = out / f"harness-lab-{short}.tar.gz"
    subprocess.run(
        ["git", "archive", "--format=tar.gz", f"--prefix=harness-lab-{short}/", "-o", str(repo_archive), commit],
        cwd=top, check=True,
    )
    transcripts = out / TRANSCRIPTS_NAME
    shutil.copyfile(args.transcripts, transcripts)

    archives = [(p.name, p.stat().st_size, sha256(p)) for p in (repo_archive, transcripts)]
    readme = readme_text(commit, short, args.version, archives, notice)
    (out / "README.md").write_text(readme, encoding="utf-8")

    upload = [repo_archive.name, transcripts.name, "README.md"]
    (out / "SHA256SUMS").write_text("".join(f"{sha256(out / name)}  {name}\n" for name in upload), encoding="utf-8")
    upload.append("SHA256SUMS")

    metadata = fill_template(
        template,
        {"commit": commit, "repo_archive": repo_archive.name, "transcripts_archive": TRANSCRIPTS_NAME,
         "version": args.version},
    )
    metadata_text = json.dumps(metadata, indent=2, ensure_ascii=False) + "\n"
    (out / "zenodo_metadata.json").write_text(metadata_text, encoding="utf-8")
    shutil.copyfile(HERE / "UPLOAD_STEPS.md", out / "UPLOAD_STEPS.md")

    summary = [f"commit {commit}", f"version {args.version}"]
    summary += [f"upload: {name}  {human((out / name).stat().st_size)}  sha256 {sha256(out / name)}" for name in upload]
    summary.append(f"release blockers: {len(blockers)}")
    summary += [f"  - {b}" for b in blockers]
    if args.verify:
        summary += verify(repo_archive, transcripts, short)
    (out / "CHECKS.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
