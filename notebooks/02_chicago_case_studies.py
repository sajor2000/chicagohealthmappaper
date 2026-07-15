import marimo

__generated_with = "0.23.14"
app = marimo.App(width="medium")


@app.cell
def _():
    from pathlib import Path

    import marimo as mo
    import pandas as pd
    import statsmodels.api as sm
    from great_tables import GT
    from matplotlib import pyplot as plt
    from pydantic import BaseModel, Field

    return BaseModel, Field, GT, Path, mo, pd, plt, sm


@app.cell
def _():
    from chicagohealthmap.analysis.case_studies import (
        build_primary_community_frame,
        build_tract_concordance_frame,
        load_analytic_dataset,
        summarize_concordance,
        summarize_dataset_shape,
    )

    return (
        build_primary_community_frame,
        build_tract_concordance_frame,
        load_analytic_dataset,
        summarize_concordance,
        summarize_dataset_shape,
    )


@app.cell
def _(BaseModel, Field):
    class NotebookParams(BaseModel):
        dataset_path: str = Field(
            default="outputs/frozen/chicago_case_studies_analytic.parquet",
            description="Frozen analytic dataset path.",
        )
        output_dir: str = Field(
            default="outputs/notebooks/chicago_case_studies",
            description="Directory for regenerated notebook outputs.",
        )
        top_n: int = Field(default=12, description="Rows to show in audit previews.")

    return (NotebookParams,)


@app.cell
def _(NotebookParams, mo):
    form = (
        mo.md("{dataset_path}\n{output_dir}\n{top_n}")
        .batch(
            dataset_path=mo.ui.text(value=NotebookParams.model_fields["dataset_path"].default),
            output_dir=mo.ui.text(value=NotebookParams.model_fields["output_dir"].default),
            top_n=mo.ui.number(value=NotebookParams.model_fields["top_n"].default),
        )
        .form()
    )
    form
    return (form,)


@app.cell
def _(NotebookParams, form, mo):
    if mo.app_meta().mode == "script":
        cli_values = {k.replace("-", "_"): v for k, v in mo.cli_args().items()}
        params = NotebookParams(**cli_values)
    else:
        params = NotebookParams(**form.value)
    return (params,)


@app.cell
def _(Path, params):
    project_root = Path(__file__).resolve().parents[1]
    dataset_path = (project_root / params.dataset_path).resolve()
    output_dir = (project_root / params.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    return dataset_path, output_dir, project_root


@app.cell
def _(mo):
    _intro = (
        "# ChicagoHealthMap case-study analysis notebook\n\n"
        "Analytic purpose: regenerate auditable tables and figures for the "
        "cardiometabolic and COPD case studies from the frozen analytic dataset "
        "only. This notebook does not rebuild raw data, alter S4 mappings, or "
        "authorize manuscript prose."
    )
    mo.md(_intro)
    return


@app.cell
def _(dataset_path, load_analytic_dataset):
    analytic = load_analytic_dataset(dataset_path)
    return (analytic,)


@app.cell
def _(analytic, dataset_path, mo):
    mo.md(
        f"""
## Cell role: load and validate frozen data

Input: `{dataset_path}`. Validation enforces required columns and the analytic
primary key `geography_type + geography_id + time_period + condition_id`.
All later cells use this object as the sole data source.

Rows loaded: **{len(analytic):,}**.
"""
    )
    return


@app.cell
def _(analytic, summarize_dataset_shape):
    shape_summary = summarize_dataset_shape(analytic)
    return (shape_summary,)


@app.cell
def _(GT, output_dir, shape_summary):
    shape_table = GT(shape_summary).tab_header(
        title="Analytic dataset row-grain audit",
        subtitle="Rows, geographies, years, and suppressed cells by condition",
    )
    (output_dir / "table_1_dataset_shape.html").write_text(shape_table.as_raw_html())
    shape_table
    return (shape_table,)


@app.cell
def _(analytic, build_primary_community_frame):
    primary_frame = build_primary_community_frame(analytic)
    return (primary_frame,)


@app.cell
def _(mo, primary_frame):
    complete = int(primary_frame["primary_model_complete"].sum())
    mo.md(
        f"""
## Cell role: derive the primary community-area frame

The SAP primary frame is one row per Chicago community area. This audited
derivation pools 2022-2024 direct EHR numerators and guarded denominators, then
aligns same-year life expectancy. Complete primary rows: **{complete:,}**.
"""
    )
    return


@app.cell
def _(GT, output_dir, primary_frame, params):
    primary_table = GT(primary_frame.head(params.top_n)).tab_header(
        title="Primary community-area model frame",
        subtitle="Deterministic 2022-2024 SAP-aligned derivation",
    )
    (output_dir / "table_2_primary_model_frame.html").write_text(primary_table.as_raw_html())
    primary_table
    return (primary_table,)


@app.cell
def _(mo):
    _method_note = (
        "## Cell role: fit transparent OLS models with HC3 uncertainty\n\n"
        "Statistical purpose: estimate ecological associations between each "
        "contemporary EHR-diagnosed proportion and mean 2022-2024 community-area "
        "life expectancy. OLS is used because each community area has equal policy "
        "weight; HC3 robust standard errors guard against heteroskedasticity."
    )
    mo.md(_method_note)
    return


@app.cell
def _(pd, primary_frame, sm):
    def fit_hc3(frame, exposure):
        data = frame[["life_expectancy_mean_2022_2024", exposure]].dropna()
        design = sm.add_constant(data[[exposure]])
        fit = sm.OLS(data["life_expectancy_mean_2022_2024"], design).fit(cov_type="HC3")
        return {
            "exposure": exposure,
            "n": int(fit.nobs),
            "estimate": float(fit.params[exposure]),
            "robust_se": float(fit.bse[exposure]),
            "p_value": float(fit.pvalues[exposure]),
        }

    exposures = [
        "hypertension_ehr_percent_2022_2024",
        "diabetes_ehr_percent_2022_2024",
        "copd_ehr_percent_2022_2024",
    ]
    model_summary = pd.DataFrame([fit_hc3(primary_frame, x) for x in exposures])
    return exposures, model_summary


@app.cell
def _(GT, model_summary, output_dir):
    model_table = GT(model_summary).tab_header(
        title="Community-area OLS association summaries",
        subtitle="Outcome: mean 2022-2024 life expectancy; uncertainty: HC3 SE",
    )
    (output_dir / "table_3_community_ols.html").write_text(model_table.as_raw_html())
    model_table
    return (model_table,)


@app.cell
def _(analytic, build_tract_concordance_frame):
    tract_concordance = build_tract_concordance_frame(analytic)
    return (tract_concordance,)


@app.cell
def _(mo, tract_concordance):
    mo.md(
        f"""
## Cell role: derive tract concordance and discordance

Spearman rank correlation is primary because concordance is about ordering;
Pearson correlation and median differences are supportive. CDC PLACES is a
comparator, not a gold standard. Rows: **{len(tract_concordance):,}**.
"""
    )
    return


@app.cell
def _(summarize_concordance, tract_concordance):
    concordance_summary = summarize_concordance(tract_concordance)
    return (concordance_summary,)


@app.cell
def _(GT, concordance_summary, output_dir):
    concordance_table = GT(concordance_summary).tab_header(
        title="Tract EHR-vs-PLACES concordance summaries",
        subtitle="Spearman primary; Pearson and median differences supportive",
    )
    (output_dir / "table_4_tract_concordance.html").write_text(concordance_table.as_raw_html())
    concordance_table
    return (concordance_table,)


@app.cell
def _(plt):
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "font.size": 9,
        }
    )
    return


@app.cell
def _(exposures, plt, primary_frame):
    fig, axes = plt.subplots(1, 3, figsize=(10, 3), constrained_layout=True)
    for axis, exposure in zip(axes, exposures, strict=True):
        axis.scatter(primary_frame[exposure], primary_frame["life_expectancy_mean_2022_2024"], s=18)
        axis.set_xlabel(exposure.replace("_ehr_percent_2022_2024", " (%)"))
        axis.set_ylabel("Life expectancy, y")
    fig.suptitle("Community-area EHR burden and life expectancy")
    fig
    return (fig,)


@app.cell
def _(plt, tract_concordance):
    subset = tract_concordance[tract_concordance["condition_id"] == "hypertension"]
    fig2, axis2 = plt.subplots(figsize=(4.5, 3.5), constrained_layout=True)
    axis2.scatter(subset["public_comparator_estimate"], subset["ehr_percent_mean_2022_2024"], s=12)
    axis2.set_xlabel("CDC PLACES hypertension estimate (%)")
    axis2.set_ylabel("EHR hypertension mean, 2022-2024 (%)")
    axis2.set_title("Tract concordance example")
    fig2
    return (fig2,)


@app.cell
def _(fig, fig2, model_summary, output_dir, primary_frame, tract_concordance):
    primary_frame.to_csv(output_dir / "primary_community_model_frame.csv", index=False)
    model_summary.to_csv(output_dir / "community_ols_summary.csv", index=False)
    tract_concordance.to_csv(output_dir / "tract_concordance_frame.csv", index=False)
    fig.savefig(output_dir / "community_life_expectancy_scatter.png", bbox_inches="tight")
    fig2.savefig(output_dir / "tract_hypertension_concordance.png", bbox_inches="tight")
    return


@app.cell
def _(mo, output_dir):
    mo.md(
        f"""
## Cell role: write deterministic notebook outputs

Audit copies of the derived model frame, OLS summary, tract concordance frame,
and figures were written to `{output_dir}`. They regenerate from the frozen
analytic dataset whenever the notebook runs top-to-bottom.
"""
    )
    return


if __name__ == "__main__":
    app.run()
