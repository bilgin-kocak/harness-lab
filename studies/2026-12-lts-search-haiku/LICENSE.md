# Licenses of this study's files

The same split as the owner chose for the miniF2F study on 2026-12-14: MIT for the code, CC BY
4.0 for the study's other files. The owner confirms it for this study before the release
(`release/UPLOAD_STEPS.md`, step 0).

- **Code: MIT.** The `*.py` and `*.sh` files of this directory (including `release/`) and the
  harness under `src/` are under the MIT license in the repository's root `LICENSE`, except the
  bundled htmx library, which keeps its own Zero-Clause BSD license
  (`src/harnesslab/web/static/htmx.LICENSE`).
- **Everything else of this study: Creative Commons Attribution 4.0 International (CC BY 4.0),**
  https://creativecommons.org/licenses/by/4.0/. Copyright (c) 2026 Bilgin Kocak. This covers the
  registration, the configuration, the split, the plans and the freeze, the analysis output, the
  results, the report and the run logs, and the archive of the records with all text removed
  (`lts-search-haiku_records-redacted.tar.gz`, built by `release/redact_records.py`), which is not
  in git and is released with the study. For these files, this file, not the root `LICENSE`,
  gives the license.

Exceptions and what is not here:

- **Identifiers from others' sources.** The problem ids, file paths, declaration names and the
  SHA-256 of files and merged proofs refer to the formal-conjectures sources
  (https://github.com/google-deepmind/formal-conjectures, commit
  `9097e2f90e66d2f6244209cb1c07f7120d17ec53`) and to Left to Solve's code and proofs
  (https://github.com/lefttosolve2/open-math-agents, commit
  `0b985ef97b04d273e920a247a322b04b3e7d5d73`), both under the Apache License 2.0 for their code
  and Lean files. This study holds those identifiers and hashes and, in `split.json` and
  `snapshot.json`, the catalogue's per-problem labels at the pin (kind, source, category,
  difficulty, the "(Lean)" flag, whether it is a value problem, whether LTS had a proof), which
  are facts about the problems; it holds no catalogue text and no file of either source. The CC
  BY 4.0 grant covers these only as far as the owner holds rights in them; the catalogue's own
  terms are in LTS's `NOTICE`.
- **Not released at all** (`REGISTRATION.md`, section 15): the problem texts (the catalogue's
  statements come from OEIS, MathOverflow and Math StackExchange under CC BY-SA 4.0, and from
  sites such as erdosproblems.com whose authors keep their rights), the prompts as sent to the
  model (each embeds the problem's texts; the adapter's fixed templates are code under `src/`,
  released under MIT), the model's
  files, plans and replies, the transcripts, the checker's logs, and the merged proofs. The
  attempt records that hold them stay out of git (`.gitignore`) and out of the release.
- **Facts quoted from others**, such as the model's prices in `price_check.md`, stay under their
  owners' terms.
- **The rest of the repository.** A release snapshot holds the whole repository. Files outside
  this study are under the root `LICENSE` unless their folder has its own licence file, such as
  `studies/2026-11-math-feedback-haiku/LICENSE.md`, whose exceptions apply (for example its saved
  API responses in `provenance/`). The other earlier studies have no licence file of their own.
  Material from others in them, such as the miniF2F statements (MIT, from miniF2F-lean4), keeps
  its own licence.
