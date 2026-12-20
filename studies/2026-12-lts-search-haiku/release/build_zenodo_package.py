#!/usr/bin/env python3
"""Build the files for the study's Zenodo record, locally. Nothing is uploaded.

Usage (from the repository root, on the machine that holds the study's records)::

    python3 studies/2026-12-lts-search-haiku/release/build_zenodo_package.py \
        --out NEW_EMPTY_FOLDER_OUTSIDE_THE_REPOSITORY \
        [--records STUDY_DIR_WITH_RECORDS] [--commit COMMIT] [--version VERSION] \
        [--doi 10.5281/zenodo.N] [--year YEAR] [--no-pdf] [--verify] [--release]

It writes into --out:

- ``harness-lab-<short commit>.tar.gz``: ``git archive`` of the repository at --commit (default
  HEAD), under the prefix ``harness-lab-<short commit>/``. Only committed files: the attempt
  records are git-ignored, so they are not in it.
- ``lts-search-haiku_records-redacted.tar.gz``: the records of the smoke, dev and held-out phases
  with all text removed (``redact_records.py``), with ``MANIFEST.sha256``. --records is either the
  study folder that holds the run's full records (the default: this working tree's study folder,
  where the run wrote them), which is redacted afresh, or an archive this script built before,
  which is copied. The archive is built byte-for-byte reproducibly; its SHA-256 must equal
  ``RECORDS_SHA256`` below when that is set.
- ``REPORT.pdf``: ``REPORT.md`` at --commit, rendered by ``build_report.py`` (pandoc and
  Playwright's Chromium). --no-pdf leaves it out, and the build then has a release blocker.
- ``README.md`` for the record, and ``SHA256SUMS`` for the files to upload;
- outside the upload set: ``zenodo_metadata.json`` (filled from
  ``zenodo_metadata.template.json``), ``UPLOAD_STEPS.md`` and ``CHECKS.txt``.

``CHECKS.txt`` lists the release blockers: draft labels in ``RESULTS.md`` and ``REPORT.md`` at the
commit, owner placeholders, a missing DOI, a missing PDF. With --release the script checks them
first and writes nothing if there are any.

With --verify it also extracts both archives into a temporary folder; scans them for key-like
strings, emails and session links; checks that the snapshot holds no record, Lean file, artifact
or transcript of this study; checks every string of the redacted records against the redactor's
allowed set and that no dropped field is left; checks the registration's and the analysis's
SHA-256; and runs the registered ``analyze.py`` from the snapshot and the redacted records alone,
comparing its output with ``analysis.json`` byte for byte.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import redact_records  # noqa: E402

STUDY_REL = "studies/2026-12-lts-search-haiku"
RECORDS_NAME = "lts-search-haiku_records-redacted.tar.gz"
REGISTRATION_SHA256 = "6d80297a0d7b1145004f57b611857198d0efe8dac928ede5efd67ec2362827c1"
ANALYSIS_SHA256 = "9cc70a0405fa12466df27c5995e2047d74fa80b61404b715641d00c8921643e0"
# The first build from the run's full records, 2026-12-20 (RUNLOG.md); the same bytes every build.
RECORDS_SHA256: str | None = "e0bb7edc1c9d78aa1b580e11eda28097923b06b7eff1ba996cf4312ff6aa7650"
TITLE = (
    "Does a configuration chosen by a registered search hold up on fresh problems? Code, "
    "text-free records and analysis of a pre-registered study (Claude Haiku 5.5, Left to Solve, "
    "Lean 4)"
)
DROPPED_KEYS = {"file", "text", "log_tail", "lts_reason", "request_id", "decl", "imports"}

LICENSE_NOTE = (
    "The code (the `*.py` and `*.sh` files and `src/`) is under the MIT license (`LICENSE` at the\n"
    "repository's root), except the bundled htmx library (Zero-Clause BSD,\n"
    "`src/harnesslab/web/static/htmx.LICENSE`). The study's other files, including the redacted\n"
    "records archive and the report, are under Creative Commons Attribution 4.0 International\n"
    "(CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). The problem ids, file paths and\n"
    "hashes refer to formal-conjectures and Left to Solve, both under the Apache License 2.0; their\n"
    "texts and proofs are not in this record. `LICENSE.md` in the study folder gives the details."
)

BLOCKER_FILES = ("RESULTS.md", "REPORT.md")
BLOCKER_PATTERNS = {
    "owner placeholder": re.compile(r"\[owner:|OWNER:", re.I),
    "draft status line": re.compile(r"status:\s*(?:\*\*)?\s*draft", re.I),
    "not for circulation": re.compile(r"not\s+for\s+circulation", re.I),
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
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def git_show(top: Path, commit: str, rel: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{commit}:{rel}"], cwd=top, check=True, capture_output=True
    ).stdout


def human(n: int) -> str:
    return f"{n:,} bytes ({n / 1e6:.1f} MB)"


def deterministic_tar_gz(src: Path, dest: Path) -> None:
    """A tar.gz of src's files, the same bytes for the same contents (fixed order, times, owners)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(p for p in src.rglob("*") if p.is_file()):
            data = path.read_bytes()
            info = tarfile.TarInfo(str(path.relative_to(src)))
            info.size, info.mtime, info.mode = len(data), 0, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    with dest.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write(buf.getvalue())


def build_records(records_dir: Path, dest: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="redacted-") as tmp:
        out = Path(tmp) / "records"
        run = subprocess.run(
            [sys.executable, "-I", str(HERE / "redact_records.py"), str(records_dir), str(out)],
            capture_output=True, text=True,
        )
        if run.returncode != 0:
            raise SystemExit(f"redact_records.py failed: {run.stderr[-2000:]}")
        manifest = "".join(
            f"{sha256(p)}  {p.relative_to(out)}\n"
            for p in sorted(p for p in out.rglob("*") if p.is_file())
        )
        (out / "MANIFEST.sha256").write_text(manifest, encoding="utf-8")
        deterministic_tar_gz(out, dest)


def readme_text(
    commit: str, short: str, version: str, files: list[tuple[str, int, str]], citation: str
) -> str:
    repo_dir = f"harness-lab-{short}"
    rows = "\n".join(f"| `{name}` | {size:,} | `{digest}` |" for name, size, digest in files)
    return f"""# Does a configuration chosen by a registered search hold up on fresh problems?

Claude Haiku 5.5 on Left to Solve (Lean 4): code, text-free records and analysis of a
pre-registered study. Record version {version}, built from commit `{commit}` of
https://github.com/bilgin-kocak/harness-lab.

## Files

| File | Bytes | SHA-256 |
|---|---|---|
{rows}

- **`{repo_dir}.tar.gz`**: the repository at commit `{short}` (committed files only, no git
  history). The study is `{repo_dir}/{STUDY_REL}/`: the registration (`REGISTRATION.md`), the run
  log (`RUNLOG.md`), the deviation (`DEVIATIONS.md`), the split, the stage plans and the freeze,
  the registered analysis (`analyze.py`) and its output (`analysis.json`,
  `analysis_stdout.txt`), the results (`RESULTS.md`) and the report's source (`REPORT.md`). The
  harness code is in `{repo_dir}/src/harnesslab/`.
- **`{RECORDS_NAME}`**: every attempt and reservation record of the smoke test, the search on dev
  and the held-out phase, in the store's layout (`smoke/`, `dev/`, `held_out/`), with all text
  removed by `release/redact_records.py`: the model's files, plans and replies, the checker's log
  tail and LTS's reason, the declaration and imports the checker reported, and the API's request
  ids are dropped; the checker's short reasons are replaced by fixed class labels. What is left is
  ids, hashes, numbers, timestamps and fixed labels. `MANIFEST.sha256` lists its files.
- **`REPORT.pdf`**: a short report on the study, rendered from `REPORT.md` at commit `{short}`.

Not in this record, for licence reasons (`REGISTRATION.md`, section 15): the problem texts, the
prompts, the model's output, the transcripts, the checker's logs and LTS's merged proofs.

## Verify the files

```bash
sha256sum -c SHA256SUMS
```

## Recompute the registered analysis

It needs Python 3.12 or later with `pydantic` 2.7 or later; no Lean, no network and no API key.
In a virtual environment, for example:

```bash
python3 -m venv .venv && .venv/bin/python -m pip install 'pydantic>=2.7'
```

```bash
tar -xzf {repo_dir}.tar.gz
```

```bash
tar -xzf {RECORDS_NAME} -C {repo_dir}/{STUDY_REL}
```

```bash
(cd {repo_dir}/{STUDY_REL} && sha256sum -c --quiet MANIFEST.sha256 && echo "records match")
```

```bash
.venv/bin/python {repo_dir}/{STUDY_REL}/analyze.py --out analysis_recomputed.json
```

```bash
cmp analysis_recomputed.json {repo_dir}/{STUDY_REL}/analysis.json && echo identical
```

Always pass `--out`: without it the script overwrites the study's `analysis.json`. The registered
output `analysis.json` has SHA-256 `{ANALYSIS_SHA256}`, and the registration `REGISTRATION.md`
`{REGISTRATION_SHA256}`.

## What the records are, and what they are not

Model sampling cannot be seeded, so a new run gives different replies; the records, not a rerun,
are the reproducible object. The redacted records keep every number the registered analysis and
the run log use. They cannot be checked against the full records by anyone without those, which
stay with the study's owner; `RUNLOG.md` says how they were checked.

## License

{LICENSE_NOTE}

## Citation

{citation}
"""


def fill_template(template: str, values: dict[str, str]) -> dict:
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", value)
    left = re.findall(r"\{\{[a-z_]+\}\}", template)
    if left:
        raise SystemExit(f"unfilled template fields: {left}")
    data = json.loads(template)
    data.pop("_comment", None)
    return data


def release_blockers(top: Path, commit: str, extra: dict[str, str]) -> list[str]:
    found: list[str] = []
    for rel in BLOCKER_FILES:
        try:
            text = git_show(top, commit, f"{STUDY_REL}/{rel}").decode("utf-8")
        except subprocess.CalledProcessError:
            found.append(f"{STUDY_REL}/{rel}: missing at this commit")
            continue
        for label, pattern in BLOCKER_PATTERNS.items():
            lines = sorted({text.count("\n", 0, m.start()) + 1 for m in pattern.finditer(text)})
            if lines:
                found.append(f"{STUDY_REL}/{rel}: {label}, line(s) {lines}")
    for name, text in extra.items():
        for label, pattern in BLOCKER_PATTERNS.items():
            if pattern.search(text):
                found.append(f"{name}: {label}")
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
            n = len(pattern.findall(data))
            counts[name] += n
            if n:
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
        "key_pattern_files_outside_tests": outside_tests,
        "email_domains": emails,
        "session_link_files": session_files,
    }


def check_redacted(root: Path, ids: set[str]) -> tuple[int, int, list[str]]:
    """Every string allowed, no dropped key left. Returns (records, strings, problems)."""
    problems: list[str] = []
    records = strings = 0

    def walk(x: object, where: str) -> None:
        nonlocal strings
        if isinstance(x, dict):
            for k, v in x.items():
                if k in DROPPED_KEYS:
                    problems.append(f"{where}: dropped field {k!r} present")
                walk(v, f"{where}.{k}")
        elif isinstance(x, list):
            for v in x:
                walk(v, f"{where}[]")
        elif isinstance(x, str):
            strings += 1
            if not redact_records.allowed(x, ids):
                problems.append(f"{where}: string not allowed")

    for path in sorted(root.rglob("*.jsonl")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                records += 1
                walk(json.loads(line), f"{path.relative_to(root)}:{n}")
    return records, strings, problems[:20]


def verify(repo_archive: Path, records_archive: Path, short: str) -> list[str]:
    lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="zenodo-verify-") as tmp:
        tmp_path = Path(tmp)
        with tarfile.open(repo_archive) as tar:
            tar.extractall(tmp_path / "repo", filter="data")
        with tarfile.open(records_archive) as tar:
            tar.extractall(tmp_path / "records", filter="data")
        root = tmp_path / "repo" / f"harness-lab-{short}"
        study = root / STUDY_REL

        for label, path in (("snapshot", tmp_path / "repo"), ("redacted records", tmp_path / "records")):
            result = scan(path)
            lines.append(f"scan of the {label} ({result['files']} files): {json.dumps(result)}")

        leaked = sorted(
            str(p.relative_to(study))
            for p in study.rglob("*")
            if p.suffix in (".jsonl", ".lean")
            or p.name.endswith(".jsonl.gz")
            or {"artifacts", "transcripts", "refs"} & set(p.relative_to(study).parts)
        )
        lines.append(f"records, Lean files, artifacts or transcripts in the snapshot's study folder: {leaked}")

        ids = redact_records.problem_ids(study)
        n_rec, n_str, problems = check_redacted(tmp_path / "records", ids)
        lines.append(
            f"redacted records: {n_rec} records, {n_str} strings checked, problems {problems}"
        )
        bad = 0
        for line in (tmp_path / "records" / "MANIFEST.sha256").read_text().splitlines():
            digest, name = line.split(None, 1)
            if sha256(tmp_path / "records" / name) != digest:
                bad += 1
        lines.append(f"redacted records MANIFEST.sha256: {bad} mismatched")

        reg = sha256(study / "REGISTRATION.md")
        lines.append(f"REGISTRATION.md SHA-256 {reg}: {'matches' if reg == REGISTRATION_SHA256 else 'DIFFERS'}")
        registered = sha256(study / "analysis.json")
        lines.append(
            f"snapshot analysis.json SHA-256 {registered}: "
            f"{'matches the registered output' if registered == ANALYSIS_SHA256 else 'DIFFERS'}"
        )

        for p in sorted((tmp_path / "records").iterdir()):
            if p.is_dir():
                shutil.copytree(p, study / p.name, dirs_exist_ok=True)
        recomputed = tmp_path / "analysis_recomputed.json"
        run = subprocess.run(
            [sys.executable, "-I", "-B", str(study / "analyze.py"), "--out", str(recomputed)],
            cwd=tmp_path, capture_output=True, text=True,
        )
        if run.returncode != 0:
            lines.append(f"analyze.py FAILED (exit {run.returncode}): {run.stderr[-2000:]}")
        else:
            same = recomputed.read_bytes() == (study / "analysis.json").read_bytes()
            lines.append(
                "analyze.py from the snapshot and the redacted records alone: output "
                f"{'byte-identical to' if same else 'DIFFERS from'} the snapshot's analysis.json"
            )
            expected = (study / "analysis_stdout.txt").read_text().splitlines()
            got = run.stdout.splitlines()
            differing = [i + 1 for i, (a, b) in enumerate(zip(expected, got, strict=False)) if a != b]
            lines.append(
                f"printed summary: {len(got)} lines against {len(expected)} in analysis_stdout.txt; "
                f"lines that differ: {differing} (the last line names the output path)"
            )
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--records", type=Path, default=None)
    ap.add_argument("--commit", default="HEAD")
    ap.add_argument("--version", default="draft")
    ap.add_argument("--doi", default=None, help="the reserved Zenodo DOI, 10.5281/zenodo.N")
    ap.add_argument("--year", default=None, help="the publication year (default: the commit's)")
    ap.add_argument("--no-pdf", action="store_true")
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
        raise SystemExit(f"--out must be outside every working tree of the repository ({inside})")
    if args.doi is not None and not re.fullmatch(r"10\.5281/zenodo\.[0-9]+", args.doi):
        raise SystemExit("--doi must be 10.5281/zenodo.<number> (the sandbox's 10.5072 is refused)")
    commit = git("rev-parse", "--verify", f"{args.commit}^{{commit}}", cwd=top)
    short = commit[:7]
    year = args.year or git("show", "-s", "--format=%cI", commit, cwd=top)[:4]
    if hashlib.sha256(git_show(top, commit, f"{STUDY_REL}/REGISTRATION.md")).hexdigest() != REGISTRATION_SHA256:
        raise SystemExit(f"REGISTRATION.md at {short} does not have the registered SHA-256")
    if hashlib.sha256(git_show(top, commit, f"{STUDY_REL}/analysis.json")).hexdigest() != ANALYSIS_SHA256:
        raise SystemExit(f"analysis.json at {short} is not the registered output")
    records_dir = (args.records or top / STUDY_REL).resolve()

    doi_text = f"https://doi.org/{args.doi}" if args.doi else "[Owner: Zenodo DOI]"
    citation = f"Kocak, Bilgin ({year}). {TITLE} [Data set]. Zenodo. {doi_text}"
    template = (HERE / "zenodo_metadata.template.json").read_text(encoding="utf-8")
    template_body = json.dumps(json.loads(template)["metadata"], ensure_ascii=False)
    blockers = release_blockers(
        top, commit, {"citation": citation, "zenodo_metadata.template.json": template_body}
    )
    if args.no_pdf:
        blockers.append("REPORT.pdf: left out (--no-pdf)")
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
    records_archive = out / RECORDS_NAME
    if records_dir.is_file():
        shutil.copyfile(records_dir, records_archive)
    else:
        build_records(records_dir, records_archive)
    records_sha = sha256(records_archive)
    if RECORDS_SHA256 is not None and records_sha != RECORDS_SHA256:
        raise SystemExit(f"{RECORDS_NAME} has SHA-256 {records_sha}, not the recorded {RECORDS_SHA256}")

    upload = [repo_archive, records_archive]
    if not args.no_pdf:
        import build_report  # noqa: PLC0415  (needs pandoc and Playwright only here)

        pdf = out / "REPORT.pdf"
        build_report.render(git_show(top, commit, f"{STUDY_REL}/REPORT.md").decode("utf-8"), pdf, commit)
        upload.append(pdf)

    files = [(p.name, p.stat().st_size, sha256(p)) for p in upload]
    (out / "README.md").write_text(readme_text(commit, short, args.version, files, citation), encoding="utf-8")
    names = [p.name for p in upload] + ["README.md"]
    (out / "SHA256SUMS").write_text("".join(f"{sha256(out / n)}  {n}\n" for n in names), encoding="utf-8")
    names.append("SHA256SUMS")

    metadata = fill_template(
        template,
        {"commit": commit, "repo_archive": repo_archive.name, "records_archive": RECORDS_NAME, "version": args.version},
    )
    (out / "zenodo_metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shutil.copyfile(HERE / "UPLOAD_STEPS.md", out / "UPLOAD_STEPS.md")

    summary = [f"commit {commit}", f"version {args.version}", f"records read from {records_dir}"]
    summary += [f"upload: {n}  {human((out / n).stat().st_size)}  sha256 {sha256(out / n)}" for n in names]
    summary.append(
        f"{RECORDS_NAME} SHA-256 {records_sha}: "
        + ("no recorded value to compare" if RECORDS_SHA256 is None else "matches the recorded value")
    )
    summary.append(f"release blockers: {len(blockers)}")
    summary += [f"  - {b}" for b in blockers]
    if args.verify:
        summary += verify(repo_archive, records_archive, short)
    (out / "CHECKS.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n".join(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
