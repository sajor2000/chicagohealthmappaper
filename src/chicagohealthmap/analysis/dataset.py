"""Build the frozen Chicago case-study analytic dataset."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd  # type: ignore[import-untyped]

DATASET_ID = "chicago_case_studies_analytic"
FIRST_PARTY_SNAPSHOT = Path("sources/first_party/capricorn/snapshots/2026-05-27")
FIRST_PARTY_ORIGINAL = FIRST_PARTY_SNAPSHOT / "original"
COMMUNITY_FACT_TABLE = "fact_community_area_condition_stats.text"
TRACT_FACT_TABLE = "fact_tract_condition_stats.text"
COMMUNITY_DIM_TABLE = "dim_community_areas.text"
TRACT_DIM_TABLE = "dim_census_tracts.text"
COMMUNITY_RELIABILITY_TABLE = "dim_community_area_reliability_crosswalk.text"
TRACT_RELIABILITY_TABLE = "dim_tract_reliability_crosswalk.text"


@dataclass(frozen=True, slots=True)
class AnalyticDatasetArtifacts:
    """Paths written by the analytic dataset builder."""

    parquet_path: Path
    csv_path: Path
    schema_path: Path
    lineage_path: Path
    manifest_path: Path


class AnalyticDatasetError(ValueError):
    """Raised when the analytic dataset cannot be built reproducibly."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_pipe(path: Path, expected_fields: int) -> list[list[str]]:
    if not path.is_file():
        raise AnalyticDatasetError(f"required first-party table is missing: {path}")
    rows: list[list[str]] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        for row in csv.reader(handle, delimiter="|"):
            if not row or not any(value.strip() for value in row):
                continue
            if len(row) != expected_fields:
                raise AnalyticDatasetError(
                    f"{path.name} expected {expected_fields} fields, observed {len(row)}"
                )
            rows.append([value.strip() for value in row])
    return rows


def _text(row: list[str], position: int) -> str | None:
    value = row[position - 1].strip()
    return value or None


def _number(value: str | None) -> float | None:
    if value is None:
        return None
    normalized = value.replace(",", "").strip()
    if normalized in {"", "N/A", "NA", "<10"}:
        return None
    try:
        return float(normalized)
    except ValueError:
        return None


def _integer(value: str | None) -> int | None:
    number = _number(value)
    if number is None:
        return None
    return int(number)


def _condition_id(label: str) -> str:
    return label.strip().lower().replace(" ", "_")


def _condition_family(condition_id: str) -> str:
    if condition_id.startswith("diabetes_"):
        return "diabetes"
    return condition_id


def _community_area_id(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.startswith("1714000-"):
        text = text.rsplit("-", maxsplit=1)[-1]
    try:
        number = int(float(text))
    except ValueError:
        return text.zfill(2) if text.isdigit() else text
    return f"{number:02d}"


def _case_id(condition_id: str) -> str | None:
    if condition_id in {
        "hypertension",
        "diabetes_with_complication",
        "diabetes_without_complication",
    }:
        return "cardiometabolic_bundle"
    if condition_id == "copd":
        return "respiratory_copd"
    return None


def _community_dimension(root: Path) -> pd.DataFrame:
    rows = _read_pipe(root / FIRST_PARTY_ORIGINAL / COMMUNITY_DIM_TABLE, 17)
    records = [
        {
            "geography_id": _community_area_id(_text(row, 1)),
            "geography_name_source": _text(row, 2),
        }
        for row in rows
    ]
    return pd.DataFrame.from_records(records).drop_duplicates("geography_id")


def _community_reliability(root: Path) -> pd.DataFrame:
    return _reliability_crosswalk(root, COMMUNITY_RELIABILITY_TABLE)


def _tract_reliability(root: Path) -> pd.DataFrame:
    return _reliability_crosswalk(root, TRACT_RELIABILITY_TABLE)


def _reliability_crosswalk(root: Path, table: str) -> pd.DataFrame:
    rows = _read_pipe(root / FIRST_PARTY_ORIGINAL / table, 7)
    is_community = table == COMMUNITY_RELIABILITY_TABLE
    records = [
        {
            "geography_id": _community_area_id(_text(row, 1)) if is_community else _text(row, 1),
            "capture_rate": _number(_text(row, 2)),
            "reliability_tier": _text(row, 3),
            "equity_alignment_label": _text(row, 4),
            "combined_reliability_label": _text(row, 5),
            "public_reliability_description": _text(row, 6),
        }
        for row in rows
    ]
    return pd.DataFrame.from_records(records).drop_duplicates("geography_id")


def _optional_parquet(root: Path, relative: str) -> pd.DataFrame:
    path = root / relative
    if not path.is_file():
        return pd.DataFrame()
    return pd.read_parquet(path)


def _community_geometry(root: Path) -> pd.DataFrame:
    data = _optional_parquet(root, "data/processed/public/chicago_community_areas_current.parquet")
    required = {"geography_id", "community_area_name", "geometry_wkt"}
    if data.empty or not required.issubset(data.columns):
        return pd.DataFrame(columns=["geography_id", "community_area_name", "geometry_wkt"])
    output = data[list(required)].copy()
    output["geography_id"] = output["geography_id"].map(_community_area_id)
    return output.drop_duplicates("geography_id")


def _tract_geometry(root: Path) -> pd.DataFrame:
    data = _optional_parquet(root, "data/processed/public/census_tiger_2024_tract.parquet")
    required = {"geography_id", "geometry_wkt"}
    if data.empty or not required.issubset(data.columns):
        return pd.DataFrame(columns=["geography_id", "geometry_wkt"])
    columns = ["geography_id", "geometry_wkt"]
    output = data[columns].astype({"geography_id": "string"}).drop_duplicates("geography_id")
    return output


def _tract_community_overlay(root: Path) -> pd.DataFrame:
    data = _optional_parquet(root, "data/processed/public/tract_community_overlay_2024.parquet")
    required = {
        "geography_id",
        "community_area_id",
        "weight",
        "covered_fraction",
        "is_crossing_tract",
        "is_sliver",
    }
    optional = {
        "source_id",
        "snapshot_id",
        "boundary_source_id",
        "boundary_snapshot_id",
        "tract_vintage",
    }
    if data.empty or not required.issubset(data.columns):
        return pd.DataFrame(
            columns=[
                "geography_id",
                "community_area_id",
                "community_area_ids",
                "community_area_weights_json",
                "max_community_area_weight",
                "covered_fraction",
                "is_crossing_tract",
                "is_sliver",
                "overlay_row_count",
                "tract_community_linkage_source_id",
                "tract_community_linkage_snapshot_id",
                "community_area_boundary_source_id",
                "community_area_boundary_snapshot_id",
                "tract_community_linkage_method",
                "tract_community_linkage_role",
                "disease_value_derivation",
                "tract_vintage",
            ]
        )
    data = data[list(required | (optional & set(data.columns)))].copy()
    data["geography_id"] = data["geography_id"].astype("string")
    data["community_area_id"] = data["community_area_id"].map(_community_area_id)
    data["weight"] = pd.to_numeric(data["weight"], errors="coerce")
    data["covered_fraction"] = pd.to_numeric(data["covered_fraction"], errors="coerce")
    data = data.sort_values(
        ["geography_id", "weight", "community_area_id"], ascending=[True, False, True]
    )
    records: list[dict[str, Any]] = []
    for geography_id, group in data.groupby("geography_id", sort=True):
        weights = {
            str(row.community_area_id): float(row.weight)
            for row in group.itertuples()
            if pd.notna(row.weight)
        }
        records.append(
            {
                "geography_id": str(geography_id),
                "community_area_id": str(group.iloc[0]["community_area_id"]),
                "community_area_ids": ";".join(group["community_area_id"].astype(str).tolist()),
                "community_area_weights_json": json.dumps(weights, sort_keys=True),
                "max_community_area_weight": (
                    float(group["weight"].max()) if group["weight"].notna().any() else None
                ),
                "covered_fraction": (
                    float(group["covered_fraction"].max())
                    if group["covered_fraction"].notna().any()
                    else None
                ),
                "is_crossing_tract": bool(group["is_crossing_tract"].fillna(False).any()),
                "is_sliver": bool(group["is_sliver"].fillna(False).any()),
                "overlay_row_count": int(len(group)),
                "tract_community_linkage_source_id": _first_group_value(
                    group, "source_id", "tract_community_overlay_2024"
                ),
                "tract_community_linkage_snapshot_id": _first_group_value(
                    group, "snapshot_id", "tract_community_overlay_2024"
                ),
                "community_area_boundary_source_id": _first_group_value(
                    group, "boundary_source_id", "chicago_community_areas_current"
                ),
                "community_area_boundary_snapshot_id": _first_group_value(
                    group, "boundary_snapshot_id", "chicago_community_areas_current"
                ),
                "tract_community_linkage_method": "projected_polygon_intersection_area_weight",
                "tract_community_linkage_role": (
                    "geographic_linkage_metadata_only_not_disease_interpolation"
                ),
                "disease_value_derivation": "direct_first_party_export_not_interpolated",
                "tract_vintage": _first_group_value(group, "tract_vintage", "2024"),
            }
        )
    return pd.DataFrame.from_records(records)


def _first_group_value(group: pd.DataFrame, column: str, default: str) -> str:
    if column not in group.columns:
        return default
    values = group[column].dropna().astype(str)
    if values.empty:
        return default
    return values.iloc[0]


def _health_atlas_measure(root: Path, relative: str, prefix: str) -> pd.DataFrame:
    data = _optional_parquet(root, relative)
    required = {"geography_id", "time_period", "estimate", "standard_error"}
    if data.empty or not required.issubset(data.columns):
        return pd.DataFrame(columns=["geography_id", f"{prefix}_time_period"])
    renamed = data.rename(
        columns={
            "time_period": f"{prefix}_time_period",
            "estimate": f"{prefix}_estimate",
            "standard_error": f"{prefix}_standard_error",
        }
    )
    renamed["geography_id"] = renamed["geography_id"].map(_community_area_id)
    return renamed[
        [
            "geography_id",
            f"{prefix}_time_period",
            f"{prefix}_estimate",
            f"{prefix}_standard_error",
        ]
    ].drop_duplicates(["geography_id", f"{prefix}_time_period"])


def _latest_period_by_geography(data: pd.DataFrame, period_column: str) -> pd.DataFrame:
    if data.empty:
        return data
    ordered = data.assign(_period_sort=data[period_column].astype("string"))
    ordered = ordered.sort_values(["geography_id", "_period_sort"])
    return ordered.drop_duplicates("geography_id", keep="last").drop(columns="_period_sort")


def _places_measure_id(condition_id: str) -> str | None:
    if condition_id == "hypertension":
        return "bphigh_crudeprev"
    if condition_id.startswith("diabetes_"):
        return "diabetes_crudeprev"
    if condition_id == "copd":
        return "copd_crudeprev"
    return None


def _places_comparators(root: Path) -> pd.DataFrame:
    data = _optional_parquet(root, "data/processed/public/cdc_places_current_tract.parquet")
    required = {
        "geography_id",
        "time_period",
        "measure_id",
        "measure_type",
        "model_based_estimate",
        "confidence_interval",
    }
    columns = [
        "geography_id",
        "public_comparator_measure_id",
        "public_comparator_time_period",
        "public_comparator_measure_type",
        "public_comparator_estimate",
        "public_comparator_confidence_interval",
    ]
    if data.empty or not required.issubset(data.columns):
        return pd.DataFrame(columns=columns)
    renamed = data.rename(
        columns={
            "measure_id": "public_comparator_measure_id",
            "time_period": "public_comparator_time_period",
            "measure_type": "public_comparator_measure_type",
            "model_based_estimate": "public_comparator_estimate",
            "confidence_interval": "public_comparator_confidence_interval",
        }
    )
    renamed["geography_id"] = renamed["geography_id"].astype("string")
    return renamed[columns].drop_duplicates(["geography_id", "public_comparator_measure_id"])


def _suppression_reason(numerator: int | None, measure: float | None) -> str | None:
    if numerator is not None and numerator < 10:
        return "count_less_than_10"
    if numerator is None or measure is None:
        return "source_measure_unavailable"
    return None


def _case_fact_records(
    root: Path,
    source_id: str,
    snapshot_id: str,
    table: str,
    geography_type: str,
    geography_level_role: str,
) -> pd.DataFrame:
    rows = _read_pipe(root / FIRST_PARTY_ORIGINAL / table, 67)
    records: list[dict[str, Any]] = []
    for row in rows:
        condition_label = _text(row, 4)
        if condition_label is None:
            continue
        condition_id = _condition_id(condition_label)
        case_id = _case_id(condition_id)
        if case_id is None:
            continue
        numerator = _integer(_text(row, 5))
        measure = _number(_text(row, 45))
        reason = _suppression_reason(numerator, measure)
        source_geography_id = _text(row, 2)
        geography_id = (
            _community_area_id(source_geography_id)
            if geography_type == "chicago_community_area"
            else source_geography_id
        )
        records.append(
            {
                "source_id": source_id,
                "snapshot_id": snapshot_id,
                "source_table": table,
                "source_record_id": _text(row, 1),
                "geography_type": geography_type,
                "source_geography_id": source_geography_id,
                "geography_id": geography_id,
                "geography_level_role": geography_level_role,
                "time_period": _text(row, 3),
                "condition_id": condition_id,
                "source_condition_label": condition_label,
                "condition_label": condition_label,
                "condition_family": _condition_family(condition_id),
                "case_id": case_id,
                "numerator": numerator,
                "denominator": _integer(_text(row, 25)),
                "denominator_status": "guarded_source_position_25",
                "published_measure_name": "source_published_condition_measure",
                "published_measure_value": measure,
                "published_measure_unit": "source_percent_or_rate",
                "suppression_flag": reason is not None,
                "suppression_reason": reason,
                "source_position_contract": (
                    "S4 accepted positions: geography=2, year=3, condition=4, "
                    "numerator=5, guarded denominator=25, published measure=45"
                ),
                "sap_variable_role": "case_study_exposure_or_descriptive_measure",
            }
        )
    return pd.DataFrame.from_records(records)


def _source_manifest(root: Path) -> dict[str, Any]:
    path = root / FIRST_PARTY_SNAPSHOT / "manifest.json"
    if not path.is_file():
        raise AnalyticDatasetError(f"required snapshot manifest is missing: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise AnalyticDatasetError("first-party snapshot manifest must be a JSON object")
    return payload


def _schema(dataset: pd.DataFrame) -> dict[str, Any]:
    return {
        "dataset_id": DATASET_ID,
        "schema_version": 1,
        "grain": "geography_type-geography_id-period-condition",
        "primary_key": ["geography_type", "geography_id", "time_period", "condition_id"],
        "columns": [
            {
                "name": column,
                "dtype": str(dataset[column].dtype),
                "nullable": bool(dataset[column].isna().any()),
            }
            for column in dataset.columns
        ],
    }


def _lineage_rows(columns: list[str]) -> list[dict[str, str]]:
    first_party = {
        "source_id",
        "snapshot_id",
        "source_table",
        "source_record_id",
        "source_geography_id",
        "geography_id",
        "time_period",
        "condition_id",
        "source_condition_label",
        "condition_label",
        "condition_family",
        "case_id",
        "numerator",
        "denominator",
        "published_measure_value",
        "suppression_flag",
    }
    rows: list[dict[str, str]] = []
    for column in columns:
        if column == "disease_value_derivation":
            source_table = "analysis_dataset_builder"
            note = (
                "Audit label: disease values remain direct first-party exports, not interpolated."
            )
        elif column in first_party:
            source_table = "condition fact tables"
            note = "Mapped from S4 accepted first-party condition-stat positions."
        elif column in {"capture_rate", "reliability_tier", "public_reliability_description"}:
            source_table = "reliability crosswalk tables"
            note = "Mapped from S4 accepted reliability crosswalk positions."
        elif column in {"community_area_name", "geometry_wkt"}:
            source_table = "chicago_community_areas_current.parquet"
            note = "Public City of Chicago community-area boundary snapshot."
        elif (
            column.startswith("community_area_")
            or column.startswith("tract_community_")
            or column
            in {
                "is_crossing_tract",
                "is_sliver",
                "overlay_row_count",
                "linkage_method",
                "linkage_role",
            }
        ):
            source_table = "tract_community_overlay_2024.parquet"
            note = (
                "Geographic linkage metadata only; disease values are not interpolated "
                "or derived from this overlay."
            )
        elif column.startswith("public_comparator_"):
            source_table = "cdc_places_current_tract.parquet"
            note = "CDC PLACES tract comparator for concordance/discordance summaries."
        else:
            source_table = "derived_or_optional_public_context"
            note = "Derived audit field or optional public comparator context."
        rows.append(
            {
                "column": column,
                "source_table": source_table,
                "source_position": "see source_position_contract",
                "audit_note": note,
            }
        )
    return rows


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_chicago_case_study_dataset(root: Path, output_dir: Path) -> AnalyticDatasetArtifacts:
    """Build one frozen, notebook-ready analytic dataset for the approved case studies."""

    root = root.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    source_manifest = _source_manifest(root)
    source_id = str(source_manifest.get("source_id", "capricorn_chicagohealthmap_export"))
    snapshot_id = str(source_manifest.get("snapshot_id", "capricorn_chicagohealthmap_snapshot"))

    community = _case_fact_records(
        root,
        source_id=source_id,
        snapshot_id=snapshot_id,
        table=COMMUNITY_FACT_TABLE,
        geography_type="chicago_community_area",
        geography_level_role="primary_case_study_frame",
    )
    tract = _case_fact_records(
        root,
        source_id=source_id,
        snapshot_id=snapshot_id,
        table=TRACT_FACT_TABLE,
        geography_type="census_tract",
        geography_level_role="sensitivity_spatial_heterogeneity",
    )
    overlay = _tract_community_overlay(root)
    if not tract.empty:
        tract = tract.merge(overlay, on="geography_id", how="inner")
    community["community_area_id"] = community["geography_id"]
    community["community_area_ids"] = community["geography_id"]
    community["community_area_weights_json"] = None
    community["max_community_area_weight"] = None
    community["covered_fraction"] = None
    community["is_crossing_tract"] = False
    community["is_sliver"] = False
    community["overlay_row_count"] = 1
    community["tract_community_linkage_source_id"] = None
    community["tract_community_linkage_snapshot_id"] = None
    community["community_area_boundary_source_id"] = "chicago_community_areas_current"
    community["community_area_boundary_snapshot_id"] = None
    community["tract_community_linkage_method"] = "not_applicable_direct_community_area_export"
    community["tract_community_linkage_role"] = "not_applicable_primary_direct_export"
    community["disease_value_derivation"] = "direct_first_party_export_not_interpolated"
    community["tract_vintage"] = None
    dataset = pd.concat([community, tract], ignore_index=True, sort=False)
    if dataset.empty:
        raise AnalyticDatasetError("no approved Chicago case-study condition rows were found")
    community_context = (
        _community_dimension(root)
        .merge(_community_reliability(root), on="geography_id", how="left")
        .merge(_community_geometry(root), on="geography_id", how="left")
    )
    tract_context = (
        _tract_reliability(root)
        .merge(_tract_geometry(root), on="geography_id", how="left")
        .assign(community_area_name=None, geography_name_source=None)
    )
    context = pd.concat([community_context, tract_context], ignore_index=True, sort=False)
    dataset = dataset.merge(context, on="geography_id", how="left")

    life_expectancy = _health_atlas_measure(
        root,
        "data/processed/public/chicago_health_atlas_life_expectancy.parquet",
        "life_expectancy",
    )
    mortality = _latest_period_by_geography(
        _health_atlas_measure(
            root,
            "data/processed/public/chicago_health_atlas_mortality.parquet",
            "mortality",
        ),
        "mortality_time_period",
    )
    dataset = dataset.merge(
        life_expectancy,
        left_on=["geography_id", "time_period"],
        right_on=["geography_id", "life_expectancy_time_period"],
        how="left",
    )
    dataset = dataset.merge(mortality, on="geography_id", how="left")
    dataset["public_comparator_measure_id"] = dataset["condition_id"].map(_places_measure_id)
    dataset = dataset.merge(
        _places_comparators(root),
        on=["geography_id", "public_comparator_measure_id"],
        how="left",
    )
    dataset["public_comparator_source"] = (
        dataset["public_comparator_estimate"]
        .notna()
        .map({True: "CDC PLACES tract model-based estimate", False: None})
    )
    dataset["public_comparator_role"] = (
        dataset["public_comparator_estimate"]
        .notna()
        .map({True: "tract_concordance_discordance_comparator", False: None})
    )
    dataset["public_comparator_note"] = (
        dataset["public_comparator_measure_id"]
        .notna()
        .map(
            {
                True: (
                    "Comparator construct differs from EHR-diagnosed observed-adult measure; "
                    "use for concordance/discordance, not validation accuracy."
                ),
                False: None,
            }
        )
    )
    dataset["geography_name"] = dataset["community_area_name"].fillna(
        dataset["geography_name_source"]
    )
    dataset.loc[dataset["geography_name"].isna(), "geography_name"] = dataset.loc[
        dataset["geography_name"].isna(), "geography_id"
    ]
    dataset["capture_flag"] = (
        dataset["capture_rate"]
        .isna()
        .map({True: "capture_rate_missing", False: "capture_rate_available"})
    )
    dataset["reliability_flag"] = (
        dataset["reliability_tier"]
        .isna()
        .map({True: "reliability_missing", False: "reliability_available"})
    )
    dataset["linkage_method"] = dataset["tract_community_linkage_method"]
    dataset["linkage_role"] = dataset["tract_community_linkage_role"]
    dataset["analysis_frame"] = "City of Chicago community areas plus Chicago-intersecting tracts"
    dataset["source_scope"] = "six-county CAPriCORN/ChicagoHealthMap provenance retained"
    dataset["dataset_role"] = "frozen_input_for_combined_marimo_case_studies"

    ordered_columns = [
        "source_id",
        "snapshot_id",
        "source_table",
        "source_record_id",
        "geography_type",
        "geography_level_role",
        "source_geography_id",
        "geography_id",
        "geography_name",
        "community_area_id",
        "community_area_ids",
        "community_area_weights_json",
        "max_community_area_weight",
        "covered_fraction",
        "is_crossing_tract",
        "is_sliver",
        "overlay_row_count",
        "tract_community_linkage_source_id",
        "tract_community_linkage_snapshot_id",
        "community_area_boundary_source_id",
        "community_area_boundary_snapshot_id",
        "tract_community_linkage_method",
        "tract_community_linkage_role",
        "linkage_method",
        "linkage_role",
        "disease_value_derivation",
        "tract_vintage",
        "time_period",
        "condition_id",
        "source_condition_label",
        "condition_label",
        "condition_family",
        "case_id",
        "numerator",
        "denominator",
        "denominator_status",
        "published_measure_name",
        "published_measure_value",
        "published_measure_unit",
        "suppression_flag",
        "suppression_reason",
        "capture_rate",
        "capture_flag",
        "reliability_tier",
        "reliability_flag",
        "equity_alignment_label",
        "combined_reliability_label",
        "public_reliability_description",
        "life_expectancy_time_period",
        "life_expectancy_estimate",
        "life_expectancy_standard_error",
        "mortality_time_period",
        "mortality_estimate",
        "mortality_standard_error",
        "public_comparator_source",
        "public_comparator_role",
        "public_comparator_measure_id",
        "public_comparator_time_period",
        "public_comparator_measure_type",
        "public_comparator_estimate",
        "public_comparator_confidence_interval",
        "public_comparator_note",
        "geometry_wkt",
        "analysis_frame",
        "source_scope",
        "sap_variable_role",
        "source_position_contract",
        "dataset_role",
    ]
    dataset = dataset[ordered_columns].sort_values(
        ["geography_type", "geography_id", "time_period", "condition_id"], kind="mergesort"
    )
    if dataset.duplicated(["geography_type", "geography_id", "time_period", "condition_id"]).any():
        raise AnalyticDatasetError("analytic dataset primary key is not unique")

    parquet_path = output_dir / f"{DATASET_ID}.parquet"
    csv_path = output_dir / f"{DATASET_ID}.csv"
    schema_path = output_dir / f"{DATASET_ID}.schema.json"
    lineage_path = output_dir / f"{DATASET_ID}_lineage.csv"
    manifest_path = output_dir / "study_manifest.json"

    dataset.to_parquet(parquet_path, index=False)
    dataset.to_csv(csv_path, index=False)
    _write_json(schema_path, _schema(dataset))
    pd.DataFrame(_lineage_rows(list(dataset.columns))).to_csv(lineage_path, index=False)

    manifest = {
        "dataset_id": DATASET_ID,
        "created_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "grain": "geography_type-geography_id-period-condition",
        "primary_key": ["geography_type", "geography_id", "time_period", "condition_id"],
        "geography_levels": sorted(dataset["geography_type"].dropna().unique().tolist()),
        "analysis_authority": "human_approved_s5_s6_unless_catastrophic_blocker",
        "results_authorized": False,
        "row_count": int(len(dataset)),
        "condition_ids": sorted(dataset["condition_id"].dropna().unique().tolist()),
        "case_ids": sorted(dataset["case_id"].dropna().unique().tolist()),
        "source_snapshot_id": snapshot_id,
        "source_manifest_validation_status": source_manifest.get("validation_status"),
        "suppression_rule": "ChicagoHealthMap glossary: counts fewer than 10 are suppressed.",
        "city_inclusion_rule": (
            "Community-area rows use the direct 77-area ChicagoHealthMap export; tract rows are "
            "limited to direct first-party tract disease rows whose tract GEOID appears in the "
            "authoritative 2024 Chicago tract-community overlay."
        ),
        "clinical_value_rule": (
            "Disease numerators, denominators, and published measures are direct "
            "ChicagoHealthMap/CAPriCORN first-party export values. The tract-community overlay "
            "is linkage metadata only and is not used to create disease values."
        ),
        "checksums": {
            parquet_path.name: _sha256_file(parquet_path),
            csv_path.name: _sha256_file(csv_path),
            schema_path.name: _sha256_file(schema_path),
            lineage_path.name: _sha256_file(lineage_path),
        },
    }
    _write_json(manifest_path, manifest)
    return AnalyticDatasetArtifacts(
        parquet_path=parquet_path,
        csv_path=csv_path,
        schema_path=schema_path,
        lineage_path=lineage_path,
        manifest_path=manifest_path,
    )
