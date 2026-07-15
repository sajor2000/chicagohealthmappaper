from __future__ import annotations

import pandas as pd
import pytest

from chicagohealthmap.analysis.case_studies import (
    CaseStudyAnalysisError,
    build_primary_community_frame,
    build_tract_concordance_frame,
    summarize_concordance,
    summarize_dataset_shape,
    validate_analytic_dataset,
)


def _row(
    geography_type: str,
    geography_id: str,
    year: str,
    condition_id: str,
    numerator: int,
    denominator: int,
    measure: float,
) -> dict[str, object]:
    condition_family = "diabetes" if condition_id.startswith("diabetes_") else condition_id
    comparator_measure = {
        "hypertension": "bphigh_crudeprev",
        "copd": "copd_crudeprev",
    }.get(condition_id, "diabetes_crudeprev")
    return {
        "geography_type": geography_type,
        "geography_id": geography_id,
        "time_period": year,
        "condition_id": condition_id,
        "source_condition_label": condition_id,
        "geography_name": f"Area {geography_id}",
        "condition_family": condition_family,
        "case_id": "cardiometabolic_bundle",
        "numerator": numerator,
        "denominator": denominator,
        "published_measure_value": measure,
        "life_expectancy_estimate": 75.0 + int(year) - 2022
        if geography_type == "chicago_community_area"
        else None,
        "public_comparator_estimate": 20.0 if geography_type == "census_tract" else None,
        "public_comparator_role": "tract_concordance_discordance_comparator"
        if geography_type == "census_tract"
        else None,
        "public_comparator_measure_id": comparator_measure,
        "suppression_flag": numerator < 10,
        "capture_rate": 0.5,
        "reliability_flag": "reliability_available",
        "source_position_contract": "S4",
    }


def _dataset() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for year in ["2022", "2023", "2024"]:
        rows.extend(
            [
                _row("chicago_community_area", "01", year, "hypertension", 100, 1000, 10.0),
                _row(
                    "chicago_community_area",
                    "01",
                    year,
                    "diabetes_with_complication",
                    30,
                    1000,
                    3.0,
                ),
                _row(
                    "chicago_community_area",
                    "01",
                    year,
                    "diabetes_without_complication",
                    70,
                    1000,
                    7.0,
                ),
                _row("chicago_community_area", "01", year, "copd", 50, 1000, 5.0),
                _row("census_tract", "17031010100", year, "hypertension", 20, 100, 20.0),
                _row(
                    "census_tract",
                    "17031010100",
                    year,
                    "diabetes_with_complication",
                    4,
                    100,
                    4.0,
                ),
                _row(
                    "census_tract",
                    "17031010100",
                    year,
                    "diabetes_without_complication",
                    6,
                    100,
                    6.0,
                ),
                _row("census_tract", "17031010100", year, "copd", 8, 100, 8.0),
            ]
        )
    return pd.DataFrame(rows)


def test_validate_analytic_dataset_rejects_duplicate_primary_key() -> None:
    dataset = pd.concat([_dataset(), _dataset().iloc[[0]]], ignore_index=True)

    with pytest.raises(CaseStudyAnalysisError, match="duplicate keys"):
        validate_analytic_dataset(dataset)


def test_build_primary_community_frame_sums_contemporary_exposures() -> None:
    frame = build_primary_community_frame(_dataset())

    assert len(frame) == 1
    row = frame.iloc[0]
    assert row["life_expectancy_years_complete"] == 3
    assert bool(row["primary_model_complete"]) is True
    assert row["hypertension_ehr_percent_2022_2024"] == pytest.approx(10.0)
    assert row["diabetes_ehr_percent_2022_2024"] == pytest.approx(10.0)
    assert row["copd_ehr_percent_2022_2024"] == pytest.approx(5.0)


def test_build_tract_concordance_frame_and_summary() -> None:
    frame = build_tract_concordance_frame(_dataset())
    summary = summarize_concordance(frame)

    assert set(frame["condition_id"]) == {"copd", "diabetes", "hypertension"}
    assert set(frame["annual_rows"]) == {3}
    diabetes = frame.loc[frame["condition_id"] == "diabetes"].iloc[0]
    assert diabetes["source_condition_label"] == "diabetes_combined_components"
    assert diabetes["ehr_percent_mean_2022_2024"] == pytest.approx(10.0)
    assert "spearman_r" in set(summary.columns)
    assert summary["rows"].sum() == 3


def test_summarize_dataset_shape_is_human_readable() -> None:
    summary = summarize_dataset_shape(_dataset())

    assert {"geography_type", "condition_id", "rows", "geographies", "years"}.issubset(
        summary.columns
    )
