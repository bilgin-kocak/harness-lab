#!/usr/bin/env python3
"""Build the files for the study's Zenodo record, locally. Nothing is uploaded.

Usage (from anywhere inside the repository):

    python3 studies/2026-11-math-feedback-haiku/release/build_zenodo_package.py \
        --transcripts PATH/math-feedback-haiku_transcripts_2026-12-09.tar.gz \
        --out NEW_EMPTY_FOLDER [--commit COMMIT] [--version VERSION] [--verify]

It writes into --out:

- ``harness-lab-<short commit>.tar.gz``: ``git archive`` of the repository at --commit (default
  HEAD), under the prefix ``harness-lab-<short commit>/``. Only committed files; no git history.
- the transcripts archive, copied after its SHA-256 is checked against the value recorded in
  ``RELEASE_README.md`` (git ignores the transcripts, so they are not in the snapshot);
- ``README.md`` for the record: the files, their sizes and SHA-256, how to verify them and how to
  recompute the registered analysis;
- ``SHA256SUMS`` for the files to upload;
- outside the upload set: ``zenodo_metadata.json`` (filled from ``zenodo_metadata.template.json``)
  and ``UPLOAD_STEPS.md``.

With --verify it also extracts both archives into a temporary folder, checks the transcripts'
``MANIFEST.sha256``, runs the registered analysis from the extracted snapshot alone and compares
its output with the snapshot's ``analysis.json`` byte for byte, scans the snapshot and the
transcripts for key-like strings, and writes ``CHECKS.txt`` (not for upload).
"""

from __future__ import annotations

import argparse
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
STUDY = HERE.parent
STUDY_REL = "studies/2026-11-math-feedback-haiku"
TRANSCRIPTS_NAME = "math-feedback-haiku_transcripts_2026-12-09.tar.gz"
TRANSCRIPTS_SHA256 = "88a87fe4015a2b6ff1c23038fccb41b53684ff44bb01f78c242c0a85e42a0beb"
REGISTRATION_SHA256 = "6a9a3ed682b77ad4861ec2c453e2ff044c022b6de6802508d157a058cbd754b0"
UPLOAD_FILES_ORDER = ("README.md", "SHA256SUMS")  # plus the two archives, listed first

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


def human(n: int) -> str:
    return f"{n:,} bytes ({n / 1e6:.1f} MB)"


def readme_text(commit: str, short: str, version: str, files: list[tuple[str, int, str]]) -> str:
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
  deviation (`DEVIATIONS.md`), one record per attempt for every phase (`*/attempts.jsonl.gz`), the
  registered analysis (`analyze.py`) and its output (`analysis.json`), the reports, the paper's
  sources (`paper/`), the evidence of when the registration was pushed (`provenance/`) and a
  detailed guide to all of it (`RELEASE_README.md`). The harness code the analysis uses is in
  `{repo_dir}/src/harnesslab/`.
- **`{TRANSCRIPTS_NAME}`**: the transcript of every model call of the smoke test and the
  held-out run, and Lean's output for each final check (`held_out/artifacts/`, `smoke/artifacts/`).
  Git ignores these files, so they are not in the snapshot. `MANIFEST.sha256` inside lists the
  SHA-256 of each of its other files.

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

It needs Python 3.12 or later and `pydantic` 2.7 or later; no transcripts, no Lean, no network
and no API key.

```bash
tar -xzf {repo_dir}.tar.gz
```

```bash
python3 {repo_dir}/{STUDY_REL}/analyze.py --out analysis_recomputed.json
```

```bash
cmp analysis_recomputed.json {repo_dir}/{STUDY_REL}/analysis.json && echo identical
```

Always pass `--out`: without it the script overwrites the study's `analysis.json`. The
registered `REGISTRATION.md` has SHA-256 `{REGISTRATION_SHA256}`.

## What the records are, and what they are not

Model sampling cannot be seeded, so a new run gives different replies. The records and
transcripts, not a rerun, are the reproducible object. `RELEASE_README.md` in the study folder
explains how records map to arms, the 4 attempts interrupted by an out-of-memory kill (their
transcripts begin with 8 calls that have no record), why the transcripts hold no thinking text,
and what the privacy scan left in.

## License

OWNER: state the license chosen for the records, transcripts and reports, and keep the
repository's MIT license for the code. The miniF2F statements keep their own MIT notice
(`RELEASE_README.md`, appendix A).

## Citation

OWNER: the paper's citation, once it exists.
"""


def fill_template(template: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    left = re.findall(r"\{\{[a-z_]+\}\}", template)
    if left:
        raise SystemExit(f"unfilled template fields: {left}")
    return template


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
            import gzip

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
    return {
        "files": files,
        "key_patterns": counts,
        "key_pattern_files": sorted(key_files),
        "email_domains": emails,
        "session_link_files": session_files,
    }


def verify(out: Path, repo_archive: Path, transcripts: Path, short: str) -> list[str]:
    lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zenodo-verify-") as tmp:
        tmp_path = Path(tmp)
        with tarfile.open(repo_archive) as tar:
            tar.extractall(tmp_path / "repo", filter="data")
        with tarfile.open(transcripts) as tar:
            tar.extractall(tmp_path / "transcripts", filter="data")
        root = tmp_path / "repo" / f"harness-lab-{short}"
        study = root / STUDY_REL

        reg = sha256(study / "REGISTRATION.md")
        lines.append(f"REGISTRATION.md SHA-256 {reg}: {'matches' if reg == REGISTRATION_SHA256 else 'DIFFERS'}")

        manifest = tmp_path / "transcripts" / "MANIFEST.sha256"
        bad = 0
        listed = 0
        for line in manifest.read_text().splitlines():
            digest, name = line.split(None, 1)
            listed += 1
            if sha256(tmp_path / "transcripts" / name.lstrip("*")) != digest:
                bad += 1
        lines.append(f"transcripts MANIFEST.sha256: {listed} files listed, {bad} mismatches")

        recomputed = tmp_path / "analysis_recomputed.json"
        run = subprocess.run(
            [sys.executable, str(study / "analyze.py"), "--out", str(recomputed)],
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
            differing = [i for i, (a, b) in enumerate(zip(expected, got)) if a != b]
            lines.append(
                f"printed summary: {len(got)} lines against {len(expected)} in analysis_stdout.txt; "
                f"lines that differ: {[i + 1 for i in differing]} (the last line names the output path)"
            )

        for label, path in (("snapshot", tmp_path / "repo"), ("transcripts", tmp_path / "transcripts")):
            result = scan(path)
            lines.append(f"scan of the {label} ({result['files']} files, .gz decompressed): {json.dumps(result)}")
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--transcripts", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--commit", default="HEAD")
    ap.add_argument("--version", default="draft")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()

    top = Path(git("rev-parse", "--show-toplevel", cwd=HERE))
    commit = git("rev-parse", "--verify", f"{args.commit}^{{commit}}", cwd=top)
    short = commit[:7]
    registered = subprocess.run(
        ["git", "show", f"{commit}:{STUDY_REL}/REGISTRATION.md"], cwd=top, check=True, capture_output=True
    ).stdout
    if hashlib.sha256(registered).hexdigest() != REGISTRATION_SHA256:
        raise SystemExit(f"REGISTRATION.md at {short} does not have the registered SHA-256")
    if sha256(args.transcripts) != TRANSCRIPTS_SHA256:
        raise SystemExit(f"{args.transcripts} does not have the recorded SHA-256 {TRANSCRIPTS_SHA256}")

    out = args.out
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
    (out / "README.md").write_text(readme_text(commit, short, args.version, archives), encoding="utf-8")

    upload = [repo_archive.name, transcripts.name, *UPLOAD_FILES_ORDER]
    (out / "SHA256SUMS").write_text(
        "".join(f"{sha256(out / name)}  {name}\n" for name in upload if name != "SHA256SUMS"), encoding="utf-8"
    )

    template = (HERE / "zenodo_metadata.template.json").read_text(encoding="utf-8")
    filled = fill_template(
        template,
        {"commit": commit, "repo_archive": repo_archive.name, "transcripts_archive": TRANSCRIPTS_NAME,
         "version": args.version},
    )
    json.loads(filled)
    (out / "zenodo_metadata.json").write_text(filled, encoding="utf-8")
    shutil.copyfile(HERE / "UPLOAD_STEPS.md", out / "UPLOAD_STEPS.md")

    summary = [f"commit {commit}", f"version {args.version}"]
    summary += [f"upload: {name}  {human((out / name).stat().st_size)}  sha256 {sha256(out / name)}" for name in upload]
    if args.verify:
        summary += verify(out, repo_archive, transcripts, short)
    (out / "CHECKS.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
