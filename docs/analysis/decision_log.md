# Scientific decision log

## 2026-07-14 — Gate 3 remains closed after deterministic data review

The deterministic review consumes only the frozen, disclosure-safe schema-evidence
checkpoint. It confirms 21 cataloged tables, 549 nonempty field positions, zero verified
positions, zero analysis-usable tables, and zero source rows or values read.

The evidence is insufficient to establish:

- measure naming or phenotype meaning;
- the adult denominator, numerator, or healthcare-capture semantics;
- the distinction among missing, suppressed, and observed zero cells;
- reliability measures or an analysis-ready reliability threshold; or
- whether direct or indirect age adjustment can be reconstructed.

**Decision: Gate 3 remains CLOSED.** Disease candidate scoring, analysis-ready EHR
publication, and confirmatory modeling remain blocked. The notebook does not convert an
unverified positional catalog into a semantic schema and does not treat an unevaluated
quality domain as negative evidence. Source-owner documentation and investigator review
are required before this gate can be reconsidered.

Machine-readable decision: ignored local artifact
`outputs/quality/gate_3_decision.json`, produced deterministically by
`notebooks/01_data_review.py` from `outputs/quality/ehr_quality.json`.

For reproducibility, this project-coupled notebook is executed through the locked project
environment (`pyproject.toml` and `uv.lock`) rather than a partial PEP 723 dependency
block. This is a deliberate deviation from the generic notebook-plan recommendation:
isolating marimo and pandas would omit the local `chicagohealthmap` package whose reviewed
view logic defines the decision. Notebook input and output are confined to the resolved
repository `outputs/quality` tree.
