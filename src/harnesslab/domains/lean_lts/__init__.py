"""``lean-lts``: Left to Solve (lefttosolve.com) catalogue problems in Lean 4, an LLM prover that
writes whole files, and LTS's own checker (``tools/check.sh`` at a pinned commit) as verifier.

| Module | What it holds |
| --- | --- |
| :mod:`.adapter` | the domain adapter and :func:`create_adapter` (the registry's factory) |
| :mod:`.prover` | the system under test: the miniF2F prover in file mode, checked by LTS |
| :mod:`.checker` | runs ``tools/check.sh`` with a time limit, a memory cap and a scrubbed env |
| :mod:`.verifier` | reads LTS's verdict back and cross-checks it against the frozen task |
| :mod:`.tasks` | the catalogue snapshot (hashes only), the split, the task loader |
| :mod:`.workspace` | the pins (LTS commit, checker files, formal-conjectures, Lean, Mathlib) |
| :mod:`.prompts` | the prover's prompts |

The model client, prices and the cost-capped call loop come from :mod:`harnesslab.domains.lean`.
Importing this package imports neither the Anthropic SDK nor Lean: the SDK loads on the first
model call, and Lean runs only inside ``tools/check.sh``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def create_adapter(options: dict[str, Any], study_dir: Path, **kwargs: Any) -> Any:
    """The registry's factory (imports the adapter on first use, so ``python -m`` on a module
    of this package does not import it twice)."""
    from .adapter import create_adapter as factory

    return factory(options, study_dir, **kwargs)


__all__ = ["create_adapter"]
