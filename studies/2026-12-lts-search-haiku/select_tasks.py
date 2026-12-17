"""Choose the dev and held-out problems of the study, before any model output ($0).

Every rule here is fixed in REGISTRATION.md; this script is the only source of task ids.

Pool (from snapshot.json, the pinned catalogue and the pinned formal-conjectures sources):

1. problems that are not value problems and had a merged LTS proof at the pin (refs.json);
2. whole formal-conjectures files are dropped when they import another FormalConjectures module
   (the prompt shows one file), are over MAX_FILE_BYTES, or state a self-check control problem;
3. a problem is eligible only if its merged proof is at most MAX_REF_BYTES long.

One problem per file: the eligible problem with the smallest ``sha256(f"{SEED}:problem:{id}")``
represents its file, and the file's stratum is that problem's kind (warmup, known, open). The
other eligible problems of the file of the same kind are its alternates, in the same hash order.
The '(Lean)' flag (the catalogue's ``erdosState`` contains ``(Lean)``) is recorded as a covariate.

Quotas: HELD_OUT_N and DEV_N split over the strata in proportion to their file counts (largest
remainder). Within a stratum, files are ranked by ``sha256(f"{SEED}:file:{path}")``. Walking the
ranking, a file takes its first candidate (representative, then alternates) whose reference
check (refcheck.json) passed the registered limits; held-out quotas are filled first, then dev
quotas from the rest of the walk. A dev candidate whose prompt names a held-out declaration is
skipped (the adapter's audit_split rule). A stratum that runs out of validated files leaves its
missing slots to the known stratum (the largest), whose walk goes on. Smoke problems are three
dev problems, chosen from reference data only.

Usage (run with the study's environment, ``python -I``)::

    python -I select_tasks.py plan --depth 1.15  # candidates.json: what refcheck.py checks
    python -I select_tasks.py split --needed-out <file>   # split.json, or the ids to check first
    python -I select_tasks.py split --check       # split.json reproduces from the inputs
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from harnesslab.domains.lean_lts import prompts
from harnesslab.domains.lean_lts.tasks import SPLIT_FORMAT, entry_hash
from harnesslab.domains.lean_lts.workspace import (
    CONTROL_PROOFS,
    default_fc_dir,
    default_lts_root,
    sha256_file,
)

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "snapshot.json"
REFS = HERE / "refs.json"
REFCHECK = HERE / "refcheck.json"
CANDIDATES = HERE / "candidates.json"
SPLIT = HERE / "split.json"

SEED = 20261218
HELD_OUT_N = 240
DEV_N = 48
MAX_FILE_BYTES = 20_000
MAX_REF_BYTES = 60_000
# The reference check must pass with these limits (measured with two checks running at once).
REF_MAX_CHECK_S = 150.0
REF_MAX_PEAK_MB = 2_500.0
REF_MAX_BUILD_LAP_S = 30.0
IMPORT = re.compile(r"^(?:(?:public|meta|private)\s+)*import\s+(\S+)", re.M)


def h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_inputs(lts_root: Path, fc_dir: Path) -> dict[str, Any]:
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    refs = json.loads(REFS.read_text(encoding="utf-8"))
    if refs["snapshot_sha256"] != sha256_file(SNAPSHOT):
        raise SystemExit("refs.json was made from another snapshot")
    catalog_path = lts_root / "data" / "catalog.json"
    if sha256_file(catalog_path) != snapshot["catalog_sha256"]:
        raise SystemExit(f"{catalog_path} is not the pinned catalogue")
    catalog = {
        str(p["id"]): p for p in json.loads(catalog_path.read_text(encoding="utf-8"))["problems"]
    }
    return {"snapshot": snapshot, "refs": refs["proofs"], "catalog": catalog, "fc_dir": fc_dir}


def lean_flag(item: dict[str, Any]) -> bool:
    return "(Lean)" in str(item.get("erdosState") or "")


def build_frame(inputs: dict[str, Any]) -> dict[str, Any]:
    """The funnel, the files with their candidates, the strata and the quotas."""
    snapshot, refs, fc_dir = inputs["snapshot"], inputs["refs"], inputs["fc_dir"]
    funnel: list[tuple[str, int]] = [("catalogue problems", len(snapshot["problems"]))]
    pool = [p for p in snapshot["problems"] if not p["value_problem"]]
    funnel.append(("not value problems", len(pool)))
    pool = [p for p in pool if p["lts_proof_at_pin"]]
    funnel.append(("with a merged LTS proof at the pin", len(pool)))
    if {p["id"] for p in pool} != set(refs):
        raise SystemExit("refs.json does not cover exactly the pool")

    by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in pool:
        if entry_hash(p) != p["sha256"]:
            raise SystemExit(f"{p['id']}: snapshot entry does not match its hash")
        by_file[p["file"]].append(p)
    control_files = {p["file"] for p in snapshot["problems"] if p["id"] in CONTROL_PROOFS}
    dropped: dict[str, list[str]] = {"imports": [], "size": [], "control": []}
    files: dict[str, list[dict[str, Any]]] = {}
    for path, problems in sorted(by_file.items()):
        raw = (fc_dir / path).read_bytes()
        if hashlib.sha256(raw).hexdigest() != problems[0]["source_sha256"]:
            raise SystemExit(f"{path}: source does not match the snapshot")
        imports = IMPORT.findall(raw.decode("utf-8"))
        if any(m.startswith("FormalConjectures.") for m in imports):
            dropped["imports"].append(path)
        elif len(raw) > MAX_FILE_BYTES:
            dropped["size"].append(path)
        elif path in control_files:
            dropped["control"].append(path)
        else:
            files[path] = problems
    n_left = sum(len(v) for v in files.values())
    funnel.append(
        (
            f"after dropping files that import another FormalConjectures module "
            f"({len(dropped['imports'])}), are over {MAX_FILE_BYTES:,} bytes "
            f"({len(dropped['size'])}) or state a control problem ({len(dropped['control'])})",
            n_left,
        )
    )
    eligible: dict[str, list[dict[str, Any]]] = {}
    for path, problems in files.items():
        ok = [p for p in problems if refs[p["id"]]["bytes"] <= MAX_REF_BYTES]
        if ok:
            eligible[path] = ok
    funnel.append(
        (
            f"with a merged proof of at most {MAX_REF_BYTES:,} bytes",
            sum(len(v) for v in eligible.values()),
        )
    )

    strata: dict[str, list[str]] = defaultdict(list)
    file_info: dict[str, dict[str, Any]] = {}
    for path, problems in eligible.items():
        ordered = sorted(problems, key=lambda p: h(f"{SEED}:problem:{p['id']}"))
        rep = ordered[0]
        stratum = rep["kind"]
        candidates = [p["id"] for p in ordered if p["kind"] == stratum]
        file_info[path] = {"stratum": stratum, "candidates": candidates}
        strata[stratum].append(path)
    for stratum in strata:
        strata[stratum].sort(key=lambda path: h(f"{SEED}:file:{path}"))
    funnel.append(("files (one problem each)", len(eligible)))
    sizes = {s: len(v) for s, v in sorted(strata.items())}
    return {
        "funnel": funnel,
        "dropped_files": {k: len(v) for k, v in dropped.items()},
        "files": file_info,
        "strata": dict(sorted(strata.items())),
        "quota_held_out": largest_remainder(sizes, HELD_OUT_N),
        "quota_dev": largest_remainder(sizes, DEV_N),
    }


def largest_remainder(sizes: dict[str, int], total: int) -> dict[str, int]:
    whole = sum(sizes.values())
    shares = {s: total * n / whole for s, n in sizes.items()}
    out = {s: math.floor(v) for s, v in shares.items()}
    rest = total - sum(out.values())
    for s in sorted(shares, key=lambda s: (-(shares[s] - out[s]), s))[:rest]:
        out[s] += 1
    return out


def reference_ok(record: dict[str, Any] | None) -> tuple[bool, str]:
    """Whether a refcheck.json record passes the registered limits, and why not. "not checked"
    covers a record that refcheck.py has not finished, including a machine fault it will run
    again; only a second failed build of the same module excludes for the build."""
    if record is None or "build" not in record:
        return False, "not checked"
    if not record["build"].get("ok"):
        if record.get("build_failures"):
            return False, "module build failed twice"
        return False, "not checked"
    check = record.get("check")
    if (
        check is None
        or check.get("outcome") in ("no_verdict", "error", "stuck")
        or (check.get("lts_verdict") == "fault")
    ):
        return False, "not checked"
    if check.get("status") != "pass":
        return False, f"reference {check.get('status')}: {check.get('reason', '')[:80]}"
    if check.get("check_seconds", math.inf) > REF_MAX_CHECK_S:
        return False, f"reference check over {REF_MAX_CHECK_S:g} s"
    peak = check.get("peak_rss_mb")
    if peak is None or peak > REF_MAX_PEAK_MB:
        return False, f"reference peak memory over {REF_MAX_PEAK_MB:g} MB (or not measured)"
    lap = check.get("build_lap_s")
    if lap is None or lap > REF_MAX_BUILD_LAP_S:
        return False, f"build lap over {REF_MAX_BUILD_LAP_S:g} s (module not prebuilt)"
    return True, "ok"


def cmd_plan(frame: dict[str, Any], depth: float) -> int:
    """Candidates for refcheck.py: per stratum, the first files of the ranking (enough for
    ``depth`` times the stratum's quotas), each with its representative and alternates."""
    order: list[str] = []
    for stratum, paths in frame["strata"].items():
        need = frame["quota_held_out"][stratum] + frame["quota_dev"][stratum]
        for path in paths[: math.ceil(need * depth) + 2]:
            order.extend(frame["files"][path]["candidates"][:1])
    # alternates go after every representative: they are checked only when needed
    CANDIDATES.write_text(json.dumps(order, indent=0) + "\n", encoding="utf-8")
    print(f"{len(order)} candidates written to {CANDIDATES.name}")
    return 0


def walk(
    frame: dict[str, Any], refcheck: dict[str, Any], inputs: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Assign files in rank order. Returns the split lists and the candidates that must be
    checked before the split is final (empty when it is complete).

    A candidate not checked yet counts as failed for the rest of this walk, which goes on, so one
    walk lists every candidate it could still need (they are checked together, two at a time);
    the split is written only from a walk that needed nothing."""
    records = refcheck.get("problems", {})
    needed: list[str] = []
    excluded: list[dict[str, str]] = []
    held: dict[str, list[str]] = {}
    position: dict[str, int] = {}

    def take(stratum: str, count: int, accept) -> list[str]:
        chosen: list[str] = []
        paths = frame["strata"][stratum]
        i = position.get(stratum, 0)
        while len(chosen) < count and i < len(paths):
            path = paths[i]
            picked = None
            for pid in frame["files"][path]["candidates"]:
                ok, why = reference_ok(records.get(pid))
                if why == "not checked":
                    needed.append(pid)
                    continue
                if ok and accept(pid):
                    picked = pid
                    break
                excluded.append({"id": pid, "file": path, "why": why if not ok else "dev leak"})
            if picked:
                chosen.append(picked)
            i += 1
        position[stratum] = i
        return chosen

    fill = "known"  # the stratum that takes the slots another stratum cannot fill
    order = sorted(frame["strata"], key=lambda s: s == fill)  # the fill stratum goes last
    for stratum in order:
        want = frame["quota_held_out"][stratum]
        if stratum == fill:
            want += sum(frame["quota_held_out"][s] - len(held[s]) for s in held)
        held[stratum] = take(stratum, want, lambda pid: True)
    held_ids = [pid for ids in held.values() for pid in ids]
    leak = leak_checker(held_ids, inputs)
    dev: dict[str, list[str]] = {}
    for stratum in order:
        want = frame["quota_dev"][stratum]
        if stratum == fill:
            want += sum(frame["quota_dev"][s] - len(dev[s]) for s in dev)
        dev[stratum] = take(stratum, want, lambda pid: not leak(pid))
    if needed:
        return {}, list(dict.fromkeys(needed))
    short = {}
    if sum(map(len, held.values())) < HELD_OUT_N or sum(map(len, dev.values())) < DEV_N:
        short = {s: (len(held[s]), len(dev[s])) for s in frame["strata"]}
    return {"held": held, "dev": dev, "excluded": excluded, "short": short}, []


def leak_checker(held_ids: list[str], inputs: dict[str, Any]):
    """``leak(dev_id)``: whether the dev problem's prompt names a held-out declaration (the
    same pattern as the adapter's audit_split)."""
    by_id = {p["id"]: p for p in inputs["snapshot"]["problems"]}
    patterns = [re.compile(rf"(?<![\w.']){re.escape(by_id[i]['decl'])}(?![\w'])") for i in held_ids]
    held_files = {by_id[i]["file"] for i in held_ids}

    def leak(pid: str) -> bool:
        entry = by_id[pid]
        if entry["file"] in held_files:
            return True
        item = inputs["catalog"][pid]
        data = {
            **entry,
            "source": (inputs["fc_dir"] / entry["file"]).read_text(encoding="utf-8"),
            "title": str(item.get("title") or ""),
            "informal": str(item.get("statement") or ""),
        }
        shown = prompts.problem_text(data) + "\n" + prompts.plan_text(data)
        return any(p.search(shown) for p in patterns)

    return leak


def covariates(pid: str, inputs: dict[str, Any], refcheck: dict[str, Any]) -> dict[str, Any]:
    entry = next(p for p in inputs["snapshot"]["problems"] if p["id"] == pid)
    item = inputs["catalog"][pid]
    ref = inputs["refs"][pid]
    rec = refcheck["problems"][pid]
    check = rec["check"]
    state = str(item.get("erdosState") or "")
    polarity = check.get("polarity")
    contradicts = (
        (polarity == "disproof" and entry["kind"] == "warmup")
        or (polarity == "disproof" and state.startswith(("proved", "solved")))
        or (polarity == "proof" and state.startswith("disproved"))
    )
    return {
        "id": pid,
        "sha256": entry["sha256"],
        "kind": entry["kind"],
        "lean_flag": lean_flag(item),
        "source": str(item.get("source") or ""),
        "category": str(item.get("category") or ""),
        "difficulty": item.get("difficulty"),
        "file": entry["file"],
        "ref_bytes": ref["bytes"],
        "ref_sha256": ref["sha256"],
        "ref_check_seconds": check["check_seconds"],
        "ref_peak_mb": check["peak_rss_mb"],
        "ref_polarity": polarity,
        "ref_polarity_contradicts_catalogue": contradicts,
        "ref_short": rec.get("short_reference"),
        "ref_build_lap_s": check.get("build_lap_s"),
        "ref_lean_lap_s": check.get("lean_lap_s"),
    }


def choose_smoke(dev: list[dict[str, Any]], rank: dict[str, int]) -> dict[str, str]:
    """Three dev problems, fixed from reference data: the warm-up with the shortest reference
    check (the pass path), the known problem with the longest merged proof (every round runs)
    and the top-ranked open problem (the open prompt). Ties go to the better rank."""
    warm = [d for d in dev if d["kind"] == "warmup"]
    known = [d for d in dev if d["kind"] == "known"]
    opened = [d for d in dev if d["kind"] == "open"]
    if not (warm and known and opened):
        raise SystemExit("dev lacks a warm-up, a known or an open problem for the smoke test")
    return {
        "warmup": min(warm, key=lambda d: (d["ref_check_seconds"], rank[d["id"]]))["id"],
        "known": min(known, key=lambda d: (-d["ref_bytes"], rank[d["id"]]))["id"],
        "open": min(opened, key=lambda d: rank[d["id"]])["id"],
    }


def cmd_split(
    frame: dict[str, Any], inputs: dict[str, Any], check: bool, needed_out: Path | None = None
) -> int:
    refcheck = json.loads(REFCHECK.read_text(encoding="utf-8"))
    if refcheck.get("snapshot_sha256") != sha256_file(SNAPSHOT):
        raise SystemExit("refcheck.json was made from another snapshot")
    result, needed = walk(frame, refcheck, inputs)
    if needed:
        print(f"refcheck.json lacks candidates the walk may need: {len(needed)}")
        print(json.dumps(needed))
        if needed_out is not None:  # for refcheck.py --candidates
            needed_out.write_text(json.dumps(needed, indent=0) + "\n", encoding="utf-8")
        return 1
    if result["short"]:
        print("too few validated files even after the known stratum (held, dev):", result["short"])
        return 1
    rank = {}
    for paths in frame["strata"].values():
        for i, path in enumerate(paths):
            for pid in frame["files"][path]["candidates"]:
                rank[pid] = i
    held = [covariates(pid, inputs, refcheck) for ids in result["held"].values() for pid in ids]
    dev = [covariates(pid, inputs, refcheck) for ids in result["dev"].values() for pid in ids]
    for item in held + dev:
        item["stratum"] = frame["files"][item["file"]]["stratum"]
        item["rank"] = rank[item["id"]]
    data = {
        "format": SPLIT_FORMAT,
        "snapshot": {"file": SNAPSHOT.name, "sha256": sha256_file(SNAPSHOT)},
        "selection": {
            "script": Path(__file__).name,
            "seed": SEED,
            "refs_sha256": sha256_file(REFS),
            "refcheck_sha256": sha256_file(REFCHECK),
            "funnel": frame["funnel"],
            "dropped_files": frame["dropped_files"],
            "frame_files_per_stratum": {s: len(p) for s, p in frame["strata"].items()},
            "quota_held_out": frame["quota_held_out"],
            "quota_dev": frame["quota_dev"],
            "limits": {
                "max_file_bytes": MAX_FILE_BYTES,
                "max_ref_bytes": MAX_REF_BYTES,
                "ref_max_check_s": REF_MAX_CHECK_S,
                "ref_max_peak_mb": REF_MAX_PEAK_MB,
                "ref_max_build_lap_s": REF_MAX_BUILD_LAP_S,
            },
            "excluded_while_walking": result["excluded"],
        },
        "smoke": choose_smoke(dev, rank),
        "dev": dev,
        "held_out": held,
    }
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    if check:
        same = SPLIT.exists() and SPLIT.read_text(encoding="utf-8") == text
        print("split.json reproduces" if same else "split.json DIFFERS from a fresh selection")
        return 0 if same else 1
    SPLIT.write_text(text, encoding="utf-8")
    print(f"split.json: {len(dev)} dev, {len(held)} held-out; smoke {data['smoke']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("plan", "split", "frame"))
    ap.add_argument("--depth", type=float, default=1.15)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--needed-out", type=Path, default=None, help="write the needed ids here")
    ap.add_argument(
        "--lts-root",
        type=Path,
        default=Path(os.environ.get("HARNESSLAB_LTS_ROOT") or default_lts_root()),
    )
    ap.add_argument(
        "--fc-dir", type=Path, default=Path(os.environ.get("HARNESSLAB_LTS_FC") or default_fc_dir())
    )
    args = ap.parse_args(argv)
    inputs = load_inputs(args.lts_root, args.fc_dir)
    frame = build_frame(inputs)
    if args.command == "frame":
        for step, n in frame["funnel"]:
            print(f"{n:>6}  {step}")
        for s, paths in frame["strata"].items():
            print(
                f"{s:>10}: {len(paths)} files, held-out {frame['quota_held_out'][s]}, "
                f"dev {frame['quota_dev'][s]}"
            )
        return 0
    if args.command == "plan":
        return cmd_plan(frame, args.depth)
    return cmd_split(frame, inputs, args.check, args.needed_out)


if __name__ == "__main__":
    sys.exit(main())
