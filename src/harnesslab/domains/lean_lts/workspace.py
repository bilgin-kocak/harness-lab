"""Where the Left to Solve checker and its Lean project live, and the pins they must match.

Two directories make a workspace:

* ``lts_root``: a checkout of the Left to Solve repository (``lefttosolve2/open-math-agents``) at
  :data:`LTS_COMMIT`. Only the checker's files (:data:`CHECKER_FILES`), the licence and a few
  merged proofs used as controls (:data:`CONTROL_PROOFS`) are needed; a sparse checkout is
  enough. Each of those files must have the SHA-256 recorded here, so a verdict is the verdict of
  exactly that checker and that catalogue.
* ``fc_dir``: ``google-deepmind/formal-conjectures`` at :data:`FC_COMMIT` (the commit the
  catalogue pins), with Lean :data:`LEAN_TOOLCHAIN`, Mathlib :data:`MATHLIB_REV` from Mathlib's
  build cache, and the two shared libraries built (as LTS's ``warm-lean-cache.yml`` does).

Nothing here runs a proof. :func:`inspect_workspace` reads files and git metadata only;
:func:`prepare_workspace` downloads and builds, and runs only when a study sets ``fetch: true``.
The checker's own code is not copied into this repository: it is run from the pinned checkout.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

LTS_REPO = "https://github.com/lefttosolve2/open-math-agents"
LTS_COMMIT = "0b985ef97b04d273e920a247a322b04b3e7d5d73"
LTS_COMMIT_DATE = "2026-12-17T06:41:44+00:00"
FC_REPO = "https://github.com/google-deepmind/formal-conjectures"
FC_COMMIT = "9097e2f90e66d2f6244209cb1c07f7120d17ec53"
LEAN_TOOLCHAIN = "leanprover/lean4:v4.33.1"
MATHLIB_REV = "0df444a360eaa60ab8c11dca51a86af692955474"

# The checker and the data it reads, at LTS_COMMIT. tools/check.sh runs tools/lint.py on the file,
# builds the imported module, inserts tools/oma_guard.lean (and tools/oma_audit.lean for a value
# problem) and audits the axioms; lint reads the catalogue, the placeholders and the extra ids.
CHECKER_FILES: dict[str, str] = {
    "tools/check.sh": "403ed63a82f8799653835ba52d62d31ebc7f7cd1b57847394ba5581026850fa8",
    "tools/lint.py": "9b525b9723b48f4514d7ef6db16f422a77d09bf8ec95e66d8fb589f66cd0020b",
    "tools/oma_guard.lean": "026b6e1bdd86b2653ee7ab580fd74037478e3eadae20ccc4942900ce3b9e2d8f",
    "tools/oma_audit.lean": "d473a98797e10a52126c5960dcdd64c54fe1fb85124b8c4abecb6428d8da820f",
    "tools/oma_stage.lean": "ccf2bd27bc87570ee91426abbac757757239c7a3087beacadca12d784c4610f4",
    "tools/large_proofs.txt": "f0aff425394338f1f854cc5257325e6f7f9493af3ff458b344f3ec564e57c06d",
    "data/catalog.json": "18a68b3c561a3f94b7d03ead2e92f021834b392b1387fca0a7d207079bf18896",
    "data/placeholders.json": "0e41abb773b4e029b73bf9e36c922311a8e90066482d738d4a1063929db60334",
    "data/extra.json": "ec9e12cba82735beacb7963f733013e5408ae1a146e14e18cab5d8bc211ba4a0",
}
# Merged LTS proofs of warm-up problems, kept in the checkout as positive controls: each passed
# tools/check.sh here at the pins. The adapter's self-check runs the first one (it must be
# accepted) and a file that cannot compile (it must be rejected) before its first check.
CONTROL_PROOFS: dict[str, str] = {
    "ComplexityTheory.coP_eq_P": "2f196c1d9b5d9a01779d56cca580eac61c4f1e8efa59729fce6bf7a77df87643",
    "Erdos311.delta_ge_inv_lcm": "d4d25b7918c0c3df29ea685fc3b45359f9a73a263e761d92567744ac6d97d714",
    "Erdos358.f_id": "2cfbe68932f6f102eade3f825c103e09141944ec25370853b6f47497d4f4a1da",
    "Erdos44.greedy_sidon_construction": (
        "84f5c30013b0584ed6fbbf28dcde64be8542b184cfaa8d7f025c22ae6430951c"
    ),
    "Mersenne.sq_dvd_mersenne_iff_isWieferichPrime": (
        "f7f0193e2c5f3499ba0b0449d823c3cae09d2d96654f14c718080f9614643fb6"
    ),
    "OeisA193279.a_eq_self_of_perfect_of_even": (
        "728fa9d535301a2fde627bec1e50f58c1f18c01987b0fc6bffd6011e0b7dc94f"
    ),
    "ProthPrime.proth_primality_criterion": (
        "4c1061e13a5c6db775cb699dfbf3ed2f1ed3cf7e9f78fc07ead80ce22245258e"
    ),
    "ThabitNumber.thabit_amicable_rule": (
        "a4489161246afb21c905e889f631c05a3d417f1b6d07f7b8b51419d23ca98b39"
    ),
}
SELFCHECK_CONTROL = "ComplexityTheory.coP_eq_P"

# Licence files kept beside the checker (Apache-2.0; the NOTICE names the sources of the data).
LICENSE_FILES = ("LICENSE", "NOTICE")

# formal-conjectures' Lake configuration at FC_COMMIT. tools/check.sh appends the merged
# statement and reduction libraries to lakefile.toml when the LTS checkout has statements/ or
# reductions/; this adapter's workspace has neither, so the file must stay as pinned.
FC_LAKEFILE_SHA256 = "738c804c3de5a7e7146e87ae08e0274dd117d52f477e08cd3dd9f3260cdc579c"
FC_MANIFEST_SHA256 = "c8ffc0d59f492007162fe54c68396e4b9f2f305fcf69210a7fbaf0b18fcd8cd9"
FC_SHARED_LIBRARIES = ("FormalConjecturesUtil", "FormalConjecturesForMathlib")

ENV_LTS_ROOT = "HARNESSLAB_LTS_ROOT"
ENV_FC_DIR = "HARNESSLAB_LTS_FC"


def cache_root() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "harnesslab" / "lean-lts"


def default_lts_root() -> Path:
    return cache_root() / f"lts-{LTS_COMMIT[:12]}"


def default_fc_dir() -> Path:
    return cache_root() / f"formal-conjectures-{FC_COMMIT[:12]}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git_head(repo: Path) -> str | None:
    """The checked-out commit of ``repo`` (``None`` if it is not a git checkout)."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def git_changes(repo: Path) -> list[str] | None:
    """Tracked files of ``repo`` changed in its working tree (``None`` if it is not a git
    checkout). Untracked files (builds, check.sh's temporary files) are not changes."""
    try:
        result = subprocess.run(
            [
                "git",
                "-c",
                "core.fsmonitor=false",
                "-C",
                str(repo),
                "status",
                "--porcelain",
                "--untracked-files=no",
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ["(git status did not finish)"]
    if result.returncode != 0:
        return None
    return [line[3:] for line in result.stdout.splitlines() if line.strip()]


@dataclass(frozen=True)
class WorkspaceInfo:
    """What :func:`inspect_workspace` found; ``problems`` is empty when everything matches."""

    lts_root: Path
    fc_dir: Path
    lts_head: str | None
    fc_head: str | None
    lean_toolchain: str | None
    mathlib_rev: str | None
    checker_files: dict[str, str] = field(default_factory=dict)  # path -> SHA-256 found
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _manifest_rev(manifest: Path, package: str) -> str | None:
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for item in data.get("packages") or []:
        if isinstance(item, dict) and item.get("name") == package:
            rev = item.get("rev")
            return str(rev) if rev else None
    return None


def inspect_workspace(lts_root: Path, fc_dir: Path) -> WorkspaceInfo:
    """Check both directories against the pins, without building or running anything."""
    problems: list[str] = []
    found: dict[str, str] = {}
    for rel, want in CHECKER_FILES.items():
        path = lts_root / rel
        if not path.is_file():
            problems.append(f"LTS checkout: {rel} is missing")
            continue
        found[rel] = got = sha256_file(path)
        if got != want:
            problems.append(f"LTS checkout: {rel} has SHA-256 {got}, pinned {want}")
    for control, want in CONTROL_PROOFS.items():
        path = lts_root / "proofs" / f"{control}.lean"
        got = sha256_file(path) if path.is_file() else None
        if got != want:
            problems.append(f"LTS checkout: control proofs/{control}.lean has SHA-256 {got}")
    for rel in LICENSE_FILES:
        if not (lts_root / rel).is_file():
            problems.append(f"LTS checkout: {rel} is missing (keep the licence beside the checker)")
    lts_head = git_head(lts_root)
    if lts_head is not None and lts_head != LTS_COMMIT:
        problems.append(f"LTS checkout is at {lts_head}, pinned {LTS_COMMIT}")
    if lts_head is not None:
        changed = git_changes(lts_root)
        if changed is None:
            problems.append("LTS checkout: git status failed")
        elif changed:
            problems.append(f"LTS checkout has local changes: {', '.join(changed[:10])}")
    for name in ("statements", "reductions"):
        if (lts_root / name).exists():
            problems.append(
                f"LTS checkout has {name}/: tools/check.sh would add it to formal-conjectures' "
                "lakefile; this adapter checks catalogue problems only"
            )
    catalog = lts_root / "data" / "catalog.json"
    if catalog.is_file():
        try:
            upstream = json.loads(catalog.read_text(encoding="utf-8"))["meta"]["upstreamCommit"]
        except (ValueError, KeyError, TypeError):
            upstream = None
        if upstream != FC_COMMIT:
            problems.append(
                f"the catalogue pins formal-conjectures {upstream}, expected {FC_COMMIT}"
            )

    fc_head = git_head(fc_dir)
    if fc_head != FC_COMMIT:
        problems.append(f"formal-conjectures checkout is at {fc_head}, pinned {FC_COMMIT}")
    else:
        changed = git_changes(fc_dir)
        if changed is None:
            problems.append("formal-conjectures checkout: git status failed")
        elif changed:
            problems.append(
                f"formal-conjectures checkout has local changes: {', '.join(changed[:10])}"
            )
    toolchain_file = fc_dir / "lean-toolchain"
    toolchain = (
        toolchain_file.read_text(encoding="utf-8").strip() if toolchain_file.is_file() else None
    )
    if toolchain != LEAN_TOOLCHAIN:
        problems.append(
            f"formal-conjectures lean-toolchain is {toolchain}, pinned {LEAN_TOOLCHAIN}"
        )
    for rel, want in (
        ("lakefile.toml", FC_LAKEFILE_SHA256),
        ("lake-manifest.json", FC_MANIFEST_SHA256),
    ):
        path = fc_dir / rel
        got = sha256_file(path) if path.is_file() else None
        if got != want:
            problems.append(f"formal-conjectures {rel} has SHA-256 {got}, pinned {want}")
    mathlib_rev = _manifest_rev(fc_dir / "lake-manifest.json", "mathlib")
    if mathlib_rev != MATHLIB_REV:
        problems.append(f"formal-conjectures requires Mathlib {mathlib_rev}, pinned {MATHLIB_REV}")
    olean = fc_dir / ".lake" / "packages" / "mathlib" / ".lake" / "build" / "lib" / "lean"
    if not (olean / "Mathlib.olean").is_file():
        problems.append(
            "Mathlib's build is missing: run `lake exe cache get` in formal-conjectures"
        )
    for library in FC_SHARED_LIBRARIES:
        if not (fc_dir / ".lake" / "build" / "lib" / "lean" / f"{library}.olean").is_file():
            problems.append(
                f"{library} is not built: run `lake build {' '.join(FC_SHARED_LIBRARIES)}`"
            )
    return WorkspaceInfo(
        lts_root=lts_root,
        fc_dir=fc_dir,
        lts_head=lts_head,
        fc_head=fc_head,
        lean_toolchain=toolchain,
        mathlib_rev=mathlib_rev,
        checker_files=found,
        problems=problems,
    )


def _run(cmd: list[str], *, cwd: Path | None = None, timeout_s: float = 3600) -> None:
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True, timeout=timeout_s)


def prepare_workspace(lts_root: Path, fc_dir: Path, *, lake: Path) -> WorkspaceInfo:
    """Download and build what :func:`inspect_workspace` checks (network; minutes; ~8 GB).

    The LTS checkout is sparse (the checker files and the licence only) and shallow; the
    formal-conjectures checkout is shallow at :data:`FC_COMMIT`. Mathlib comes from its build
    cache (``lake exe cache get``); the two shared libraries are built as in LTS's warm job.
    """
    if not (lts_root / ".git").is_dir():
        lts_root.mkdir(parents=True, exist_ok=True)
        _run(["git", "init", "-q", str(lts_root)])
        _run(["git", "-C", str(lts_root), "remote", "add", "origin", LTS_REPO])
    _run(
        [
            "git",
            "-C",
            str(lts_root),
            "sparse-checkout",
            "set",
            "--no-cone",
            *[f"/{p}" for p in (*CHECKER_FILES, *LICENSE_FILES)],
            *[f"/proofs/{c}.lean" for c in CONTROL_PROOFS],
        ]
    )
    _run(
        [
            "git",
            "-C",
            str(lts_root),
            "fetch",
            "-q",
            "--depth",
            "1",
            "--filter=blob:none",
            "origin",
            LTS_COMMIT,
        ]
    )
    _run(["git", "-C", str(lts_root), "checkout", "-q", "FETCH_HEAD"])
    if not (fc_dir / ".git").is_dir():
        fc_dir.mkdir(parents=True, exist_ok=True)
        _run(["git", "init", "-q", str(fc_dir)])
        _run(["git", "-C", str(fc_dir), "remote", "add", "origin", FC_REPO])
    _run(["git", "-C", str(fc_dir), "fetch", "-q", "--depth", "1", "origin", FC_COMMIT])
    _run(["git", "-C", str(fc_dir), "checkout", "-q", "FETCH_HEAD"])
    _run([str(lake), "exe", "cache", "get"], cwd=fc_dir)
    _run([str(lake), "build", *FC_SHARED_LIBRARIES], cwd=fc_dir, timeout_s=7200)
    return inspect_workspace(lts_root, fc_dir)
