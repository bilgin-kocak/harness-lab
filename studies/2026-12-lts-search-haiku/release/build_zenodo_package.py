#!/usr/bin/env python3
"""Build the files for the study's Zenodo record, locally. Nothing is uploaded.

Usage (from the repository root)::

    python3 studies/2026-12-lts-search-haiku/release/build_zenodo_package.py \
        --out NEW_FOLDER_OUTSIDE_THE_REPOSITORY \
        [--records STUDY_DIR_OR_ARCHIVE] [--commit COMMIT] [--version VERSION] \
        [--doi 10.5281/zenodo.N] [--year YEAR] [--no-pdf] [--verify] [--release]

It builds in a temporary folder next to --out and moves it to --out only when every step has run
and every check passed; when a check of --verify fails, --out gets only ``CHECKS.txt``, so a failed
build leaves no files under their upload names. --out must not exist or be empty. The files:

- ``harness-lab-<short commit>.tar.gz``: ``git archive`` of the repository at --commit (default
  HEAD), under the prefix ``harness-lab-<short commit>/``. Only committed files: this study's
  attempt records are git-ignored, so they are not in it. It holds the whole repository,
  including the earlier studies under ``studies/2026-11-*`` with their own records.
- ``lts-search-haiku_records-redacted.tar.gz``: the records of the smoke, dev and held-out phases
  with all text removed (``redact_records.py``), with ``MANIFEST.sha256``. --records is either the
  study folder that holds the run's full records (the default: this working tree's study folder,
  where the run wrote them), which is redacted afresh, or an archive this script built before,
  which is copied. Either way its SHA-256 must equal ``RECORDS_SHA256``: the archive is built
  byte for byte reproducibly.
- ``REPORT.pdf``: ``REPORT.md`` at --commit, rendered by ``build_report.py`` (pandoc, node and
  Playwright's Chromium). --no-pdf leaves it out, and the build then has a release blocker.
- ``README.md`` for the record, and ``SHA256SUMS`` for the files to upload;
- outside the upload set: ``zenodo_metadata.json`` (filled from the commit's
  ``zenodo_metadata.template.json``), ``UPLOAD_STEPS.md`` (the commit's) and ``CHECKS.txt``.

The template, the upload steps and the redactor are the commit's: the script refuses to run when
this study's ``release/`` folder in the working tree differs from --commit.

``CHECKS.txt`` lists the release blockers: draft labels in ``RESULTS.md`` and ``REPORT.md`` at the
commit, owner placeholders, a missing DOI, version "draft", a missing PDF, and every failed check
of --verify. With --release (which implies --verify) the script checks the first kind before
building and writes nothing if there are any; it exits 1 when any check fails.

--verify extracts both archives into a temporary folder and checks that:

- the snapshot has no key-like string outside ``tests/``, no email outside the expected domains
  and no session link outside ``EXPECTED_SESSION_LINK_FILES``, and the records have none at all;
- the snapshot's study folder holds no record, Lean file, artifact, transcript or reference proof;
- the records archive holds exactly ``MANIFEST.sha256`` and the six record files, the manifest
  lists exactly those six with matching hashes, and every line of the record files is byte for
  byte what the redactor writes for it (so its fields, structure, strings and numbers are all ones
  the redactor allows);
- the registration and ``analysis.json`` have their registered SHA-256;
- the registered ``analyze.py``, run from the snapshot and the redacted records alone, writes an
  ``analysis.json`` byte-identical to the registered one and prints the same lines as
  ``analysis_stdout.txt`` (the last line names the output path, so it differs).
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
RECORDS_SHA256 = "e0bb7edc1c9d78aa1b580e11eda28097923b06b7eff1ba996cf4312ff6aa7650"
RECORD_FILES = tuple(f"{p}/{n}.jsonl" for p in redact_records.PHASES for n in ("attempts", "reservations"))
TITLE = (
    "Does a configuration chosen by a registered search hold up on fresh problems? Code, "
    "text-free records and analysis of a pre-registered study (Claude Haiku 5.5, Left to Solve, "
    "Lean 4)"
)
VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,31}")
# The earlier study's commit trailer, kept on purpose and already public in its record
# (10.5281/zenodo.25195432; that study's RELEASE_README.md, section 10).
EXPECTED_SESSION_LINK_FILES = {
    "studies/2026-11-math-feedback-haiku/snapshot_heldout.sh",
    "studies/2026-11-math-feedback-haiku/provenance/swh_revision_64abcd7.json",
}
EXPECTED_EMAIL_DOMAINS = {"anthropic.com", "example.invalid", "example.com"}

LICENSE_NOTE = (
    "The code (the `*.py` and `*.sh` files and `src/`) is under the MIT license (`LICENSE` at the\n"
    "repository's root), except the bundled htmx library (Zero-Clause BSD,\n"
    "`src/harnesslab/web/static/htmx.LICENSE`). This study's other files, including the redacted\n"
    "records archive and the report, are under Creative Commons Attribution 4.0 International\n"
    "(CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). The problem ids, declaration names,\n"
    "file paths and hashes refer to formal-conjectures and Left to Solve, whose code and Lean files\n"
    "are under the Apache License 2.0; `split.json` and `snapshot.json` also hold the LTS\n"
    "catalogue's per-problem labels (no text), whose terms are in LTS's `NOTICE`, and the CC BY 4.0\n"
    "grant covers them only as far as the author holds rights in them. Their texts and proofs are not\n"
    "in this record. `LICENSE.md` in the study folder gives the details.\n"
    "The snapshot holds the whole repository: files outside this study are under the root\n"
    "`LICENSE` unless their folder has its own licence file, such as\n"
    "`studies/2026-11-math-feedback-haiku/LICENSE.md`, whose exceptions (for example the saved API\n"
    "responses in its `provenance/` folder) apply; material from others in them, such as the\n"
    "miniF2F statements (MIT, from miniF2F-lean4), keeps its own licence."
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
    pdf = (
        f"- **`REPORT.pdf`**: a short report on the study, rendered from `REPORT.md` at commit "
        f"`{short}`.\n"
        if any(name == "REPORT.pdf" for name, _, _ in files)
        else ""
    )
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
  removed by `release/redact_records.py`: the model's files and plans, the checker's log tail and
  LTS's reason, the declaration and imports the checker reported, and the API's request ids are
  dropped; the checker's short reasons are replaced by fixed class labels. What is left is ids,
  hashes, numbers, timestamps and fixed labels. `MANIFEST.sha256` lists its files.
{pdf}
Of this study, the problem texts, the prompts as sent to the model (each embeds the problem's
texts), the model's output, the transcripts, the checker's logs and LTS's merged proofs are not in
this record, for licence reasons (`REGISTRATION.md`, section 15); the prompt templates are code,
in `src/harnesslab/domains/lean_lts/prompts.py`. The snapshot is the whole repository, so it also
holds the earlier studies (`studies/2026-11-*`), whose committed records include their model
output and miniF2F statements: see the licence paragraph below.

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
        template = template.replace("{{" + key + "}}", json.dumps(value)[1:-1])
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


def scan(root: Path, prefix: str = "") -> dict[str, object]:
    """Key-like strings, emails and session links in every file (gzip members decompressed).

    Paths are reported relative to ``root`` with ``prefix`` removed."""
    counts: dict[str, int] = {name: 0 for name in KEY_PATTERNS}
    key_files: set[str] = set()
    emails: dict[str, int] = {}
    session_files: list[str] = []
    files = 0
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        files += 1
        rel = str(path.relative_to(root))
        rel = rel[len(prefix):] if prefix and rel.startswith(prefix) else rel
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
                key_files.add(rel)
        for m in EMAIL.findall(data):
            domain = m.split(b"@", 1)[1].decode("ascii", "replace").lower()
            emails[domain] = emails.get(domain, 0) + 1
        if SESSION_LINK.search(data):
            session_files.append(rel)
    return {
        "files": files,
        "key_patterns": counts,
        "key_pattern_files_outside_tests": sorted(f for f in key_files if not f.startswith("tests/")),
        "email_domains": emails,
        "session_link_files": session_files,
        "unexpected_session_link_files": sorted(set(session_files) - EXPECTED_SESSION_LINK_FILES),
    }


def check_records(root: Path, ids: set[str]) -> tuple[int, list[str]]:
    """The archive's files, its manifest, and each line byte-identical to the redactor's output."""
    problems: list[str] = []
    present = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
    expected = sorted(("MANIFEST.sha256", *RECORD_FILES))
    if present != expected:
        problems.append(f"files {present}, expected {expected}")
    listed: dict[str, str] = {}
    manifest = root / "MANIFEST.sha256"
    if manifest.is_file():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            digest, name = line.split(None, 1)
            listed[name] = digest
    if sorted(listed) != sorted(RECORD_FILES):
        problems.append(f"MANIFEST.sha256 lists {sorted(listed)}")
    for name, digest in listed.items():
        if (root / name).is_file() and sha256(root / name) != digest:
            problems.append(f"MANIFEST.sha256: {name} does not match")
    records = 0
    for rel in RECORD_FILES:
        path = root / rel
        if not path.is_file():
            continue
        schema = redact_records.ATTEMPT_SCHEMA if rel.endswith("attempts.jsonl") else redact_records.RESERVATION_SCHEMA
        # Compare bytes, not lines: split on b"\n" only, so a CR, CRLF or any other line break
        # between records is a difference too.
        data = path.read_bytes()
        parts = data.split(b"\n")
        if parts[-1] != b"":
            problems.append(f"{rel}: no newline at the end")
        want = []
        for n, line in enumerate(parts[:-1], 1):
            records += 1
            try:
                out = redact_records.redact(json.loads(line.decode("utf-8")), schema, f"{rel}:{n}", ids)
            except (ValueError, TypeError) as exc:
                problems.append(f"{rel}:{n}: {exc}")
                continue
            want.append(json.dumps(out, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n")
            if want[-1].encode("utf-8") != line + b"\n":
                problems.append(f"{rel}:{n}: not byte-identical to the redactor's output")
        if not problems and "".join(want).encode("utf-8") != data:
            problems.append(f"{rel}: not byte-identical to the redactor's output")
    return records, problems[:20]


def verify(repo_archive: Path, records_archive: Path, short: str) -> tuple[list[str], list[str]]:
    """Returns the report lines and the failed checks."""
    lines: list[str] = []
    failures: list[str] = []
    prefix = f"harness-lab-{short}/"
    with tempfile.TemporaryDirectory(prefix="zenodo-verify-") as tmp:
        tmp_path = Path(tmp)
        with tarfile.open(repo_archive) as tar:
            tar.extractall(tmp_path / "repo", filter="data")
        with tarfile.open(records_archive) as tar:
            tar.extractall(tmp_path / "records", filter="data")
        root = tmp_path / "repo" / f"harness-lab-{short}"
        study = root / STUDY_REL

        snap = scan(tmp_path / "repo", prefix)
        lines.append(f"scan of the snapshot ({snap['files']} files): {json.dumps(snap)}")
        if snap["key_pattern_files_outside_tests"]:
            failures.append(f"key-like strings outside tests/: {snap['key_pattern_files_outside_tests']}")
        if set(snap["email_domains"]) - EXPECTED_EMAIL_DOMAINS:
            failures.append(f"unexpected email domains: {sorted(set(snap['email_domains']) - EXPECTED_EMAIL_DOMAINS)}")
        if snap["unexpected_session_link_files"]:
            failures.append(f"unexpected session links: {snap['unexpected_session_link_files']}")
        recs = scan(tmp_path / "records")
        lines.append(f"scan of the redacted records ({recs['files']} files): {json.dumps(recs)}")
        if any(recs["key_patterns"].values()) or recs["email_domains"] or recs["session_link_files"]:
            failures.append("key-like strings, emails or session links in the redacted records")

        leaked = sorted(
            str(p.relative_to(study))
            for p in study.rglob("*")
            if p.suffix in (".jsonl", ".lean")
            or p.name.endswith(".jsonl.gz")
            or {"artifacts", "transcripts", "refs"} & set(p.relative_to(study).parts)
        )
        lines.append(f"records, Lean files, artifacts, transcripts or reference proofs in the snapshot's study folder: {leaked}")
        if leaked:
            failures.append(f"study files that must not be released: {leaked}")

        ids = redact_records.problem_ids(study)
        n_rec, problems = check_records(tmp_path / "records", ids)
        lines.append(f"redacted records: {n_rec} records, each byte-identical to the redactor's output; problems {problems}")
        if problems:
            failures.append(f"redacted records: {len(problems)} problem(s)")

        reg = sha256(study / "REGISTRATION.md")
        lines.append(f"REGISTRATION.md SHA-256 {reg}: {'matches' if reg == REGISTRATION_SHA256 else 'DIFFERS'}")
        if reg != REGISTRATION_SHA256:
            failures.append("REGISTRATION.md differs from the registered hash")
        registered = sha256(study / "analysis.json")
        lines.append(
            f"snapshot analysis.json SHA-256 {registered}: "
            f"{'matches the registered output' if registered == ANALYSIS_SHA256 else 'DIFFERS'}"
        )
        if registered != ANALYSIS_SHA256:
            failures.append("the snapshot's analysis.json differs from the registered output")

        for rel in RECORD_FILES:
            if (tmp_path / "records" / rel).is_file():
                (study / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(tmp_path / "records" / rel, study / rel)
        recomputed = tmp_path / "analysis_recomputed.json"
        run = subprocess.run(
            [sys.executable, "-I", "-B", str(study / "analyze.py"), "--out", str(recomputed)],
            cwd=tmp_path, capture_output=True, text=True,
        )
        if run.returncode != 0:
            lines.append(f"analyze.py FAILED (exit {run.returncode}): {run.stderr[-2000:]}")
            failures.append("analyze.py failed")
        else:
            same = recomputed.read_bytes() == (study / "analysis.json").read_bytes()
            lines.append(
                "analyze.py from the snapshot and the redacted records alone: output "
                f"{'byte-identical to' if same else 'DIFFERS from'} the snapshot's analysis.json"
            )
            if not same:
                failures.append("the recomputed analysis.json differs")
            expected = (study / "analysis_stdout.txt").read_text().splitlines()
            got = run.stdout.splitlines()
            differing = [i + 1 for i, (a, b) in enumerate(zip(expected, got, strict=False)) if a != b]
            lines.append(
                f"printed summary: {len(got)} lines against {len(expected)} in analysis_stdout.txt; "
                f"lines that differ: {differing} (the last line names the output path)"
            )
            if len(got) != len(expected) or differing not in ([], [len(expected)]):
                failures.append("analyze.py printed other lines than analysis_stdout.txt")
    return lines, failures


def pdf_tools_missing() -> str | None:
    for tool in ("pandoc", "node"):
        if not shutil.which(tool):
            return f"{tool} is not installed"
    with tempfile.TemporaryDirectory(prefix="pdf-check-") as tmp:
        run = subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp, capture_output=True, text=True)
    if run.returncode != 0:
        return "node cannot load the playwright package (set NODE_PATH to the folder that holds it)"
    return None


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
    ap.add_argument("--release", action="store_true", help="implies --verify; stop on any release blocker")
    args = ap.parse_args()
    if args.release:
        args.verify = True
    if not VERSION.fullmatch(args.version):
        ap.error("--version must be letters, digits, '.', '+' or '-' (for example 1.0)")
    if args.doi is not None and not re.fullmatch(r"10\.5281/zenodo\.[0-9]+", args.doi):
        ap.error("--doi must be 10.5281/zenodo.<number> (the sandbox's 10.5072 is refused)")
    if args.year is not None and not re.fullmatch(r"20[0-9]{2}", args.year):
        ap.error("--year must be a year such as 2027")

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
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise SystemExit(f"{out} exists and is not an empty folder")
    commit = git("rev-parse", "--verify", f"{args.commit}^{{commit}}", cwd=top)
    short = commit[:7]
    release_rel = f"{STUDY_REL}/release"
    changed = subprocess.run(["git", "diff", "--quiet", commit, "--", release_rel], cwd=top).returncode != 0
    untracked = git("ls-files", "--others", "--exclude-standard", "--", release_rel, cwd=top)
    if changed or untracked:
        raise SystemExit(
            f"{release_rel} in the working tree differs from {short}: commit it, or check out that commit"
        )
    year = args.year or git("show", "-s", "--format=%cI", commit, cwd=top)[:4]
    if hashlib.sha256(git_show(top, commit, f"{STUDY_REL}/REGISTRATION.md")).hexdigest() != REGISTRATION_SHA256:
        raise SystemExit(f"REGISTRATION.md at {short} does not have the registered SHA-256")
    if hashlib.sha256(git_show(top, commit, f"{STUDY_REL}/analysis.json")).hexdigest() != ANALYSIS_SHA256:
        raise SystemExit(f"analysis.json at {short} is not the registered output")
    records_src = (args.records or top / STUDY_REL).resolve()
    if records_src.is_file() and sha256(records_src) != RECORDS_SHA256:
        raise SystemExit(f"{records_src} is not the recorded records archive (SHA-256 {RECORDS_SHA256})")
    if not args.no_pdf:
        missing = pdf_tools_missing()
        if missing:
            raise SystemExit(f"REPORT.pdf needs pandoc, node and Playwright: {missing} (or pass --no-pdf)")

    doi_text = f"https://doi.org/{args.doi}" if args.doi else "[Owner: Zenodo DOI]"
    citation = f"Kocak, Bilgin ({year}). {TITLE} [Data set]. Zenodo. {doi_text}"
    template = git_show(top, commit, f"{release_rel}/zenodo_metadata.template.json").decode("utf-8")
    template_body = json.dumps(json.loads(template)["metadata"], ensure_ascii=False)
    blockers = release_blockers(
        top, commit, {"citation": citation, "zenodo_metadata.template.json": template_body}
    )
    if args.version == "draft":
        blockers.append("version: draft (pass --version)")
    if args.no_pdf:
        blockers.append("REPORT.pdf: left out (--no-pdf)")
    if args.release and blockers:
        print("\n".join(f"  - {b}" for b in blockers), file=sys.stderr)
        print(f"--release: {len(blockers)} release blocker(s) left; nothing written", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{out.name}-building-", dir=out.parent))
    try:
        repo_archive = work / f"harness-lab-{short}.tar.gz"
        subprocess.run(
            ["git", "archive", "--format=tar.gz", f"--prefix=harness-lab-{short}/", "-o", str(repo_archive), commit],
            cwd=top, check=True,
        )
        records_archive = work / RECORDS_NAME
        if records_src.is_file():
            shutil.copyfile(records_src, records_archive)
        else:
            build_records(records_src, records_archive)
        records_sha = sha256(records_archive)
        if records_sha != RECORDS_SHA256:
            raise SystemExit(f"{RECORDS_NAME} has SHA-256 {records_sha}, not the recorded {RECORDS_SHA256}")

        upload = [repo_archive, records_archive]
        if not args.no_pdf:
            import build_report  # noqa: PLC0415  (needs pandoc and Playwright only here)

            pdf = work / "REPORT.pdf"
            build_report.render(git_show(top, commit, f"{STUDY_REL}/REPORT.md").decode("utf-8"), pdf, commit)
            upload.append(pdf)

        metadata = fill_template(
            template,
            {"commit": commit, "repo_archive": repo_archive.name, "records_archive": RECORDS_NAME, "version": args.version},
        )
        files = [(p.name, p.stat().st_size, sha256(p)) for p in upload]
        (work / "README.md").write_text(readme_text(commit, short, args.version, files, citation), encoding="utf-8")
        names = [p.name for p in upload] + ["README.md"]
        (work / "SHA256SUMS").write_text("".join(f"{sha256(work / n)}  {n}\n" for n in names), encoding="utf-8")
        names.append("SHA256SUMS")
        (work / "zenodo_metadata.json").write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (work / "UPLOAD_STEPS.md").write_bytes(git_show(top, commit, f"{release_rel}/UPLOAD_STEPS.md"))

        summary = [f"commit {commit}", f"version {args.version}", f"records read from {records_src}"]
        summary += [f"upload: {n}  {human((work / n).stat().st_size)}  sha256 {sha256(work / n)}" for n in names]
        summary.append(f"{RECORDS_NAME} SHA-256 {records_sha}: matches the recorded value")
        failures: list[str] = []
        if args.verify:
            lines, failures = verify(repo_archive, records_archive, short)
            summary += lines
        else:
            summary.append("not verified (run with --verify)")
        blockers += [f"check failed: {f}" for f in failures]
        summary.append(f"check failures: {len(failures)}")
        summary.append(f"release blockers: {len(blockers)}")
        summary += [f"  - {b}" for b in blockers]
        (work / "CHECKS.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
        if failures:
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(work / "CHECKS.txt", out / "CHECKS.txt")
            shutil.rmtree(work)
            summary.append(f"check failures: only CHECKS.txt written to {out}")
        else:
            if out.exists():
                out.rmdir()
            work.rename(out)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    print("\n".join(summary))
    print(f"wrote {out}" + (" (CHECKS.txt only)" if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
