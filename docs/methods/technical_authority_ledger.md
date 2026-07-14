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
