"""The tasks: Left to Solve's catalogue problems, frozen as a snapshot with a hash per problem.

The source of truth is the pinned LTS checkout: ``data/catalog.json`` (the problems, their
formal-conjectures declaration and module, their kind: ``warmup``, ``known`` or ``open``) and
``data/placeholders.json`` (problems that ask for a value). The live site (``/api/problems``)
changes every few minutes; the catalogue at a pinned commit does not, and it is what the checker
itself reads.

A **snapshot** lists every catalogue problem with metadata and hashes only: no problem text, so
nothing under the sources' licences (OEIS and MathOverflow texts are CC BY-SA, erdosproblems.com
texts belong to their authors) is copied into a study. Per problem it records the SHA-256 of the
formal-conjectures source file that states it, whether LTS already had a merged proof of it at
the pinned commit, and an entry hash that becomes the task's ``content_hash``.

A **split** names the snapshot (path and SHA-256) and lists ``dev`` and ``held_out`` problems with
their entry hashes. :func:`load_split` refuses a split whose snapshot or entries changed.

At run time a task carries the formal-conjectures source (read from the pinned checkout and
hash-checked) and the catalogue's title and informal statement (from the pinned catalogue), which
the prover shows the model.

Version 1 covers catalogue problems whose answer the checker decides alone: a problem with a
placeholder (a value question, which LTS accepts only after a person reviews the answer) is
refused. Reductions, their steps and LTS-written statements (``OMAStatements``) are not tasks yet.

Build a snapshot (reads the checkouts only; no network)::

    python -m harnesslab.domains.lean_lts.tasks snapshot --lts-root DIR --fc-dir DIR --out FILE
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harnesslab.study.contract import Task, canonical_json, sha256_json

from .workspace import FC_COMMIT, LEAN_TOOLCHAIN, LTS_COMMIT, MATHLIB_REV, sha256_file

SNAPSHOT_FORMAT = "harnesslab-lean-lts-snapshot/1"
SPLIT_FORMAT = "harnesslab-lean-lts-split/1"
ENTRY_KEYS = (
    "id",
    "decl",
    "module",
    "file",
    "line",
    "kind",
    "value_problem",
    "lts_proof_at_pin",
    "source_sha256",
)


def entry_hash(entry: dict[str, Any]) -> str:
    return sha256_json({key: entry[key] for key in ENTRY_KEYS})


def _merged_proof_ids(lts_root: Path) -> set[str] | None:
    """Ids with ``proofs/<id>.lean`` at the checkout's commit (git tree names: no blob fetch)."""
    try:
        result = subprocess.run(
            ["git", "-C", str(lts_root), "ls-tree", "--name-only", "HEAD", "proofs/"],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    ids = set()
    for line in result.stdout.splitlines():
        name = line.strip()
        if name.startswith("proofs/") and name.endswith(".lean"):
            ids.add(name[len("proofs/") : -len(".lean")])
    return ids


def build_snapshot(lts_root: Path, fc_dir: Path) -> dict[str, Any]:
    """The snapshot of every catalogue problem at the checkouts' pinned commits."""
    catalog_path = lts_root / "data" / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    if catalog["meta"]["upstreamCommit"] != FC_COMMIT:
        raise ValueError(f"the catalogue pins {catalog['meta']['upstreamCommit']}, not {FC_COMMIT}")
    placeholders = json.loads((lts_root / "data" / "placeholders.json").read_text(encoding="utf-8"))
    merged = _merged_proof_ids(lts_root)
    source_hashes: dict[str, str] = {}
    problems = []
    for item in catalog["problems"]:
        rel = str(item["file"])
        if rel not in source_hashes:
            path = (fc_dir / rel).resolve()
            if not path.is_relative_to(fc_dir.resolve()):
                raise ValueError(f"{item['id']}: {rel} is outside formal-conjectures")
            source_hashes[rel] = sha256_file(path)
        entry = {
            "id": str(item["id"]),
            "decl": str(item["decl"]),
            "module": str(item["module"]),
            "file": rel,
            "line": int(item["line"]),
            "kind": str(item["kind"]),
            "value_problem": item["id"] in placeholders,
            "lts_proof_at_pin": None if merged is None else item["id"] in merged,
            "source_sha256": source_hashes[rel],
        }
        entry["sha256"] = entry_hash(entry)
        problems.append(entry)
    ids = [p["id"] for p in problems]
    if len(set(ids)) != len(ids):
        raise ValueError("the catalogue lists a problem twice")
    return {
        "format": SNAPSHOT_FORMAT,
        "lts_commit": LTS_COMMIT,
        "fc_commit": FC_COMMIT,
        "lean_toolchain": LEAN_TOOLCHAIN,
        "mathlib_rev": MATHLIB_REV,
        "catalog_sha256": sha256_file(catalog_path),
        "counts": {
            kind: sum(1 for p in problems if p["kind"] == kind)
            for kind in sorted({p["kind"] for p in problems})
        },
        "problems": problems,
    }


def write_snapshot(snapshot: dict[str, Any], path: Path) -> str:
    text = json.dumps(snapshot, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SplitEntry:
    id: str
    role: str  # "dev" or "held_out"
    entry: dict[str, Any]  # the snapshot entry


def load_split(path: Path) -> tuple[dict[str, SplitEntry], dict[str, Any], dict[str, Any]]:
    """``(entries by id, split data, snapshot)``; raises if a hash or a pin does not match."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != SPLIT_FORMAT:
        raise ValueError(f"{path}: format {data.get('format')!r}, expected {SPLIT_FORMAT!r}")
    ref = data.get("snapshot") or {}
    snapshot_path = (path.parent / str(ref.get("file", ""))).resolve()
    raw = snapshot_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ref.get("sha256"):
        raise ValueError(f"{snapshot_path}: SHA-256 does not match the split file")
    snapshot = json.loads(raw.decode("utf-8"))
    if snapshot.get("format") != SNAPSHOT_FORMAT:
        raise ValueError(f"{snapshot_path}: format {snapshot.get('format')!r}")
    for key, want in (("lts_commit", LTS_COMMIT), ("fc_commit", FC_COMMIT)):
        if snapshot.get(key) != want:
            raise ValueError(f"{snapshot_path}: {key} {snapshot.get(key)}, pinned {want}")
    by_id = {p["id"]: p for p in snapshot["problems"]}
    entries: dict[str, SplitEntry] = {}
    for role in ("dev", "held_out"):
        for item in data.get(role) or []:
            task_id = str(item["id"])
            if task_id in entries:
                raise ValueError(f"{path}: {task_id} is listed twice")
            entry = by_id.get(task_id)
            if entry is None:
                raise ValueError(f"{path}: {task_id} is not in the snapshot")
            if entry_hash(entry) != entry["sha256"] or entry["sha256"] != item.get("sha256"):
                raise ValueError(f"{path}: {task_id} does not match its snapshot entry hash")
            entries[task_id] = SplitEntry(task_id, role, entry)
    return entries, data, snapshot


def catalogue_texts(lts_root: Path) -> dict[str, dict[str, str]]:
    """Title and informal statement per problem id, from the pinned catalogue."""
    catalog = json.loads((lts_root / "data" / "catalog.json").read_text(encoding="utf-8"))
    return {
        str(p["id"]): {
            "title": str(p.get("title") or ""),
            "statement": str(p.get("statement") or ""),
        }
        for p in catalog["problems"]
    }


def make_task(split_entry: SplitEntry, fc_dir: Path, texts: dict[str, str]) -> Task:
    """The task of one split entry: its formal-conjectures source, hash-checked."""
    entry = split_entry.entry
    if entry["value_problem"]:
        raise ValueError(
            f"{entry['id']} asks for a value (a person reviews the answer on LTS): "
            "not supported in this version"
        )
    path = (fc_dir / entry["file"]).resolve()
    if not path.is_relative_to(fc_dir.resolve()):
        raise ValueError(f"{entry['file']} is outside formal-conjectures")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["source_sha256"]:
        raise ValueError(f"{entry['file']}: SHA-256 does not match the snapshot")
    return Task(
        id=entry["id"],
        content_hash=entry["sha256"],
        data={
            **{key: entry[key] for key in ENTRY_KEYS},
            "source": raw.decode("utf-8"),
            "title": texts.get("title", ""),
            "informal": texts.get("statement", ""),
        },
        tags=(split_entry.role, entry["kind"]),
    )


def task_entry(task: Task) -> dict[str, Any]:
    """The snapshot entry inside a task, after checking it still hashes to ``content_hash``."""
    entry = {key: task.data.get(key) for key in ENTRY_KEYS}
    if entry_hash(entry) != task.content_hash:
        raise ValueError(f"task {task.id}: its data does not match its content hash")
    source = task.data.get("source")
    if not isinstance(source, str) or (
        hashlib.sha256(source.encode("utf-8")).hexdigest() != entry["source_sha256"]
    ):
        raise ValueError(f"task {task.id}: the source does not match its hash")
    return entry


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m harnesslab.domains.lean_lts.tasks")
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot", help="write the catalogue snapshot (no network)")
    snap.add_argument("--lts-root", type=Path, required=True)
    snap.add_argument("--fc-dir", type=Path, required=True)
    snap.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    snapshot = build_snapshot(args.lts_root, args.fc_dir)
    digest = write_snapshot(snapshot, args.out)
    print(canonical_json({"out": str(args.out), "sha256": digest, "counts": snapshot["counts"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
