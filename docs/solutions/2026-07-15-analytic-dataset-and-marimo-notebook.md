# Analytic dataset and marimo notebook design

Date: 2026-07-15

## Problem

The study needed one auditable analytic dataset and one marimo notebook that a
biostatistician can run from top to bottom. The dataset had to support the primary
Chicago community-area case studies and a census-tract sensitivity layer without
inventing disease values from interpolation, census covariates, or shapefile logic.

## Evidence

- The first-party ChicagoHealthMap/CAPriCORN export includes direct community-area
  and census-tract condition-stat tables.
- The local S4 methods dictionary accepts ChicagoHealthMap website definitions for
  geography, capture, suppression, and source-position mappings.
- The repo contains authoritative 2024 tract-to-community-area overlay weights
  generated from projected polygon intersections between TIGER tracts and official
  Chicago community-area boundaries.
- The direct primary paper frame is the 77 City of Chicago community areas; tract
  rows are retained only when their tract GEOID appears in the authoritative Chicago
  overlay.

## Decision

Build `outputs/frozen/chicago_case_studies_analytic.*` as a long-form table with
grain:

`geography_type / geography_id / time_period / condition_id`

The dataset includes:

- direct community-area disease rows from `fact_community_area_condition_stats.text`;
- direct census-tract disease rows from `fact_tract_condition_stats.text`;
- no disease interpolation, rollup, centroid assignment, or census-derived disease
  values;
- tract-to-community-area linkage metadata from `tract_community_overlay_2024.parquet`;
- direct source labels, source geography IDs, source-position contracts, suppression
  flags, reliability/capture fields, comparator-role fields, schema JSON, lineage
  CSV, and a study manifest.

The combined marimo notebook `notebooks/02_chicago_case_studies.py` derives model
and concordance frames visibly from the frozen dataset and writes deterministic CSV
and PNG outputs under `outputs/notebooks/chicago_case_studies/`.

## Rejected alternatives

- Reconstruct community-area disease values from tract rows: rejected because direct
  community-area rows exist and the SAP prohibits replacing them with tract rollups.
- Assign tracts to community areas by centroid or guessed name: rejected because the
  authoritative overlay is available.
- Hide the 2022-2024 model-frame derivation inside helper code only: rejected; the
  notebook includes an explicit section describing the transformation.

## Verification

- Focused dataset tests: `uv run pytest tests/unit/analysis/test_dataset.py -q`.
- Dataset build: `uv run chicagohealthmap analysis build-dataset --root . --output-dir outputs/frozen`.
- Notebook checks: `uvx marimo check notebooks/02_chicago_case_studies.py` and
  `uv run notebooks/02_chicago_case_studies.py`.
- WASM audit: `docs/analysis/wasm_compatibility_case_studies.md`.

## Reusable pattern

For scientific notebooks, keep source-faithful long-form frozen data separate from
model-ready derived frames. Derived frames may be created in the notebook when the
notebook visibly documents the purpose, method, and source columns used. Geographic
crosswalks should be metadata/linkage sources unless the SAP explicitly authorizes
weighted aggregation.
