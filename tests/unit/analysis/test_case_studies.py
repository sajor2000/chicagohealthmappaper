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
        "published_measure_unit": "source_percent_or_rate",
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
                _row("census_tract", "17031010100", year, "hypertension", 20, 100, 0.20),
                _row(
                    "census_tract",
                    "17031010100",
                    year,
                    "diabetes_with_complication",
                    40,
                    100,
                    0.04,
                ),
                _row(
                    "census_tract",
                    "17031010100",
                    year,
                    "diabetes_without_complication",
                    60,
                    100,
                    0.06,
                ),
                _row("census_tract", "17031010100", year, "copd", 12, 100, 0.12),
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


def test_build_primary_community_frame_excludes_suppressed_annual_exposure() -> None:
    dataset = _dataset()
    suppressed = (
        (dataset["geography_type"] == "chicago_community_area")
        & (dataset["condition_id"] == "hypertension")
        & (dataset["time_period"] == "2023")
    )
    dataset.loc[suppressed, ["numerator", "published_measure_value"]] = [5, 0.005]
    dataset.loc[suppressed, "suppression_flag"] = True

    frame = build_primary_community_frame(dataset)

    row = frame.iloc[0]
    assert row["hypertension_numerator_sum"] == 200
    assert row["hypertension_denominator_sum"] == 2000
    assert row["hypertension_eligible_annual_rows"] == 2
    assert row["hypertension_ineligible_annual_rows"] == 1
    assert bool(row["hypertension_exposure_complete"]) is False


def test_primary_model_complete_requires_all_exposures_and_outcome_complete() -> None:
    dataset = _dataset()
    suppressed = (
        (dataset["geography_type"] == "chicago_community_area")
        & (dataset["condition_id"] == "copd")
        & (dataset["time_period"] == "2023")
    )
    dataset.loc[suppressed, "suppression_flag"] = True

    row = build_primary_community_frame(dataset).iloc[0]

    assert row["life_expectancy_years_complete"] == 3
    assert bool(row["copd_exposure_complete"]) is False
    assert bool(row["primary_model_complete"]) is False


@pytest.mark.parametrize("unavailable_reason", ["suppressed", "missing"])
def test_build_primary_community_frame_requires_both_diabetes_components_per_year(
    unavailable_reason: str,
) -> None:
    dataset = _dataset()
    component = (
        (dataset["geography_type"] == "chicago_community_area")
        & (dataset["condition_id"] == "diabetes_with_complication")
        & (dataset["time_period"] == "2023")
    )
    if unavailable_reason == "suppressed":
        dataset.loc[component, "suppression_flag"] = True
    else:
        dataset = dataset.loc[~component].copy()

    frame = build_primary_community_frame(dataset)

    row = frame.iloc[0]
    assert row["diabetes_numerator_sum"] == 200
    assert row["diabetes_denominator_sum"] == 2000
    assert row["diabetes_eligible_annual_rows"] == 2
    assert row["diabetes_ineligible_annual_rows"] == 1
    assert bool(row["diabetes_exposure_complete"]) is False


def test_diabetes_aggregation_rejects_unexpected_family_component() -> None:
    dataset = _dataset()
    unexpected = dataset.loc[
        (dataset["geography_type"] == "chicago_community_area")
        & (dataset["condition_id"] == "hypertension")
        & (dataset["time_period"] == "2022")
    ].copy()
    unexpected["condition_id"] = "diabetes_other"
    unexpected["condition_family"] = "diabetes"
    dataset = pd.concat([dataset, unexpected], ignore_index=True)

    with pytest.raises(CaseStudyAnalysisError, match="unexpected diabetes components"):
        build_primary_community_frame(dataset)


def test_diabetes_aggregation_rejects_null_family_condition_id() -> None:
    dataset = _dataset()
    unidentified = dataset.loc[
        (dataset["geography_type"] == "chicago_community_area")
        & (dataset["condition_id"] == "hypertension")
        & (dataset["time_period"] == "2022")
    ].copy()
    unidentified["condition_id"] = None
    unidentified["condition_family"] = "diabetes"
    dataset = pd.concat([dataset, unidentified], ignore_index=True)

    with pytest.raises(CaseStudyAnalysisError, match="null diabetes condition IDs"):
        build_primary_community_frame(dataset)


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


@pytest.mark.parametrize("unavailable_reason", ["suppressed", "missing"])
def test_build_tract_concordance_requires_both_diabetes_components_per_year(
    unavailable_reason: str,
) -> None:
    dataset = _dataset()
    component = (
        (dataset["geography_type"] == "census_tract")
        & (dataset["condition_id"] == "diabetes_with_complication")
        & (dataset["time_period"] == "2023")
    )
    if unavailable_reason == "suppressed":
        dataset.loc[component, "suppression_flag"] = True
    else:
        dataset = dataset.loc[~component].copy()

    frame = build_tract_concordance_frame(dataset)

    diabetes = frame.loc[frame["condition_id"] == "diabetes"].iloc[0]
    assert diabetes["ehr_percent_mean_2022_2024"] == pytest.approx(10.0)
    assert diabetes["eligible_annual_rows"] == 2
    assert diabetes["ineligible_annual_rows"] == 1


def test_build_tract_concordance_materializes_absent_diabetes_year() -> None:
    dataset = _dataset()
    absent_year = (
        (dataset["geography_type"] == "census_tract")
        & (dataset["condition_family"] == "diabetes")
        & (dataset["time_period"] == "2023")
    )
    dataset = dataset.loc[~absent_year].copy()

    frame = build_tract_concordance_frame(dataset)

    diabetes = frame.loc[frame["condition_id"] == "diabetes"].iloc[0]
    assert diabetes["annual_rows"] == 3
    assert diabetes["eligible_annual_rows"] == 2
    assert diabetes["ineligible_annual_rows"] == 1


def test_build_tract_concordance_converts_source_proportion_to_percentage_points() -> None:
    dataset = _dataset()
    mask = (dataset["geography_type"] == "census_tract") & (
        dataset["condition_id"] == "hypertension"
    )
    dataset.loc[mask, "published_measure_value"] = 0.20

    frame = build_tract_concordance_frame(dataset)

    hypertension = frame.loc[frame["condition_id"] == "hypertension"].iloc[0]
    assert hypertension["ehr_percent_mean_2022_2024"] == pytest.approx(20.0)


def test_build_tract_concordance_rejects_unknown_source_measure_units() -> None:
    dataset = _dataset()
    dataset.loc[dataset["geography_type"] == "census_tract", "published_measure_unit"] = "unknown"

    with pytest.raises(CaseStudyAnalysisError, match="published measure units"):
        build_tract_concordance_frame(dataset)


def test_build_tract_concordance_rejects_mixed_valid_and_missing_units() -> None:
    dataset = _dataset()
    tract_index = dataset.index[dataset["geography_type"] == "census_tract"]
    dataset.loc[tract_index[0], "published_measure_unit"] = None

    with pytest.raises(CaseStudyAnalysisError, match="published measure units"):
        build_tract_concordance_frame(dataset)


def test_summarize_concordance_drops_incomplete_ehr_public_pairs() -> None:
    frame = pd.DataFrame(
        {
            "condition_id": ["copd"] * 5,
            "ehr_percent_mean_2022_2024": [10.0, 20.0, 30.0, float("nan"), 50.0],
            "public_comparator_estimate": [12.0, 22.0, 32.0, 42.0, float("nan")],
            "signed_difference": [-2.0, -2.0, -2.0, float("nan"), float("nan")],
            "absolute_difference": [2.0, 2.0, 2.0, float("nan"), float("nan")],
        }
    )

    summary = summarize_concordance(frame)

    row = summary.iloc[0]
    assert row["rows"] == 3
    assert row["spearman_r"] == pytest.approx(1.0)
    assert row["pearson_r"] == pytest.approx(1.0)
    assert row["median_signed_difference"] == pytest.approx(-2.0)
    assert row["median_absolute_difference"] == pytest.approx(2.0)


def test_summarize_dataset_shape_is_human_readable() -> None:
    summary = summarize_dataset_shape(_dataset())

    assert {"geography_type", "condition_id", "rows", "geographies", "years"}.issubset(
        summary.columns
    )
