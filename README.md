# Chicago Health Map scientific pipeline

This Python 3.12 package provides reproducible scientific pipelines and a command-line
interface for Chicago Health Map data.

## Development

Install the locked environment and inspect the CLI:

```bash
uv sync
uv run chicagohealthmap --help
uv run pytest
```

Raw source snapshots and derived data remain local and are excluded from version control.
EHR measures are diagnosed proportions among observed adults (ages 18 and older), not
population prevalence estimates.

## Offline Phase 4 rebuild

The public-source foundation can be rebuilt and verified from frozen local snapshots:

```bash
uv run chicagohealthmap rebuild --through-phase 4 --offline --root .
```

The command emits deterministic JSON with gate status, public row counts, schema hashes,
and provenance hashes. It is fail-closed: `--offline` is required, network rebuilds are
not authorized, and missing prerequisites exit nonzero.

Current gate interpretation:

- Gate 2 is open pending investigator evidence screening and novelty review.
- Gate 3 is closed because the first-party export has zero semantically verified
  positions and zero analysis-usable tables.
- Gate 4 passes only for the public-source acquisition/provenance foundation. It
  does not authorize case promotion, first-party analytic use, confirmatory
  modeling, Results prose, or manuscript claims.
