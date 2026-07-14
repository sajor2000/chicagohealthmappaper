# Technical authority ledger

## 2026-07-14 — strict pipe ingestion and Parquet publication

- **Authority attempt:** Ref MCP was queried for version-specific pandas and PyArrow
  documentation. The request failed with `OAuth authorization required`; no Ref result
  was used.
- **Official fallback:** pandas `read_csv` API documentation,
  <https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html>, accessed
  2026-07-14, when the page identified itself as pandas 3.0.4. This `/docs/` URL is the
  official current-release location and therefore floats. The attempted exact-version
  path
  `https://pandas.pydata.org/pandas-docs/version/3.0.3/reference/api/pandas.read_csv.html`
  returned HTTP 404 on 2026-07-14, so a nonexistent version URL is not recorded as an
  authority. The relevant contract is explicit header/name handling, declared dtypes,
  a literal missing-value vocabulary with default NA recognition disabled, strict UTF-8
  decoding, and errors for malformed rows. The implementation uses a smaller standard-
  library parser with those same fail-closed rules because it must attach exact one-based
  source-row provenance before dataframe construction.
- **Official fallback:** Apache Arrow Python Parquet guide,
  <https://arrow.apache.org/docs/python/parquet.html>, accessed 2026-07-14. The adopted
  contract is `Table.from_pandas(..., preserve_index=False)` followed by
  `pyarrow.parquet.write_table`, only after complete parsing and key validation. The
  page identified itself as v24.0.0 and is the official current-release URL; it floats.
  The attempted installed-version path
  `https://arrow.apache.org/docs/25.0/python/parquet.html` returned HTTP 404 on
  2026-07-14 because installed PyArrow 25.0.0 was ahead of the published stable guide.
- **Installed runtime:** pandas 3.0.3 and PyArrow 25.0.0. The official pages available
  during the fallback lookup did not exactly match both installed versions, so adopted
  calls are limited to stable documented interfaces and are exercised against the
  installed versions by unit tests.
- **Decision supported:** preserve string identifiers, accept only literal `\N` as
  missing, reject malformed UTF-8/rows/typed values, add source provenance, and publish
  Parquet only after validation.
- **Local lexical contract:** floats use finite decimal/scientific notation only;
  timestamps require
  `YYYY-MM-DDTHH:MM:SS[.1-6 fractional digits](Z|±HH:MM)` and are normalized to UTC.
  This deliberately excludes Python numeric extensions, nonfinite values, date-only or
  locale-dependent timestamps, relative time words, and timestamps without a zone.
- **Affected code:** `src/chicagohealthmap/ingest/pipe.py`,
  `tests/unit/ingest/test_pipe.py`.

The Ref failure is retained as research-tool provenance rather than silently replacing
the requested authority source.

## 2026-07-14 — deterministic marimo Gate 3 review

- **Authority attempt:** Ref MCP remained unavailable because it required OAuth
  authorization; no Ref result was used.
- **Local fallback:** the installed marimo 0.23.14 CLI help and the bundled
  `marimo-notebook` and `marimo-batch` skill instructions were consulted on 2026-07-14.
  The adopted rules are a Python notebook with explicit reactive dependencies,
  `mo.app_meta().mode == "script"` for deterministic batch defaults, `mo.cli_args()` for
  optional path overrides, and `marimo check` before acceptance. The skill path was
  `/Users/jc-macbook14pro/.agents/skills/marimo-notebook/SKILL.md`; batch conventions were
  read from `/Users/jc-macbook14pro/.agents/skills/marimo-batch/SKILL.md`.
- **Decision supported:** use a thin presentation notebook that reads only the frozen
  disclosure-safe JSON checkpoint, writes a byte-stable Gate 3 decision, and runs
  unattended with repository-local defaults.
- **Documented plan/skill deviation:** Task 10 and the notebook skill recommend PEP 723
  metadata. This notebook intentionally omits it because an isolated dependency block
  listing marimo and pandas would be incomplete and misleading: the notebook imports the
  local `chicagohealthmap` package and must run against the repository code under review.
  The authoritative reproducibility contract is therefore `pyproject.toml` plus `uv.lock`,
  executed as `uv run notebooks/01_data_review.py` from the project environment. A future
  standalone distribution would require packaging the project itself, not duplicating a
  partial dependency list in the notebook.
- **I/O confinement:** both the checkpoint and decision paths must resolve strictly below
  the repository's real `outputs/quality` directory, and that directory must resolve to its
  canonical lexical absolute location. Direct external paths, the directory itself,
  repository source/raw paths, and quality-root or descendant symlink escapes fail before
  a decision is written.
- **Affected code:** `notebooks/01_data_review.py`,
  `src/chicagohealthmap/quality/views.py`,
  `tests/integration/test_data_review_notebook.py`.
