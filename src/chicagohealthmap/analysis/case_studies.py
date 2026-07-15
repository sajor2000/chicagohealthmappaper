"""Deterministic analytic views for the Chicago case-study notebook."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd  # type: ignore[import-untyped]
from scipy import stats  # type: ignore[import-untyped]

PRIMARY_KEY = ["geography_type", "geography_id", "time_period", "condition_id"]
COMMUNITY = "chicago_community_area"
TRACT = "census_tract"
CONTEMPORARY_YEARS = ("2022", "2023", "2024")


class CaseStudyAnalysisError(ValueError):
    """Raised when a frozen analytic dataset cannot support the notebook."""


@dataclass(frozen=True, slots=True)
class CorrelationResult:
    """A compact concordance summary for one condition."""

    condition_id: str
    rows: int
    spearman_r: float | None
    spearman_p: float | None
    pearson_r: float | None
    pearson_p: float | None
    median_signed_difference: float | None
    median_absolute_difference: float | None


def load_analytic_dataset(path: Path) -> pd.DataFrame:
    """Load and validate the frozen analytic dataset."""

    dataset = pd.read_parquet(path)
    validate_analytic_dataset(dataset)
    return dataset


def validate_analytic_dataset(dataset: pd.DataFrame) -> None:
    """Validate the minimal contract needed by the notebook."""

    required = {
        *PRIMARY_KEY,
        "geography_name",
        "condition_family",
        "case_id",
        "numerator",
        "denominator",
        "published_measure_value",
        "life_expectancy_estimate",
        "public_comparator_estimate",
        "public_comparator_role",
        "suppression_flag",
        "capture_rate",
        "reliability_flag",
        "source_position_contract",
    }
    missing = sorted(required - set(dataset.columns))
    if missing:
        raise CaseStudyAnalysisError(f"analytic dataset is missing columns: {missing}")
    duplicate_count = int(dataset.duplicated(PRIMARY_KEY).sum())
    if duplicate_count:
        raise CaseStudyAnalysisError(f"analytic dataset has {duplicate_count} duplicate keys")


def summarize_dataset_shape(dataset: pd.DataFrame) -> pd.DataFrame:
    """Summarize row counts for notebook audit display."""

    return (
        dataset.groupby(["geography_type", "condition_id"], dropna=False)
        .agg(
            rows=("condition_id", "size"),
            geographies=("geography_id", "nunique"),
            years=("time_period", "nunique"),
            suppressed_rows=("suppression_flag", "sum"),
        )
        .reset_index()
        .sort_values(["geography_type", "condition_id"], kind="mergesort")
    )


def _condition_summary(rows: pd.DataFrame, output_prefix: str) -> pd.DataFrame:
    grouped = rows.groupby(["geography_id", "geography_name"], dropna=False)
    summary = grouped.agg(
        **{
            f"{output_prefix}_numerator_sum": ("numerator", "sum"),
            f"{output_prefix}_denominator_sum": ("denominator", "sum"),
            f"{output_prefix}_annual_rows": ("time_period", "nunique"),
            f"{output_prefix}_suppressed_rows": ("suppression_flag", "sum"),
        }
    )
    summary[f"{output_prefix}_ehr_percent_2022_2024"] = (
        100
        * summary[f"{output_prefix}_numerator_sum"]
        / summary[f"{output_prefix}_denominator_sum"]
    )
    return summary


def _diabetes_summary(rows: pd.DataFrame) -> pd.DataFrame:
    numerator = rows.groupby(["geography_id", "geography_name"], dropna=False).agg(
        diabetes_numerator_sum=("numerator", "sum"),
        diabetes_component_rows=("condition_id", "size"),
        diabetes_suppressed_rows=("suppression_flag", "sum"),
    )
    denominators = (
        rows.groupby(["geography_id", "geography_name", "time_period"], dropna=False)["denominator"]
        .max()
        .groupby(["geography_id", "geography_name"], dropna=False)
        .sum()
    )
    output = numerator.join(denominators.rename("diabetes_denominator_sum"))
    output["diabetes_ehr_percent_2022_2024"] = (
        100 * output["diabetes_numerator_sum"] / output["diabetes_denominator_sum"]
    )
    return output


def build_primary_community_frame(dataset: pd.DataFrame) -> pd.DataFrame:
    """Build one-row-per-community-area contemporary model frame."""

    validate_analytic_dataset(dataset)
    community = dataset[
        (dataset["geography_type"] == COMMUNITY)
        & (dataset["time_period"].astype(str).isin(CONTEMPORARY_YEARS))
    ].copy()
    outcome_years = community.drop_duplicates(["geography_id", "time_period"])
    outcome = outcome_years.groupby(["geography_id", "geography_name"], dropna=False).agg(
        life_expectancy_mean_2022_2024=("life_expectancy_estimate", "mean"),
        life_expectancy_years_complete=("life_expectancy_estimate", "count"),
        capture_rate_mean_2022_2024=("capture_rate", "mean"),
    )
    hypertension = _condition_summary(
        community[community["condition_id"] == "hypertension"], "hypertension"
    )
    diabetes = _diabetes_summary(community[community["condition_family"] == "diabetes"])
    copd = _condition_summary(community[community["condition_id"] == "copd"], "copd")
    frame = outcome.join([hypertension, diabetes, copd], how="left").reset_index()
    frame["primary_model_complete"] = frame["life_expectancy_years_complete"].eq(3)
    return frame.sort_values("geography_id", kind="mergesort")


def build_tract_concordance_frame(dataset: pd.DataFrame) -> pd.DataFrame:
    """Build tract-level contemporary EHR-vs-PLACES concordance frame."""

    validate_analytic_dataset(dataset)
    tract = dataset[
        (dataset["geography_type"] == TRACT)
        & (dataset["time_period"].astype(str).isin(CONTEMPORARY_YEARS))
        & dataset["public_comparator_estimate"].notna()
    ].copy()
    non_diabetes = tract[tract["condition_family"] != "diabetes"].copy()
    non_diabetes["ehr_percent_annual"] = non_diabetes["published_measure_value"]
    non_diabetes["concordance_condition_id"] = non_diabetes["condition_id"]
    non_diabetes["concordance_source_label"] = non_diabetes["source_condition_label"]
    diabetes = tract[tract["condition_family"] == "diabetes"].copy()
    diabetes_annual = _combined_diabetes_tract_years(diabetes)
    annual = pd.concat([non_diabetes, diabetes_annual], ignore_index=True, sort=False)
    group_cols = ["geography_id", "concordance_condition_id", "concordance_source_label"]
    frame = (
        annual.groupby(group_cols, dropna=False)
        .agg(
            ehr_percent_mean_2022_2024=("ehr_percent_annual", "mean"),
            public_comparator_estimate=("public_comparator_estimate", "first"),
            public_comparator_measure_id=("public_comparator_measure_id", "first"),
            capture_rate_mean_2022_2024=("capture_rate", "mean"),
            suppressed_rows=("suppression_flag", "sum"),
            annual_rows=("time_period", "nunique"),
        )
        .reset_index()
        .rename(
            columns={
                "concordance_condition_id": "condition_id",
                "concordance_source_label": "source_condition_label",
            }
        )
    )
    frame["signed_difference"] = (
        frame["ehr_percent_mean_2022_2024"] - frame["public_comparator_estimate"]
    )
    frame["absolute_difference"] = frame["signed_difference"].abs()
    return frame.sort_values(["condition_id", "geography_id"], kind="mergesort")


def _combined_diabetes_tract_years(diabetes: pd.DataFrame) -> pd.DataFrame:
    if diabetes.empty:
        return diabetes.assign(ehr_percent_annual=[], concordance_condition_id=[])
    group_cols = ["geography_id", "time_period"]
    combined = (
        diabetes.groupby(group_cols, dropna=False)
        .agg(
            numerator=("numerator", "sum"),
            denominator=("denominator", "max"),
            ehr_percent_annual=("published_measure_value", "sum"),
            public_comparator_estimate=("public_comparator_estimate", "first"),
            public_comparator_measure_id=("public_comparator_measure_id", "first"),
            capture_rate=("capture_rate", "mean"),
            suppression_flag=("suppression_flag", "sum"),
        )
        .reset_index()
    )
    combined["concordance_condition_id"] = "diabetes"
    combined["concordance_source_label"] = "diabetes_combined_components"
    return combined


def summarize_concordance(frame: pd.DataFrame) -> pd.DataFrame:
    """Summarize tract EHR-vs-PLACES concordance by source condition."""

    records: list[CorrelationResult] = []
    for condition_id, group in frame.groupby("condition_id", sort=True):
        x = group["ehr_percent_mean_2022_2024"].astype(float)
        y = group["public_comparator_estimate"].astype(float)
        spearman_r: float | None
        spearman_p: float | None
        pearson_r: float | None
        pearson_p: float | None
        if len(group) >= 3 and x.nunique() > 1 and y.nunique() > 1:
            spearman = stats.spearmanr(x, y)
            pearson = stats.pearsonr(x, y)
            spearman_r, spearman_p = float(spearman.statistic), float(spearman.pvalue)
            pearson_r, pearson_p = float(pearson.statistic), float(pearson.pvalue)
        else:
            spearman_r = spearman_p = pearson_r = pearson_p = None
        records.append(
            CorrelationResult(
                condition_id=str(condition_id),
                rows=int(len(group)),
                spearman_r=spearman_r,
                spearman_p=spearman_p,
                pearson_r=pearson_r,
                pearson_p=pearson_p,
                median_signed_difference=float(group["signed_difference"].median()),
                median_absolute_difference=float(group["absolute_difference"].median()),
            )
        )
    return pd.DataFrame([asdict(record) for record in records])
