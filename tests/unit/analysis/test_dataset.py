from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.analysis.dataset import build_chicago_case_study_dataset


def _write_pipe(path: Path, rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join("|".join("" if value is None else str(value) for value in row) for row in rows)
        + "\n",
        encoding="utf-8",
    )


def _condition_row(
    record_id: int,
    geography_id: int,
    year: int,
    condition: str,
    numerator: int,
    denominator: int,
    measure: float,
) -> list[object]:
    row: list[object] = [""] * 67
    row[0] = record_id
    row[1] = geography_id
    row[2] = year
    row[3] = condition
    row[4] = numerator
    row[24] = denominator
    row[44] = measure
    return row


def _make_fixture_root(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    source = root / "sources/first_party/capricorn/snapshots/2026-05-27/original"
    public = root / "data/processed/public"
    source.mkdir(parents=True)
    public.mkdir(parents=True)

    _write_pipe(
        source / "fact_community_area_condition_stats.text",
        [
            _condition_row(1, 1, 2024, "hypertension", 120, 1000, 12.0),
            _condition_row(2, 1, 2024, "diabetes_with_complication", 8, 1000, 0.8),
            _condition_row(3, 1, 2024, "diabetes_without_complication", 55, 1000, 5.5),
            _condition_row(4, 1, 2024, "COPD", 42, 1000, 4.2),
            _condition_row(5, 1, 2024, "asthma", 99, 1000, 9.9),
        ],
    )
    _write_pipe(
        source / "fact_tract_condition_stats.text",
        [
            _condition_row(11, "17031010100", 2024, "hypertension", 7, 100, 7.0),
            _condition_row(12, "17031010100", 2024, "diabetes_with_complication", 4, 100, 4.0),
            _condition_row(13, "17031010100", 2024, "diabetes_without_complication", 11, 100, 11.0),
            _condition_row(14, "17031010100", 2024, "COPD", 3, 100, 3.0),
            _condition_row(15, "17031999900", 2024, "hypertension", 99, 100, 99.0),
        ],
    )
    _write_pipe(source / "dim_community_areas.text", [[1, "Rogers Park"] + [""] * 15])
    _write_pipe(
        source / "dim_community_area_reliability_crosswalk.text",
        [[1, 0.21, "usable", "aligned", "usable_aligned", "Public reliability note", ""]],
    )
    _write_pipe(
        source / "dim_tract_reliability_crosswalk.text",
        [["17031010100", 0.08, "guarded", "imbalanced", "guarded_imbalanced", "Tract note", ""]],
    )
    (root / "sources/first_party/capricorn/snapshots/2026-05-27/manifest.json").parent.mkdir(
        parents=True, exist_ok=True
    )
    (root / "sources/first_party/capricorn/snapshots/2026-05-27/manifest.json").write_text(
        json.dumps(
            {
                "source_id": "capricorn_chicagohealthmap_export_2026_05_27",
                "snapshot_id": "capricorn_chicagohealthmap_export_2026_05_27_2026-05-27",
                "snapshot_date": "2026-05-27",
                "validation_status": "passed",
                "files": [],
            }
        ),
        encoding="utf-8",
    )

    pd.DataFrame(
        [
            {
                "geography_id": "01",
                "community_area_name": "Rogers Park",
                "geometry_wkt": "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))",
                "source_id": "city_boundaries",
                "snapshot_id": "city_boundaries_snapshot",
            }
        ]
    ).to_parquet(public / "chicago_community_areas_current.parquet")
    pd.DataFrame(
        [
            {
                "geography_id": "17031010100",
                "community_area_id": "01",
                "weight": 0.62,
                "covered_fraction": 1.0,
                "is_crossing_tract": True,
                "is_sliver": False,
                "source_id": "tract_community_overlay_2024",
                "snapshot_id": "tract_community_overlay_2024_snapshot",
                "boundary_source_id": "chicago_community_areas_current",
                "boundary_snapshot_id": "chicago_community_areas_current_snapshot",
                "tract_vintage": "2024",
            },
            {
                "geography_id": "17031010100",
                "community_area_id": "02",
                "weight": 0.38,
                "covered_fraction": 1.0,
                "is_crossing_tract": True,
                "is_sliver": False,
                "source_id": "tract_community_overlay_2024",
                "snapshot_id": "tract_community_overlay_2024_snapshot",
                "boundary_source_id": "chicago_community_areas_current",
                "boundary_snapshot_id": "chicago_community_areas_current_snapshot",
                "tract_vintage": "2024",
            },
        ]
    ).to_parquet(public / "tract_community_overlay_2024.parquet")
    pd.DataFrame(
        [
            {
                "geography_id": "17031010100",
                "geometry_wkt": "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))",
                "tract_vintage": "2024",
            }
        ]
    ).to_parquet(public / "census_tiger_2024_tract.parquet")
    pd.DataFrame(
        [
            {
                "geography_id": "1714000-1",
                "time_period": "2024",
                "estimate": 77.2,
                "standard_error": 1.1,
            }
        ]
    ).to_parquet(public / "chicago_health_atlas_life_expectancy.parquet")
    pd.DataFrame(
        [
            {
                "geography_id": "1714000-1",
                "time_period": "2020-2024",
                "estimate": 812.0,
                "standard_error": 22.0,
            }
        ]
    ).to_parquet(public / "chicago_health_atlas_mortality.parquet")
    pd.DataFrame(
        [
            {
                "geography_id": "17031010100",
                "time_period": "2023 BRFSS / 2025 release",
                "measure_id": "bphigh_crudeprev",
                "measure_type": "model_based_estimate",
                "model_based_estimate": 25.0,
                "confidence_interval": "(20.0, 30.0)",
            },
            {
                "geography_id": "17031010100",
                "time_period": "2023 BRFSS / 2025 release",
                "measure_id": "diabetes_crudeprev",
                "measure_type": "model_based_estimate",
                "model_based_estimate": 12.0,
                "confidence_interval": "(9.0, 15.0)",
            },
            {
                "geography_id": "17031010100",
                "time_period": "2023 BRFSS / 2025 release",
                "measure_id": "copd_crudeprev",
                "measure_type": "model_based_estimate",
                "model_based_estimate": 6.0,
                "confidence_interval": "(4.0, 8.0)",
            },
        ]
    ).to_parquet(public / "cdc_places_current_tract.parquet")
    return root


def test_builder_writes_biostatistician_auditable_dataset_shape(tmp_path: Path) -> None:
    root = _make_fixture_root(tmp_path)
    output_dir = root / "outputs/frozen"

    artifacts = build_chicago_case_study_dataset(root=root, output_dir=output_dir)

    dataset = pd.read_parquet(artifacts.parquet_path)
    assert artifacts.csv_path.is_file()
    assert artifacts.schema_path.is_file()
    assert artifacts.lineage_path.is_file()
    assert artifacts.manifest_path.is_file()
    assert len(dataset) == 8
    assert set(dataset["geography_type"]) == {"chicago_community_area", "census_tract"}
    assert set(dataset["condition_id"]) == {
        "hypertension",
        "diabetes_with_complication",
        "diabetes_without_complication",
        "copd",
    }
    assert set(dataset["case_id"]) == {"cardiometabolic_bundle", "respiratory_copd"}
    assert (
        dataset.duplicated(["geography_type", "geography_id", "time_period", "condition_id"]).sum()
        == 0
    )
    assert dataset["sap_variable_role"].notna().all()
    assert dataset["source_position_contract"].str.contains("S4").all()


def test_builder_preserves_source_diabetes_labels_and_suppression_guardrail(
    tmp_path: Path,
) -> None:
    root = _make_fixture_root(tmp_path)

    artifacts = build_chicago_case_study_dataset(root=root, output_dir=root / "outputs/frozen")

    dataset = pd.read_parquet(artifacts.parquet_path)
    diabetes = dataset[dataset["condition_family"] == "diabetes"].sort_values("condition_id")
    assert diabetes["condition_id"].drop_duplicates().tolist() == [
        "diabetes_with_complication",
        "diabetes_without_complication",
    ]
    assert diabetes["condition_label"].drop_duplicates().tolist() == [
        "diabetes_with_complication",
        "diabetes_without_complication",
    ]
    suppressed = dataset.loc[
        (dataset["geography_type"] == "chicago_community_area")
        & (dataset["condition_id"] == "diabetes_with_complication")
    ].iloc[0]
    assert bool(suppressed["suppression_flag"]) is True
    assert suppressed["suppression_reason"] == "count_less_than_10"
    assert suppressed["numerator"] == 8


def test_builder_includes_census_tract_sensitivity_layer(tmp_path: Path) -> None:
    root = _make_fixture_root(tmp_path)

    artifacts = build_chicago_case_study_dataset(root=root, output_dir=root / "outputs/frozen")

    dataset = pd.read_parquet(artifacts.parquet_path)
    tracts = dataset[dataset["geography_type"] == "census_tract"]
    assert len(tracts) == 4
    assert set(tracts["geography_level_role"]) == {"sensitivity_spatial_heterogeneity"}
    assert set(tracts["community_area_id"]) == {"01"}
    assert set(tracts["community_area_ids"]) == {"01;02"}
    assert set(tracts["is_crossing_tract"]) == {True}
    assert set(tracts["overlay_row_count"]) == {2}
    assert set(tracts["tract_community_linkage_method"]) == {
        "projected_polygon_intersection_area_weight"
    }
    assert set(tracts["tract_community_linkage_source_id"]) == {"tract_community_overlay_2024"}
    assert set(tracts["tract_community_linkage_role"]) == {
        "geographic_linkage_metadata_only_not_disease_interpolation"
    }
    assert set(tracts["linkage_method"]) == {"projected_polygon_intersection_area_weight"}
    assert set(tracts["linkage_role"]) == {
        "geographic_linkage_metadata_only_not_disease_interpolation"
    }
    assert set(tracts["disease_value_derivation"]) == {"direct_first_party_export_not_interpolated"}
    assert tracts["suppression_flag"].sum() == 3
    assert set(tracts["capture_flag"]) == {"capture_rate_available"}
    assert "17031999900" not in set(dataset["source_geography_id"])


def test_builder_normalizes_public_ids_and_prejoins_comparators_for_notebook(
    tmp_path: Path,
) -> None:
    root = _make_fixture_root(tmp_path)

    artifacts = build_chicago_case_study_dataset(root=root, output_dir=root / "outputs/frozen")

    dataset = pd.read_parquet(artifacts.parquet_path)
    community = dataset[dataset["geography_type"] == "chicago_community_area"]
    tract = dataset[dataset["geography_type"] == "census_tract"]
    assert set(community["geography_id"]) == {"01"}
    assert set(community["source_geography_id"]) == {"1"}
    assert community["life_expectancy_estimate"].notna().all()
    assert community["mortality_estimate"].notna().all()
    assert tract["life_expectancy_estimate"].isna().all()
    assert tract["public_comparator_estimate"].notna().all()
    assert set(tract["public_comparator_role"]) == {"tract_concordance_discordance_comparator"}
    assert set(tract["public_comparator_measure_id"]) == {
        "bphigh_crudeprev",
        "copd_crudeprev",
        "diabetes_crudeprev",
    }


def test_builder_manifest_and_lineage_support_audit_trail(tmp_path: Path) -> None:
    root = _make_fixture_root(tmp_path)

    artifacts = build_chicago_case_study_dataset(root=root, output_dir=root / "outputs/frozen")

    manifest = json.loads(artifacts.manifest_path.read_text(encoding="utf-8"))
    schema = json.loads(artifacts.schema_path.read_text(encoding="utf-8"))
    lineage = pd.read_csv(artifacts.lineage_path)
    assert manifest["dataset_id"] == "chicago_case_studies_analytic"
    assert manifest["grain"] == "geography_type-geography_id-period-condition"
    assert manifest["primary_key"] == [
        "geography_type",
        "geography_id",
        "time_period",
        "condition_id",
    ]
    assert manifest["geography_levels"] == ["census_tract", "chicago_community_area"]
    assert manifest["analysis_authority"] == "human_approved_s5_s6_unless_catastrophic_blocker"
    assert manifest["city_inclusion_rule"] == (
        "Community-area rows use the direct 77-area ChicagoHealthMap export; tract rows are "
        "limited to direct first-party tract disease rows whose tract GEOID appears in the "
        "authoritative 2024 Chicago tract-community overlay."
    )
    assert "chicago_case_studies_analytic.parquet" in manifest["checksums"]
    assert {"column", "source_table", "source_position", "audit_note"}.issubset(lineage.columns)
    assert set(schema["primary_key"]) == {
        "geography_type",
        "geography_id",
        "time_period",
        "condition_id",
    }
    assert "source_condition_label" in {column["name"] for column in schema["columns"]}
    assert "public_comparator_role" in {column["name"] for column in schema["columns"]}
    assert "published_measure_value" in {column["name"] for column in schema["columns"]}


def test_analysis_build_dataset_cli_writes_frozen_artifacts(tmp_path: Path) -> None:
    root = _make_fixture_root(tmp_path)
    output_dir = root / "outputs/frozen"

    result = CliRunner().invoke(
        app,
        [
            "analysis",
            "build-dataset",
            "--root",
            str(root),
            "--output-dir",
            str(output_dir),
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["dataset_id"] == "chicago_case_studies_analytic"
    assert payload["row_count"] == 8
    assert (output_dir / "chicago_case_studies_analytic.parquet").is_file()
    assert (output_dir / "study_manifest.json").is_file()
