# Public and Curated Data Sources

Snapshot date: July 13, 2026 (America/Chicago)

This document is the human-readable companion to `sources/SOURCE_REGISTRY.yml`. The registry is authoritative for exact URLs, release identifiers, topic/table IDs, terms notes, and fallback reasons. Raw files are preserved under git-ignored `original/` directories and verified by tracked SHA-256 manifests.

## Frozen source set

| Source | Study role | Frozen release or scope | Origin and access route |
|---|---|---|---|
| Chicago Health Atlas | Life expectancy, mortality, Healthy Chicago Survey hypertension/diabetes, and COPD context | All advertised Chicago community-area periods for 10 registered topics | Chicago Health Atlas public REST API; topic metadata identify IDPH death certificates, CDPH Healthy Chicago Survey, and CDC PLACES/BRFSS as originating datasets |
| US Census ACS 5-year | Adult population and demographic, socioeconomic, insurance, employment, education, and vehicle covariates | 2019, 2022, and 2024; 8 registered detailed tables | US Census Bureau official Summary Files |
| US Census TIGER/Line | Tract geometry and boundary-vintage control | Illinois tract files for 2019, 2020, 2023, and 2024 | US Census Bureau official TIGER/Line distributions |
| CDC PLACES | External tract-level hypertension, diabetes, and COPD comparison | 2025 census-tract GIS-friendly release, Illinois subset, dataset `yjkw-uj5s` | CDC Socrata API and official measure definitions |
| CDC/ATSDR SVI | Social-vulnerability context | 2022 Illinois tract database, including the corrected file | CDC/ATSDR official download and documentation |
| HRSA health-center sites | FQHC and look-alike translation layer | Daily site file updated July 13, 2026 | HRSA/BPHC official CSV and metadata workbook |
| City of Chicago community areas | Official 77-area boundary layer | Socrata dataset `igwz-8jzy` | Chicago Data Portal GeoJSON API and metadata |
| Metopio | Curated discovery/access layer, not original producer | Unauthenticated public catalog only; authenticated catalog pending | Metopio API; subscription-visible access requires `METOPIO_API_TOKEN` |

## Required interpretation

- ChicagoHealthMap EHR values are percentages diagnosed among observed adults represented in contributing systems. They are not population prevalence.
- CDC PLACES tract estimates are model-based small-area estimates. They are not direct local survey estimates and are not interchangeable with EHR diagnosed percentages.
- Healthy Chicago Survey hypertension and diabetes values are self-reported clinician diagnoses among noninstitutionalized Chicago adults.
- ACS 5-year estimates cover 60 months; margins of error and exact release periods must be retained.
- SVI percentiles are release-specific ranks and should not be treated as an invariant longitudinal scale.
- Crude and age-adjusted measures must remain distinct.
- Missing, suppressed, unreliable, and true-zero values must remain distinct.
- Tract vintages must be matched or explicitly crosswalked before joining.

## Acquisition exception

On July 13, 2026, the Census Data API returned an HTTP-200 HTML `Missing Key` response for requests without an API key. The project therefore preserved official versioned bulk Summary Files rather than storing a locally filtered derivative as raw Census data.

## Citation rule

For every paper variable, cite the originating agency and exact dataset/release or table. If the value is accessed through Chicago Health Atlas or Metopio, also identify that platform, the extraction date, and stable topic/dataset identifiers. Do not cite an aggregator alone as the producer of Census, CDC, IDPH, CDPH, HRSA, or City of Chicago data.

## Verification artifacts

- `sources/SOURCE_REGISTRY.yml`
- `sources/public/CHECKSUMS.sha256`
- `sources/curated/metopio/CHECKSUMS.sha256`
