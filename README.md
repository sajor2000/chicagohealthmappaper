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
