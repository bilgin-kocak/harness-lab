"""Fetch the merged LTS proof of every pool problem and record its hash ($0; needs network).

The pool's problems are the snapshot's problems that are not value problems and had a merged
proof ``proofs/<id>.lean`` at the LTS pin. For each, this script reads the proof's git blob id
from the pinned commit's tree, fetches the missing blobs in batches (``git fetch`` of the blob
ids into the pinned checkout's object store: nothing is checked out), writes each blob to
``<out>/<blob id>.lean`` and records the blob id, size and SHA-256 in ``refs.json``.

``refs.json`` holds no proof text and is committed. The proofs are third-party files
(downloaded, so untrusted): ``<out>`` is a directory of their own, outside the repository and
outside the Lean workspace, and the scripts that read them run with ``python -I``.

Usage::

    python -I fetch_refs.py --lts-root <pinned LTS checkout> --out <dir for the proofs>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "snapshot.json"
REFS = HERE / "refs.json"
FORMAT = "harnesslab-lean-lts-refs/1"
BATCH = 250


def git(lts_root: Path, *args: str, timeout: float = 600, lazy: bool = False) -> bytes:
    env = dict(os.environ)
    if not lazy:
        env["GIT_NO_LAZY_FETCH"] = "1"  # a missing blob is an error here, never a silent fetch
    return subprocess.run(
        ["git", "-C", str(lts_root), *args],
        check=True,
        capture_output=True,
        timeout=timeout,
        env=env,
    ).stdout


def pool_ids(snapshot: dict) -> list[str]:
    return sorted(
        p["id"] for p in snapshot["problems"] if p["lts_proof_at_pin"] and not p["value_problem"]
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--lts-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)

    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    head = git(args.lts_root, "rev-parse", "HEAD").decode().strip()
    if head != snapshot["lts_commit"]:
        print(
            f"LTS checkout at {head}, the snapshot is at {snapshot['lts_commit']}", file=sys.stderr
        )
        return 2
    ids = pool_ids(snapshot)
    blob_of: dict[str, str] = {}
    for line in git(args.lts_root, "ls-tree", "HEAD", "proofs/").decode("utf-8").splitlines():
        meta, name = line.split("\t", 1)
        mode, kind, oid = meta.split()
        if kind == "blob" and name.startswith("proofs/") and name.endswith(".lean"):
            blob_of[name[len("proofs/") : -len(".lean")]] = oid
    missing_ids = [i for i in ids if i not in blob_of]
    if missing_ids:
        print(f"no merged proof in the tree for {missing_ids[:5]}", file=sys.stderr)
        return 2

    args.out.mkdir(parents=True, exist_ok=True)
    wanted = sorted({blob_of[i] for i in ids})
    absent = []
    for oid in wanted:
        try:
            git(args.lts_root, "cat-file", "-e", oid, timeout=30)
        except subprocess.CalledProcessError:
            absent.append(oid)
    for start in range(0, len(absent), BATCH):
        chunk = absent[start : start + BATCH]
        git(
            args.lts_root,
            "-c",
            "fetch.negotiationAlgorithm=noop",
            "fetch",
            "--no-tags",
            "--no-write-fetch-head",
            "--filter=blob:none",
            "origin",
            *chunk,
            lazy=True,
        )
        print(f"fetched {start + len(chunk)}/{len(absent)} blobs", flush=True)

    refs = {}
    for pid in ids:
        oid = blob_of[pid]
        raw = git(args.lts_root, "cat-file", "blob", oid, timeout=60)
        if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != oid:
            print(f"{pid}: blob {oid} does not hash to its id", file=sys.stderr)
            return 2
        (args.out / f"{oid}.lean").write_bytes(raw)
        refs[pid] = {"blob": oid, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    out = {
        "format": FORMAT,
        "lts_commit": head,
        "snapshot_sha256": hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest(),
        "proofs": refs,
    }
    REFS.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(refs)} merged proofs recorded in {REFS.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
