# Technical authority ledger

## 2026-07-14 — strict pipe ingestion and Parquet publication

- **Authority attempt:** Ref MCP was queried for version-specific pandas and PyArrow
  documentation. The request failed with `OAuth authorization required`; no Ref result
  was used.
- **Official fallback:** pandas 3.0.4 `read_csv` API documentation,
  <https://pandas.pydata.org/docs/reference/api/pandas.read_csv.html>, accessed
  2026-07-14. The relevant contract is explicit header/name handling, declared dtypes,
  a literal missing-value vocabulary with default NA recognition disabled, strict UTF-8
  decoding, and errors for malformed rows. The implementation uses a smaller standard-
  library parser with those same fail-closed rules because it must attach exact one-based
  source-row provenance before dataframe construction.
- **Official fallback:** Apache Arrow Python v24 Parquet guide,
  <https://arrow.apache.org/docs/python/parquet.html>, accessed 2026-07-14. The adopted
  contract is `Table.from_pandas(..., preserve_index=False)` followed by
  `pyarrow.parquet.write_table`, only after complete parsing and key validation.
- **Installed runtime:** pandas 3.0.3 and PyArrow 25.0.0. The official pages available
  during the fallback lookup did not exactly match both installed versions, so adopted
  calls are limited to stable documented interfaces and are exercised against the
  installed versions by unit tests.
- **Decision supported:** preserve string identifiers, accept only literal `\N` as
  missing, reject malformed UTF-8/rows/typed values, add source provenance, and publish
  Parquet only after validation.
- **Affected code:** `src/chicagohealthmap/ingest/pipe.py`,
  `tests/unit/ingest/test_pipe.py`.

The Ref failure is retained as research-tool provenance rather than silently replacing
the requested authority source.
