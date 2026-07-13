# ChicagoHealthMap Scientific Analysis Pipeline Design

**Date:** 2026-07-13  
**Primary journal target:** JAMA Health Forum, Original Investigation  
**Population:** Adults aged 18 years or older  
**Primary geography:** City of Chicago census tracts and 77 community areas  
**Primary period:** 2022-2024, with 2019 as a pre-pandemic baseline and 2020-2021 treated as a temporal disruption period

## 1. Objective

Build a reproducible Python and marimo analysis pipeline that converts the current ChicagoHealthMap/CAPriCORN exports into a scientifically auditable urban chronic-disease surveillance resource. The proposed original investigation will evaluate whether multisystem EHR-derived diagnosed proportions reveal small-area patterns associated with life-expectancy inequities and potentially useful for FQHC and community-based-organization planning.

The pipeline will support two prespecified case studies:

1. **Cardiometabolic burden:** hypertension and diabetes without documented complication, analyzed jointly and separately.
2. **Respiratory burden:** chronic obstructive pulmonary disease.

Heart failure, cerebrovascular disease/stroke, and drug use disorder will remain secondary checks rather than additional primary case studies.

## 2. Scientific Positioning

The EHR measure is an **EHR-diagnosed proportion among observed adults**, not population prevalence. The numerator is the exported number of adults with the specified diagnosis, and the denominator is the exported adult denominator shared by conditions within each geography-year. The resource reflects diagnosis, care access, coding, participating-system capture, and the underlying burden of disease.

All analyses are ecological, associational, and hypothesis-generating. Manuscript and notebook language must not claim that the selected conditions cause or drive the life-expectancy gap. Permitted language includes “associated with,” “spatially aligned with,” “correlated with,” and “identified areas where measures were discordant.”

The main novelty is not another disease map. It is a reproducible framework that:

- documents a multisystem EHR surveillance resource;
- quantifies coverage, reliability, suppression, and representativeness;
- triangulates EHR-diagnosed proportions with independent public-health measures;
- identifies concordant and discordant small-area patterns;
- shows how reliability-qualified information can guide local hypothesis generation and resource-planning conversations; and
- can be adapted by other cities with clinical data research networks.

## 3. Design Decisions Supported by the Current Data Review

The current export contains six years, 39 conditions, 77 community areas, and more than 342,000 tract-condition records. The three primary targets were selected because they jointly maximize scientific relevance, external comparability, and actionability.

- Hypertension has the strongest tract-level coverage and provides a stable small-area cardiometabolic signal.
- Diabetes is completely available at the community-area level and sufficiently available at the tract level to examine overlap and divergence from hypertension.
- COPD is nearly complete at the community-area level and aligns strongly with independent respiratory and mortality indicators, although tract-level small-cell suppression is more extensive.

The released age-specific numerators cannot support direct age standardization for all three targets. Suppressed age cells are represented as zeros or otherwise lack enough information for reconstruction, especially for COPD. Consequently:

- exported overall diagnosed proportions are the primary EHR measures;
- area-level age composition is included as a covariate in adjusted ecological models;
- direct age-standardized estimates are used only if an authorized source supplies unsuppressed age-stratum aggregates or verified precomputed adjusted estimates; and
- age-specific descriptive results are limited to cells that meet the source disclosure rules.

## 4. Analytical Architecture

The project will use a layered architecture. Immutable source snapshots feed tested ingestion and validation modules. Those modules produce analysis-ready Parquet tables. Thin marimo notebooks call reusable package functions and display decisions, diagnostics, tables, maps, and model results. Notebook cells will not contain hidden data-cleaning logic that is absent from the tested Python package.

```text
immutable source snapshots
        |
        v
schema-aware ingestion --> provenance + quality reports
        |
        v
analysis-ready Parquet tables
        |
        +--> data-review marimo notebook
        +--> case-study selection marimo notebook
        +--> cardiometabolic marimo notebook
        +--> COPD marimo notebook
        +--> manuscript-output marimo notebook
```

### Proposed project structure

```text
ChicagoHealthMap-Data V1/
├── README.md
├── pyproject.toml
├── uv.lock
├── config/
│   ├── analysis.yml
│   └── source_registry.yml
├── docs/
│   ├── analysis/
│   │   ├── statistical_analysis_plan.md
│   │   ├── data_dictionary.md
│   │   └── decision_log.md
│   ├── methods/
│   │   ├── chicagohealthmap_methods.md
│   │   ├── research_tools.md
│   │   └── visual_style.md
│   └── superpowers/
│       ├── specs/
│       └── plans/
├── sources/
│   ├── first_party/
│   │   ├── capricorn/snapshots/2026-05-27/original/
│   │   └── chicagohealthmap/snapshots/2026-07-13/
│   │       ├── original/
│   │       └── extracted/
│   └── public/
│       ├── chicago_health_atlas/
│       ├── census_acs/
│       ├── cdc_places/
│       ├── cdc_atsdr_svi/
│       └── hrsa/
├── data/
│   ├── interim/
│   └── processed/
├── src/chicagohealthmap/
│   ├── config.py
│   ├── schemas.py
│   ├── ingest.py
│   ├── provenance.py
│   ├── quality.py
│   ├── measures.py
│   ├── geography.py
│   ├── external.py
│   ├── selection.py
│   ├── models.py
│   ├── tables.py
│   ├── figures.py
│   ├── style.py
│   └── manuscript.py
├── notebooks/
│   ├── 01_data_review.py
│   ├── 02_case_study_selection.py
│   ├── 03_cardiometabolic_case_study.py
│   ├── 04_copd_case_study.py
│   └── 05_manuscript_outputs.py
├── outputs/
│   ├── quality/
│   ├── tables/
│   ├── figures/
│   ├── models/
│   └── manuscript/
└── tests/
```

## 5. Source Preservation and Provenance

The existing pipe-delimited `.text` files will be moved without byte modification into the dated CAPriCORN snapshot. Before and after the move, SHA-256 checksums will be compared. The two supplied website scrape archives will be copied into the dated ChicagoHealthMap snapshot, extracted without overwriting either archive, and checksummed.

Every source snapshot will include a machine-readable manifest recording:

- source name and owner;
- acquisition date and original path or URL;
- file name, byte size, SHA-256 checksum, and row count where applicable;
- observed delimiter, field count, and encoding;
- geographic and temporal coverage;
- privacy and suppression notes; and
- known methodological ambiguities.

Public external sources will be cached as dated, immutable downloads. Acquisition code will never silently replace a prior snapshot. Processed tables will retain source-snapshot identifiers.

## 6. Data Ingestion and Quality Gates

Explicit schemas will be defined for every first-party table. Ingestion must fail with a clear error when a file has an unexpected field count, duplicate primary key, invalid year, invalid geography identifier, nonnumeric count, denominator below a numerator, or diagnosed proportion materially inconsistent with numerator divided by denominator.

The quality report will include:

- file inventory, checksums, dimensions, and schema results;
- unique-key and referential-integrity results;
- years, geographies, conditions, sources, and active-status domains;
- missingness and suppression patterns by condition, year, and geography;
- numerator, denominator, and diagnosed-proportion consistency;
- confirmation that condition denominators are shared within geography-year;
- subgroup denominator and numerator reconciliation diagnostics;
- capture and reliability distributions;
- demographic-representation flags;
- tract and community-area analytic coverage for each candidate condition; and
- discrepancies between exported fields and the archived website methods.

Suppressed zero values will not be interpreted as true absence. Until the export convention is documented, the pipeline will expose a `zero_or_suppressed` state and exclude those cells from analyses requiring known positive counts. No imputation of suppressed disease counts will be used in primary descriptive estimates.

## 7. External Public Data

The pipeline will support dated acquisition and harmonization of:

- Chicago Health Atlas life expectancy, cause-specific mortality, and relevant chronic-disease indicators;
- Census American Community Survey adult population and age, race/ethnicity, poverty, income, education, and insurance measures;
- CDC PLACES hypertension, diabetes, COPD, and related health measures;
- CDC/ATSDR Social Vulnerability Index themes;
- HRSA health-center and service-delivery locations; and
- other City of Chicago service-location data when source definitions and dates are adequate.

External variables will be joined only after confirming geography vintages. Crosswalks, boundary mismatches, and area-weighted transformations will be documented. Community-area analyses will not be created by naively assigning a tract to an area when a tract crosses a boundary.

### Research retrieval stack

The methods and novelty review will deliberately triangulate four complementary retrieval systems:

- **PubMed MCP** for reproducible NCBI searches, PubMed identifiers, metadata, and related-article discovery;
- **Paperclip** for full-text biomedical reading and claim-level citation verification;
- **Tavily MCP** for current web discovery, extraction, crawling, and site mapping beyond the biomedical literature; and
- **Ref Context MCP** for token-efficient retrieval of current technical and API documentation.

Search dates, exact queries, source restrictions, result identifiers, screening decisions, and cited records will be preserved in `docs/methods/research_tools.md` or machine-readable companion files. PubMed and Paperclip remain authoritative for biomedical claims. Tavily complements rather than replaces database searching, and Ref is used for software and API documentation rather than epidemiologic evidence.

## 8. Case-Study Selection Framework

The case-study selection notebook will score the six prespecified candidates—hypertension, diabetes, COPD, heart failure, stroke, and drug use disorder—using criteria fixed before outcome modeling:

1. community-area and tract analytic coverage;
2. stability across 2022-2024;
3. availability of independent comparator measures;
4. association with life expectancy and aligned cause-specific mortality;
5. actionability for FQHCs and CBOs;
6. phenotype interpretability and coding sensitivity; and
7. novelty without overclaiming.

The notebook will reproduce the selection of hypertension, diabetes, and COPD while showing why the other candidates were not promoted. It will not optimize the targets solely on the largest observed correlation.

## 9. Statistical Analysis Plan Framework

The full statistical analysis plan will be finalized after the data-quality and source-harmonization notebooks have run, but before confirmatory case-study models are fit. The plan will be versioned in `docs/analysis/statistical_analysis_plan.md`, and later deviations will be logged.

### Primary units and periods

- Community-area/year is the primary unit for comparative association models because disclosure-compliant data are nearly complete.
- Census tract/year is used for higher-resolution descriptive and reliability-qualified targeting analyses.
- The primary period is a pooled or repeated-measures analysis of 2022-2024.
- Year 2019 is the pre-pandemic baseline.
- Years 2020-2021 enter through period indicators and sensitivity analyses, not as the main contemporary estimate.

### Primary measures

- Hypertension diagnosed proportion.
- Diabetes-without-complication diagnosed proportion.
- COPD diagnosed proportion.
- Community-area life expectancy and aligned cause-specific mortality outcomes from public sources.

### Adjustment domains

Models will account for adult age composition, socioeconomic conditions, racialized neighborhood composition as a marker of structural context rather than biological risk, insurance/access measures, EHR capture, source reliability, calendar year, and spatial dependence. Covariates will be chosen from a documented conceptual model rather than univariable significance screening.

### Analysis sequence

1. Describe resource coverage, suppression, capture, and representativeness.
2. Map three-year EHR-diagnosed proportions with reliability information.
3. Quantify temporal stability and pandemic-period disruption.
4. Triangulate EHR measures with CDC PLACES and Chicago Health Atlas measures.
5. Estimate unadjusted and adjusted ecological associations with life expectancy and aligned mortality.
6. Identify prespecified concordance and discordance patterns.
7. Overlay FQHC and service locations for an explicitly descriptive planning demonstration.
8. Run sensitivity analyses for reliability thresholds, year definitions, spatial dependence, and influential areas.

Discordance categories will require directional agreement across prespecified measures and uncertainty/reliability thresholds. They will be labeled as planning hypotheses, not proof of underdiagnosis or unmet need.

## 10. Marimo Notebook Design

Each notebook will be a valid marimo Python script with PEP 723 dependency metadata, explicit reactive dependencies, and a deterministic script mode.

- `01_data_review.py` presents the inventory, schemas, denominators, suppression, reliability, and demographic-representation results.
- `02_case_study_selection.py` applies the prespecified candidate rubric and records the scientific selection decision.
- `03_cardiometabolic_case_study.py` compares hypertension and diabetes overlap, divergence, temporal stability, external concordance, and life-expectancy associations.
- `04_copd_case_study.py` evaluates respiratory patterns, external concordance, mortality alignment, and appropriate geographic-resolution limits.
- `05_manuscript_outputs.py` assembles only frozen, analysis-approved tables and figures; it does not refit models with different options.

Widgets will control display choices such as year, condition, geography, and reliability threshold. Script mode will use prespecified defaults and execute without waiting for interaction. Heavy logic will remain in `src/chicagohealthmap/` so it can be unit-tested independently.

### Official marimo skill routing

The implementation will use the official `marimo-team/skills` installation under `~/.agents/skills` without copying those skills into the repository.

- `marimo-notebook` governs notebook structure, PEP 723 metadata, reactive cells, script mode, and `marimo check`.
- `marimo-batch` governs typed CLI parameters and reproducible noninteractive runs after the user approves the configurable parameters.
- `implement-paper` informs the focused scientific narrative and interactive explanation once the analysis is frozen.
- `anywidget-generator` is used only if standard marimo controls cannot express a scientifically useful map or linked-selection interaction.
- `auto-paper-demo` and `implement-paper-auto` are reserved for a separate dissemination demo, not the confirmatory analysis notebook.
- `add-molab-badge` is used only after a public GitHub remote exists and disclosure-safe notebook sessions have been exported.
- `wasm-compatibility` is run only for notebooks intended for browser-only Molab/WASM execution; full local analysis notebooks may legitimately remain non-WASM because they read local protected data and use geospatial libraries.
- `jupyter-to-marimo` and `streamlit-to-marimo` activate only if a legacy `.ipynb` or Streamlit application is introduced. They are not used to manufacture an unnecessary conversion step.

## 11. JAMA Health Forum Visual Output Contract

Great Tables will be the canonical rendering layer for analytical tables in marimo, HTML review artifacts, and PDF previews. The underlying table data and formatting metadata will remain structured so the same values can be exported as editable Word tables and Excel supplemental tables. Main-manuscript tables will never be submitted as PNG or other image files.

### Table requirements

- Titles will be descriptive phrases of 10 to 15 words whenever feasible.
- Primary comparisons will read horizontally across columns, with at least 2 columns.
- Counts and percentages will appear together as `No. (%)`; percentages will include numerators and denominators when required for interpretation.
- Estimates will include prespecified uncertainty, such as SD, IQR, or 95% CI.
- Missing, unavailable, inapplicable, and suppressed values will use explicit labels rather than blank cells or numeric zeros.
- Table footnotes will use superscript letters and will define abbreviations, suppression, nonadditivity, denominators, and reasons totals may differ.
- Notebook previews will use a restrained white-background style, Arial-compatible sans serif typography, 10- to 12-point-equivalent body text, single spacing, and minimal rules.
- Editable DOCX tables will be appended to the manuscript file; eTables may additionally be written to a single structured Excel workbook with a table-of-contents sheet.

### Figure requirements

- Figures will be limited to results necessary to support the paper and will not duplicate tables.
- Titles and legends will be stored separately from the plot and will use brief 10- to 15-word descriptive titles when feasible.
- Every axis will be labeled; continuous axes will include units.
- Point estimates will use markers with uncertainty intervals rather than bars. Ratio estimates will display untransformed values on logarithmic axes.
- Bars will be limited to frequencies or rates and will start at zero. Pie charts, 3-dimensional graphs, and stacked bars will not be used.
- Symbols, line types, colors, reliability categories, suppression, and missingness will be defined in the legend.
- Color choices will be color-vision-deficiency aware and distinguishable in grayscale. Maps will use perceptually ordered scales and visually distinct missing/suppressed categories.
- Composite figures will contain no more than 4 panels unless scientifically justified.
- Publication candidates will be exported as editable vector PDF files, with high-resolution PNG previews for review. The pipeline will preserve the code and source data needed for journal graphics staff to recreate the figures.
- The visual system is a submission-ready approximation of JAMA Network conventions, not a claim to reproduce the journal's internal proprietary color palette. Accepted figures are recreated by JAMA Network graphics staff.

The exact style tokens, Great Tables helper functions, figure theme, export dimensions, and examples will be documented in `docs/methods/visual_style.md` and implemented centrally in `src/chicagohealthmap/style.py`, `tables.py`, and `figures.py`.

This contract is grounded in the [JAMA Health Forum Instructions for Authors](https://jamanetwork.com/journals/jama-health-forum/pages/instructions-for-authors), the [JAMA Network Technical Requirements for Figures](https://jamanetwork.com/DocumentLibrary/InstructionsForAuthors/TechnicalRequirementsforFigures.pdf), and the official [Great Tables documentation](https://posit-dev.github.io/great-tables/), all accessed July 13, 2026.

## 12. Testing and Verification

Development will follow test-driven implementation. Tests will cover:

- schema and delimiter detection;
- exact field mapping for fact and dimension tables;
- ratio and denominator invariants;
- suppression-state classification;
- candidate coverage summaries;
- geography and year filters;
- immutable snapshot checksums;
- external-source manifest validation;
- deterministic case-study scores;
- model-input construction without outcome leakage;
- expected notebook output artifacts;
- Great Tables output with explicit missing/suppression labels, denominators, uncertainty, and footnotes;
- editable DOCX/XLSX table exports that preserve values from the canonical table data; and
- figure-style checks for axis labels, units, uncertainty, panel counts, prohibited chart types, and vector export.

Completion requires all of the following fresh checks:

```bash
uv run pytest -q
uv run marimo check notebooks/*.py
uv run notebooks/01_data_review.py
uv run notebooks/02_case_study_selection.py
uv run notebooks/03_cardiometabolic_case_study.py
uv run notebooks/04_copd_case_study.py
uv run notebooks/05_manuscript_outputs.py
```

The pipeline will also be rerun after deleting `data/interim/`, `data/processed/`, and generated outputs to demonstrate that all derived artifacts can be rebuilt from preserved sources.

## 13. Error Handling and Scientific Stop Rules

The pipeline will stop rather than silently continue when:

- a source checksum changes unexpectedly;
- a schema or primary-key assertion fails;
- a denominator definition changes across conditions within geography-year;
- geography vintages cannot be reconciled reproducibly;
- an external source lacks a usable date or definition;
- a model includes suppressed cells as known zeros; or
- notebook and frozen-model specifications disagree;
- a manuscript table is reduced to an image-only artifact; or
- a primary figure omits uncertainty, units, or a definition for suppression/reliability encoding.

Scientific outputs will be withheld when effective coverage is inadequate under the prespecified reliability rule. The notebook will display the reason for withholding instead of returning a blank map or a misleading zero.

## 14. Deliverables and Success Criteria

The implementation is successful when it produces:

1. immutable, checksummed first-party snapshots and source manifests;
2. an explicit data dictionary and methods discrepancy log;
3. tested analysis-ready tables for adults aged 18 years or older;
4. a reproducible data-quality report;
5. a transparent six-candidate selection notebook supporting the three chosen targets;
6. a reviewed and versioned statistical analysis plan;
7. marimo notebooks for the cardiometabolic and COPD case studies;
8. Great Tables review artifacts plus editable JAMA-compatible Word/Excel tables;
9. publication-quality, source-traceable vector figures within JAMA Health Forum limits; and
10. a clean scripted rebuild with passing tests and marimo validation.

The first implementation cycle will build the preservation, ingestion, quality, and selection layers. Confirmatory case-study modeling will begin only after the resulting data review and statistical analysis plan are reviewed.
