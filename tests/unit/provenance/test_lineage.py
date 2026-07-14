from pathlib import Path

import pytest

from chicagohealthmap.provenance.lineage import (
    LineageError,
    LineageRecord,
    TableFigureSource,
    verify_artifact_references,
    verify_processed_fields,
    write_provenance_reports,
)


def _lineage(field: str = "model_based_estimate") -> LineageRecord:
    return LineageRecord(
        output_dataset="cdc_places_current_tract",
        output_field=field,
        transformation_function="normalize_places",
        transformation_version="1",
        input_dataset="illinois_census_tracts.csv",
        input_field="bphigh_crudeprev",
        source_id="cdc_places_current_tract",
        snapshot_id="cdc_places_current_tract_2026-07-13",
        evidence_decision_reference="config/source_registry.yml#cdc_places_current_tract",
    )


def test_processed_fields_must_all_have_field_level_lineage() -> None:
    verify_processed_fields({"cdc_places_current_tract": {"model_based_estimate"}}, [_lineage()])
    with pytest.raises(LineageError, match="confidence_interval"):
        verify_processed_fields(
            {"cdc_places_current_tract": {"model_based_estimate", "confidence_interval"}},
            [_lineage()],
        )


def test_table_figure_sources_must_reference_registered_artifacts() -> None:
    reference = TableFigureSource(
        artifact_id="table_1", artifact_type="table", dataset_id="cdc_places_current_tract"
    )
    verify_artifact_references([reference], {"cdc_places_current_tract"})
    with pytest.raises(LineageError, match="unregistered"):
        verify_artifact_references([reference], {"other"})


def test_provenance_reports_are_deterministic(tmp_path: Path) -> None:
    paths = write_provenance_reports(
        tmp_path,
        inventory=[
            {
                "source_id": "cdc_places_current_tract",
                "snapshot_id": "cdc_places_current_tract_2026-07-13",
            }
        ],
        lineage=[_lineage()],
        artifact_sources=[],
    )
    first = {path.name: path.read_bytes() for path in paths}
    paths = write_provenance_reports(
        tmp_path,
        inventory=[
            {
                "source_id": "cdc_places_current_tract",
                "snapshot_id": "cdc_places_current_tract_2026-07-13",
            }
        ],
        lineage=[_lineage()],
        artifact_sources=[],
    )
    assert {path.name: path.read_bytes() for path in paths} == first
    assert {path.name for path in paths} == {
        "data_source_inventory.csv",
        "variable_lineage.csv",
        "table_figure_sources.csv",
    }
