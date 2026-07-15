import marimo

__generated_with = "0.23.14"
app = marimo.App(width="medium")


@app.cell
def _():
    from dataclasses import asdict
    from hashlib import sha256
    import json
    from pathlib import Path
    import subprocess

    import marimo as mo
    import pandas as pd
    from matplotlib import pyplot as plt
    from pydantic import BaseModel, Field

    return (
        BaseModel,
        Field,
        Path,
        asdict,
        json,
        mo,
        pd,
        plt,
        sha256,
        subprocess,
    )


@app.cell
def _():
    from chicagohealthmap.analysis.case_studies import (
        build_primary_community_frame,
        build_tract_concordance_frame,
        classify_discordance,
        load_analytic_dataset,
        summarize_concordance,
        summarize_resource_quality,
    )

    return (
        build_primary_community_frame,
        build_tract_concordance_frame,
        classify_discordance,
        load_analytic_dataset,
        summarize_concordance,
        summarize_resource_quality,
    )


@app.cell
def _():
    from chicagohealthmap.analysis.sap_analyses import (
        assess_primary_model_readiness,
        build_unadjusted_sensitivity_residuals,
        fit_minimally_adjusted_sensitivities,
        summarize_influence,
        summarize_temporal_robustness,
    )

    return (
        assess_primary_model_readiness,
        build_unadjusted_sensitivity_residuals,
        fit_minimally_adjusted_sensitivities,
        summarize_influence,
        summarize_temporal_robustness,
    )


@app.cell
def _():
    from chicagohealthmap.analysis.spatial import build_queen_weights, permutation_moran

    return build_queen_weights, permutation_moran


@app.cell
def _():
    import geopandas as gpd
    from matplotlib.patches import Patch

    return Patch, gpd


@app.cell
def _(BaseModel, Field):
    class NotebookParams(BaseModel):
        dataset_path: str = Field(
            default="outputs/frozen/chicago_case_studies_analytic.parquet",
            description="Frozen analytic dataset path inside the repository.",
        )
        output_dir: str = Field(
            default="outputs/notebooks/chicago_case_studies",
            description="Local untracked output directory inside the repository.",
        )

    return (NotebookParams,)


@app.cell
def _(NotebookParams, mo):
    controls = (
        mo.md("{dataset_path}\n{output_dir}")
        .batch(
            dataset_path=mo.ui.text(value=NotebookParams.model_fields["dataset_path"].default),
            output_dir=mo.ui.text(value=NotebookParams.model_fields["output_dir"].default),
        )
        .form()
    )
    controls
    return (controls,)


@app.cell
def _(NotebookParams, controls, mo):
    cli_values = {key.replace("-", "_"): value for key, value in mo.cli_args().items()}
    params = (
        NotebookParams(**cli_values)
        if mo.app_meta().mode == "script"
        else NotebookParams(**controls.value)
    )
    return (params,)


@app.cell
def _(Path):
    def resolve_inside(root: Path, value: str) -> Path:
        candidate = (root / value).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("notebook paths must stay inside the repository")
        return candidate

    return (resolve_inside,)


@app.cell
def _(Path, params, resolve_inside):
    project_root = Path(__file__).resolve().parents[1]
    dataset_path = resolve_inside(project_root, params.dataset_path)
    output_dir = resolve_inside(project_root, params.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    results_authorized = False
    seed, permutations = 20260715, 9999
    expected_model_n = {"C1": 77, "C2": 76}
    full_checksum_expected = "f1a9b8ade1bf4ed1258b54f97dd78a8c710dc51cc03350053c99df59b2de7922"
    c2_checksum_expected = "927384844fbace67e43cd79a2aa757420e026cac1a063f7b4968b784c7e417b5"
    return (
        c2_checksum_expected,
        dataset_path,
        expected_model_n,
        full_checksum_expected,
        output_dir,
        permutations,
        project_root,
        results_authorized,
        seed,
    )


@app.cell
def _(mo):
    mo.md("""
    # SAP-auditable Chicago case studies

    **Purpose:** validate run controls and the frozen source boundary.
    **Method:** execute one deterministic local batch against the frozen Parquet input.
    **Rationale:** analysis must be reproducible without rebuilding or changing disease values.
    **Audit role:** `results_authorized=false`; CHP/CAPriCORN is the disease source, while
    Chicago Health Atlas is a separate secondary public outcome source.
    """)
    return


@app.cell
def _(dataset_path, load_analytic_dataset):
    analytic = load_analytic_dataset(dataset_path)
    if analytic["disease_value_derivation"].ne("direct_first_party_export_not_interpolated").any():
        raise ValueError("disease values must remain direct and uninterpolated")
    return (analytic,)


@app.cell
def _(mo):
    mo.md("""
    ## Resource quality and data flow

    **Purpose:** expose denominators, units, suppression, missingness, capture, and reliability.
    **Method:** call the suppression-aware resource summary over every source row.
    **Rationale:** zero-count states and exact denominators must remain visible.
    **Audit role:** reliability availability is separate from
    `withheld_pending_reliability_rule`; no qualification rule is invented.
    """)
    return


@app.cell
def _(analytic, summarize_resource_quality):
    resource_quality = summarize_resource_quality(analytic)
    return (resource_quality,)


@app.cell
def _(resource_quality):
    table_1 = resource_quality.copy()
    table_1["disease_measure_unit"] = "percentage_points"
    table_1["denominator_unit"] = "source_person_rows"
    community_map_contract = {
        "map_population_areas": 77,
        "map_c2_complete_areas": 76,
        "map_c2_incomplete_areas": 1,
        "map_unavailable_areas": 0,
        "qualification_withheld_areas": 77,
    }
    community_mask = table_1["geography_type"].eq("chicago_community_area")
    for column, value in community_map_contract.items():
        table_1[column] = None
        table_1.loc[community_mask, column] = value
    return (table_1,)


@app.cell
def _(output_dir, table_1):
    table_1_caption = "<h3>Table 1. Resource quality, eligibility, and source audit</h3>"
    table_1_notes = (
        "<p><strong>Notes:</strong> Eligible rows / exact source rows are reported with "
        "suppression, missingness, reliability availability, and qualification withholding "
        "kept distinct. Disease measures use percentage points.</p>"
    )
    table_1_html = table_1_caption + table_1.to_html(index=False, border=0) + table_1_notes
    table_1.to_csv(output_dir / "table_1_resource_quality.csv", index=False, float_format="%.12g")
    (output_dir / "table_1_resource_quality.html").write_text(table_1_html, encoding="utf-8")
    return (table_1_html,)


@app.cell
def _(mo):
    mo.md("""
    **Purpose:** display governed Table 1 interactively.
    **Method:** render the same labeled HTML written to the deterministic artifact.
    **Rationale:** readers need exact numerators, denominators, units, and source notes.
    **Audit role:** qualification remains withheld and is not presented as reliability.
    """)
    return


@app.cell
def _(mo, table_1_html):
    table_1_display = mo.Html(table_1_html)
    table_1_display
    return


@app.cell
def _(mo):
    mo.md("""
    ## Primary frame, readiness, and supported sensitivities

    **Purpose:** distinguish adjusted C1/C2 readiness from executable descriptive sensitivities.
    **Method:** call the governed frame, readiness, and HC3 contrast helpers.
    **Rationale:** missing direct community covariates cannot be replaced with tract overlays.
    **Audit role:** adjusted estimands remain `withheld_missing_covariates`; unadjusted
    contrasts are `supported_sensitivity_not_primary` and noncausal.
    """)
    return


@app.cell
def _(
    analytic,
    assess_primary_model_readiness,
    build_primary_community_frame,
    expected_model_n,
    fit_minimally_adjusted_sensitivities,
):
    primary_frame = build_primary_community_frame(analytic)
    readiness = assess_primary_model_readiness(primary_frame)
    sensitivities = fit_minimally_adjusted_sensitivities(primary_frame)
    observed_n = dict(zip(readiness["model_id"], readiness["n_complete"], strict=True))
    if observed_n != expected_model_n:
        raise ValueError(f"model populations changed: {observed_n}")
    if set(readiness["status"]) != {"withheld_missing_covariates"}:
        raise ValueError("adjusted model readiness did not fail closed")
    return primary_frame, readiness, sensitivities


@app.cell
def _(mo):
    mo.md("""
    ## Influence and fragility audits

    **Purpose:** identify influential areas and deletion sensitivity without changing the principal frame.
    **Method:** call Cook, leverage, studentized-residual, and leave-one-area-out helpers.
    **Rationale:** influence diagnostics contextualize stability rather than authorize exclusions.
    **Audit role:** C1 retains 77 areas and C2 retains 76; all outputs remain sensitivity-only.
    """)
    return


@app.cell
def _(pd, primary_frame, summarize_influence):
    c1_areas, c1_influence_summary = summarize_influence(primary_frame, "C1")
    c2_areas, c2_influence_summary = summarize_influence(primary_frame, "C2")
    c1_influence = pd.concat(
        [c1_areas.assign(row_type="area"), c1_influence_summary.assign(row_type="model_summary")],
        ignore_index=True,
        sort=False,
    )
    c2_influence = pd.concat(
        [c2_areas.assign(row_type="area"), c2_influence_summary.assign(row_type="model_summary")],
        ignore_index=True,
        sort=False,
    )
    return (
        c1_influence,
        c1_influence_summary,
        c2_influence,
        c2_influence_summary,
    )


@app.cell
def _(c1_influence, c2_influence, output_dir):
    c1_influence.to_csv(
        output_dir / "supplement_influence_c1.csv", index=False, float_format="%.12g"
    )
    c2_influence.to_csv(
        output_dir / "supplement_influence_c2.csv", index=False, float_format="%.12g"
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## Temporal, baseline, disruption, and outcome-alignment audits

    **Purpose:** assess annual, 2019 baseline, leave-one-year-out, and disruption robustness.
    **Method:** call the temporal engine with exact paired denominators and frozen IQRs.
    **Rationale:** 2020–2021 disruption years must not contaminate the 2022–2024 primary period.
    **Audit role:** CHP exposure and Atlas outcome source/snapshot lineage travel together in every row.
    """)
    return


@app.cell
def _(analytic, summarize_temporal_robustness):
    temporal_all, leave_one_year_out = summarize_temporal_robustness(analytic)
    disruption_mask = temporal_all["row_type"].eq("disruption_candidate")
    disruption_mask |= temporal_all["analysis_id"].eq("exclude_confirmed_disruption_areas")
    disruption_audit = temporal_all.loc[disruption_mask].copy()
    temporal_models = temporal_all.loc[~temporal_all.index.isin(disruption_audit.index)].copy()
    return disruption_audit, leave_one_year_out, temporal_models


@app.cell
def _(disruption_audit, leave_one_year_out, output_dir, temporal_models):
    temporal_models.to_csv(
        output_dir / "supplement_temporal_models.csv", index=False, float_format="%.12g"
    )
    leave_one_year_out.to_csv(
        output_dir / "supplement_leave_one_year_out.csv", index=False, float_format="%.12g"
    )
    disruption_audit.to_csv(
        output_dir / "supplement_disruption_audit.csv", index=False, float_format="%.12g"
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## Full and model-specific spatial diagnostics

    **Purpose:** evaluate residual spatial autocorrelation on governed model populations.
    **Method:** build deterministic queen weights and run fixed-seed conditional permutations.
    **Rationale:** full-77 topology and eligible-C2 topology are distinct frozen objects.
    **Audit role:** Moran is `supportive_sensitivity_not_primary`; escalation never implies an
    adjusted primary or spatial-error model was run.
    """)
    return


@app.cell
def _(analytic, build_queen_weights, full_checksum_expected):
    geometry_frame = (
        analytic.loc[
            analytic["geography_type"].eq("chicago_community_area"),
            ["geography_id", "geometry_wkt"],
        ]
        .drop_duplicates()
        .sort_values("geography_id", kind="mergesort")
    )
    full_weights = build_queen_weights(geometry_frame)
    if full_weights.checksum != full_checksum_expected:
        raise ValueError("full 77-area spatial topology checksum changed")
    return full_weights, geometry_frame


@app.cell
def _(mo):
    mo.md("""
    **Purpose:** run model-specific supportive Moran diagnostics.
    **Method:** align tested residuals to full-C1 and eligible-C2 queen weights.
    **Rationale:** the C2 residual population excludes the one incomplete COPD area.
    **Audit role:** escalation is recorded without fitting or implying a spatial-error model.
    """)
    return


@app.cell
def _(
    build_queen_weights,
    build_unadjusted_sensitivity_residuals,
    c2_checksum_expected,
    full_weights,
    geometry_frame,
    permutation_moran,
    permutations,
    primary_frame,
    seed,
):
    c1_residuals = build_unadjusted_sensitivity_residuals(primary_frame, "C1")
    c2_residuals = build_unadjusted_sensitivity_residuals(primary_frame, "C2")
    c2_geometry = geometry_frame.loc[geometry_frame["geography_id"].isin(c2_residuals.index)]
    c2_weights = build_queen_weights(c2_geometry)
    if c2_weights.checksum != c2_checksum_expected or len(c2_residuals) != 76:
        raise ValueError("eligible C2 spatial population or checksum changed")
    c1_moran = permutation_moran(c1_residuals, full_weights, permutations, seed)
    c2_moran = permutation_moran(c2_residuals, c2_weights, permutations, seed)
    return c1_moran, c2_moran, c2_weights


@app.cell
def _(asdict, c1_moran, c2_moran, pd):
    spatial_diagnostics = pd.DataFrame(
        [
            {"model_id": "C1_unadjusted", "topology_role": "full_77", **asdict(c1_moran)},
            {"model_id": "C2_unadjusted", "topology_role": "eligible_c2_76", **asdict(c2_moran)},
        ]
    )
    spatial_diagnostics["primary_adjusted_model_run"] = False
    spatial_diagnostics["escalation_decision"] = spatial_diagnostics["escalation_required"].map(
        {True: "escalate_future_adjusted_model", False: "no_escalation"}
    )
    return (spatial_diagnostics,)


@app.cell
def _(output_dir, spatial_diagnostics):
    spatial_diagnostics.to_csv(
        output_dir / "supplement_spatial_diagnostics.csv", index=False, float_format="%.12g"
    )
    return


@app.cell
def _(c1_influence_summary, c2_influence_summary, pd, spatial_diagnostics):
    influence_summary = pd.concat(
        [c1_influence_summary, c2_influence_summary], ignore_index=True
    ).rename(columns={"model_id": "model_key"})
    moran_summary = spatial_diagnostics.assign(
        model_key=spatial_diagnostics["model_id"].str.replace("_unadjusted", "", regex=False)
    ).rename(columns={"model_id": "moran_residual_model_id"})
    diagnostic_summary = moran_summary.merge(influence_summary, on="model_key", how="left")
    return (diagnostic_summary,)


@app.cell
def _(sensitivities):
    contrast_definitions = {
        "C1": "joint one-frozen-IQR hypertension plus diabetes contrast",
        "C1-H": "one-frozen-IQR hypertension contrast conditional on diabetes",
        "C1-D": "one-frozen-IQR diabetes contrast conditional on hypertension",
        "C2": "one-frozen-IQR COPD contrast",
    }
    scale_iqr = {
        "C1": "hypertension=13.368407|diabetes=10.977318",
        "C1-H": "hypertension=13.368407",
        "C1-D": "diabetes=10.977318",
        "C2": "copd=3.680619",
    }
    sensitivity_rows = sensitivities.assign(
        row_type="supported_sensitivity",
        model_key=sensitivities["estimand_id"].str.split("-").str[0],
        readiness_status="not_applicable_sensitivity",
        withholding_reason="",
        contrast_definition=sensitivities["estimand_id"].map(contrast_definitions),
        estimate_unit="life_expectancy_years_per_frozen_IQR_contrast",
        scale_iqr=sensitivities["estimand_id"].map(scale_iqr),
        ci_label=sensitivities["confidence_level"].map({0.975: "97.5% CI", 0.95: "95% CI"}),
        adjustment_status="unadjusted_sensitivity_not_primary",
        interpretation_label="noncausal_ecological_association",
        model_choice="unweighted_ols_hc3",
    )
    return (sensitivity_rows,)


@app.cell
def _(readiness):
    readiness_contrasts = {
        "C1": "prespecified adjusted joint cardiometabolic contrast",
        "C2": "prespecified adjusted one-frozen-IQR COPD contrast",
    }
    readiness_rows = readiness.assign(
        row_type="adjusted_primary_readiness",
        estimand_id=readiness["model_id"],
        model_key=readiness["model_id"],
        readiness_status=readiness["status"],
        withholding_reason=readiness["reason"],
        contrast_definition=readiness["model_id"].map(readiness_contrasts),
        estimate=None,
        estimate_unit="life_expectancy_years_per_frozen_IQR_contrast",
        scale_iqr=None,
        ci_label="97.5% CI",
        ci_low=None,
        ci_high=None,
        n=readiness["n_complete"],
        adjustment_status="adjusted_primary_not_run",
        analysis_status=readiness["status"],
        interpretation_label="not_estimated",
        model_choice="prespecified_adjusted_unweighted_ols_hc3_not_run",
        primary_estimand_executed=False,
    )
    return (readiness_rows,)


@app.cell
def _():
    diagnostic_columns = [
        "model_key",
        "moran_residual_model_id",
        "analysis_role",
        "escalation_required",
        "escalation_decision",
        "weights_checksum",
        "observed_i",
        "permutation_p_value",
        "fragile",
        "flagged_areas",
        "leave_one_out_min",
        "leave_one_out_max",
    ]
    return (diagnostic_columns,)


@app.cell
def _(
    diagnostic_columns,
    diagnostic_summary,
    pd,
    readiness_rows,
    sensitivity_rows,
):
    table_2 = pd.concat([readiness_rows, sensitivity_rows], ignore_index=True, sort=False)
    table_2 = table_2.merge(
        diagnostic_summary.loc[:, diagnostic_columns], on="model_key", how="left"
    ).rename(
        columns={
            "analysis_role": "moran_analysis_role",
            "escalation_required": "moran_escalation_required",
            "escalation_decision": "moran_escalation_decision",
            "fragile": "influence_fragile",
            "flagged_areas": "influence_flagged_areas",
            "leave_one_out_min": "influence_leave_one_out_min",
            "leave_one_out_max": "influence_leave_one_out_max",
        }
    )
    table_2["moran_gate"] = "abs(I)>=0.10_and_p<0.05"
    return (table_2,)


@app.cell
def _():
    display_columns = [
        "row_type",
        "estimand_id",
        "readiness_status",
        "withholding_reason",
        "contrast_definition",
        "estimate",
        "estimate_unit",
        "scale_iqr",
        "ci_label",
        "ci_low",
        "ci_high",
        "n",
        "adjustment_status",
        "analysis_status",
        "model_choice",
        "moran_escalation_required",
        "influence_fragile",
    ]
    return (display_columns,)


@app.cell
def _(display_columns, output_dir, table_2):
    table_2_caption = "<h3>Table 2. Model readiness and supported sensitivities</h3>"
    table_2_notes = (
        "<p><strong>Notes:</strong> Adjusted models are withheld. Estimates are noncausal, "
        "unadjusted, sensitivity-only contrasts; Moran and influence fields are supportive.</p>"
    )
    table_2_html = (
        table_2_caption + table_2[display_columns].to_html(index=False, border=0) + table_2_notes
    )
    table_2.to_csv(
        output_dir / "table_2_model_readiness_sensitivities.csv", index=False, float_format="%.12g"
    )
    (output_dir / "table_2_model_readiness_sensitivities.html").write_text(
        table_2_html, encoding="utf-8"
    )
    return (table_2_html,)


@app.cell
def _(mo):
    mo.md("""
    **Purpose:** display governed Table 2 interactively.
    **Method:** render a tidy labeled subset while retaining detailed CSV audit fields.
    **Rationale:** readiness, contrasts, diagnostics, and withholding must be readable together.
    **Audit role:** no sensitivity estimate is relabeled as an adjusted primary estimand.
    """)
    return


@app.cell
def _(mo, table_2_html):
    table_2_display = mo.Html(table_2_html)
    table_2_display
    return


@app.cell
def _(mo):
    mo.md("""
    ## Tract concordance, discordance, and multiplicity

    **Purpose:** compare EHR patterns with a secondary public comparator at tract level.
    **Method:** call common-set quartile/tertile classification and BH-aware summary helpers.
    **Rationale:** rank agreement, differences, kappa, and fixed categories answer distinct questions.
    **Audit role:** comparator roles remain asymmetric but neither source authorizes truth claims.
    """)
    return


@app.cell
def _(
    analytic,
    build_tract_concordance_frame,
    classify_discordance,
    summarize_concordance,
):
    tract_concordance = build_tract_concordance_frame(analytic)
    concordance_summary = summarize_concordance(tract_concordance)
    discordance_quartile = classify_discordance(tract_concordance, bins="quartile")
    discordance_tertile = classify_discordance(tract_concordance, bins="tertile")
    return (
        concordance_summary,
        discordance_quartile,
        discordance_tertile,
        tract_concordance,
    )


@app.cell
def _(concordance_summary, pd):
    multiplicity_inventory = pd.concat(
        [
            concordance_summary.assign(
                metric="spearman",
                raw_p=concordance_summary["spearman_p"],
                bh_p=concordance_summary["spearman_p_bh"],
            ),
            concordance_summary.assign(
                metric="pearson",
                raw_p=concordance_summary["pearson_p"],
                bh_p=concordance_summary["pearson_p_bh"],
            ),
        ],
        ignore_index=True,
    )[
        [
            "condition_id",
            "condition_priority",
            "metric",
            "raw_p",
            "bh_p",
            "comparator_family_id",
            "multiplicity_denominator",
        ]
    ]
    return (multiplicity_inventory,)


@app.cell
def _(
    concordance_summary,
    discordance_quartile,
    discordance_tertile,
    multiplicity_inventory,
    output_dir,
):
    concordance_summary.to_csv(
        output_dir / "supplement_concordance_summary.csv", index=False, float_format="%.12g"
    )
    discordance_quartile.to_csv(
        output_dir / "supplement_discordance_quartile.csv", index=False, float_format="%.12g"
    )
    discordance_tertile.to_csv(
        output_dir / "supplement_discordance_tertile.csv", index=False, float_format="%.12g"
    )
    multiplicity_inventory.to_csv(
        output_dir / "supplement_multiplicity_inventory.csv", index=False, float_format="%.12g"
    )
    return


@app.cell
def _(mo):
    mo.md("""
    ## Governed figures

    **Purpose:** render data flow, community patterns, and tract comparator patterns.
    **Method:** use already-derived audited frames; no statistical formulas are repeated.
    **Rationale:** unavailable, suppressed, and reliability-unavailable states need distinct encodings.
    **Audit role:** figures label EHR and public comparator roles and support audit only, not results prose.
    """)
    return


@app.cell
def _(plt):
    plt.rcParams.update(
        {
            "figure.dpi": 150,
            "savefig.dpi": 150,
            "font.size": 8,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    png_metadata = {"Software": "ChicagoHealthMap deterministic marimo pipeline"}
    return (png_metadata,)


@app.cell
def _(geometry_frame, gpd, primary_frame, resource_quality):
    flow_coverage = resource_quality.loc[
        resource_quality["geography_type"].eq("chicago_community_area")
    ].copy()
    flow_coverage["unavailable_or_missing"] = (
        flow_coverage["rows"]
        - flow_coverage["disease_measure_eligible_rows"]
        - flow_coverage["suppressed_rows"]
    )
    flow_coverage["coverage_label"] = flow_coverage.apply(
        lambda row: f"{row['disease_measure_eligible_rows']}/{row['rows']}", axis=1
    )
    map_source = geometry_frame.merge(
        primary_frame[["geography_id", "copd_exposure_complete"]], on="geography_id", how="left"
    )
    map_source["qualification_status"] = "withheld_pending_reliability_rule"
    map_source["c2_coverage_status"] = map_source["copd_exposure_complete"].map(
        {True: "complete_c2", False: "suppressed_or_incomplete_c2"}
    )
    map_source["availability_status"] = "available"
    coverage_map = gpd.GeoDataFrame(
        map_source, geometry=gpd.GeoSeries.from_wkt(map_source["geometry_wkt"]), crs="EPSG:4326"
    )
    return coverage_map, flow_coverage


@app.function
def draw_flow_panel(axis, coverage):
    positions, width = list(range(len(coverage))), 0.25
    eligible = coverage["disease_measure_eligible_rows"]
    axis.bar([x - width for x in positions], eligible, width, label="Eligible", color="#15803d")
    axis.bar(positions, coverage["suppressed_rows"], width, label="Suppressed", color="#dc2626")
    axis.bar(
        [x + width for x in positions],
        coverage["unavailable_or_missing"],
        width,
        label="Unavailable/missing",
        color="#2563eb",
    )
    for x, label, value in zip(positions, coverage["coverage_label"], eligible, strict=True):
        axis.text(x - width, value + 5, label, rotation=90, va="bottom", ha="center", fontsize=7)
    axis.set_xticks(positions, coverage["condition_id"], rotation=25, ha="right")
    axis.set(ylabel="Rows", title="A. Eligible rows / exact source rows")
    axis.legend(frameon=False)


@app.cell
def _(Patch):
    def draw_map_panel(axis, coverage):
        coverage.plot(ax=axis, color="#d1d5db", edgecolor="white", hatch="///", linewidth=0.4)
        incomplete = coverage.loc[coverage["c2_coverage_status"].eq("suppressed_or_incomplete_c2")]
        incomplete.plot(ax=axis, color="#fecaca", edgecolor="#991b1b", hatch="xxx", linewidth=0.8)
        axis.set_title("B. Official 77-area coverage map")
        axis.set_axis_off()
        axis.legend(
            handles=[
                Patch(facecolor="#d1d5db", hatch="///", label="Qualification withheld (77)"),
                Patch(facecolor="#fecaca", hatch="xxx", label="Suppressed/incomplete C2 (1)"),
                Patch(facecolor="#bfdbfe", hatch="...", label="Unavailable/missing (0)"),
            ],
            loc="lower left",
            frameon=False,
            fontsize=7,
        )

    return (draw_map_panel,)


@app.cell
def _(coverage_map, draw_map_panel, flow_coverage, plt):
    figure_1, (flow_axis, map_axis) = plt.subplots(1, 2, figsize=(11, 4.5), constrained_layout=True)
    draw_flow_panel(flow_axis, flow_coverage)
    draw_map_panel(map_axis, coverage_map)
    figure_1.suptitle("Figure 1. Source flow and qualification-withheld community coverage")
    return (figure_1,)


@app.cell
def _(mo):
    mo.md("""
    **Purpose:** display governed Figure 1 interactively.
    **Method:** show exact row flow beside official community-area polygon coverage.
    **Rationale:** suppressed, unavailable, and qualification-withheld states are distinct.
    **Audit role:** all 77 areas remain `withheld_pending_reliability_rule`.
    """)
    return


@app.cell
def _(figure_1):
    figure_1
    return


@app.cell
def _(plt, primary_frame, tract_concordance):
    figure_2, axes_2 = plt.subplots(2, 2, figsize=(8, 6), constrained_layout=True)
    for axis, condition in zip(axes_2[0], ["hypertension", "diabetes"], strict=True):
        exposure = f"{condition}_ehr_percent_2022_2024"
        axis.scatter(primary_frame[exposure], primary_frame["life_expectancy_mean_2022_2024"], s=14)
        axis.set(xlabel=f"EHR {condition} (%)", ylabel="Atlas life expectancy (years)")
    for axis, condition in zip(axes_2[1], ["hypertension", "diabetes"], strict=True):
        rows = tract_concordance.loc[tract_concordance["condition_id"].eq(condition)]
        axis.scatter(rows["public_comparator_estimate"], rows["ehr_percent_mean_2022_2024"], s=8)
        axis.set(xlabel="Public comparator (%)", ylabel=f"EHR {condition} (%)")
    figure_2.suptitle("Figure 2. Cardiometabolic community and tract comparator patterns")
    return (figure_2,)


@app.cell
def _(mo):
    mo.md("""
    **Purpose:** display governed Figure 2 interactively.
    **Method:** render community outcome patterns and tract comparator patterns.
    **Rationale:** EHR and public comparator roles must remain explicit.
    **Audit role:** the panels are descriptive and do not authorize causal claims.
    """)
    return


@app.cell
def _(figure_2):
    figure_2
    return


@app.cell
def _(plt, primary_frame, tract_concordance):
    figure_3, axes_3 = plt.subplots(1, 2, figsize=(8, 3.5), constrained_layout=True)
    axes_3[0].scatter(
        primary_frame["copd_ehr_percent_2022_2024"],
        primary_frame["life_expectancy_mean_2022_2024"],
        s=14,
    )
    axes_3[0].set(xlabel="EHR COPD (%)", ylabel="Atlas life expectancy (years)")
    copd_rows = tract_concordance.loc[tract_concordance["condition_id"].eq("copd")]
    axes_3[1].scatter(
        copd_rows["public_comparator_estimate"],
        copd_rows["ehr_percent_mean_2022_2024"],
        s=8,
    )
    axes_3[1].set(xlabel="Public comparator COPD (%)", ylabel="EHR COPD (%)")
    figure_3.suptitle("Figure 3. COPD community and tract comparator patterns")
    return (figure_3,)


@app.cell
def _(mo):
    mo.md("""
    **Purpose:** display governed Figure 3 interactively.
    **Method:** render COPD community outcome and tract comparator panels.
    **Rationale:** the same source-role boundary must apply to COPD.
    **Audit role:** the display is descriptive, nonprimary, and noncausal.
    """)
    return


@app.cell
def _(figure_3):
    figure_3
    return


@app.cell
def _(figure_1, figure_2, figure_3, output_dir, png_metadata):
    figure_1.savefig(
        output_dir / "figure_1_data_flow_coverage.png", bbox_inches="tight", metadata=png_metadata
    )
    figure_2.savefig(
        output_dir / "figure_2_cardiometabolic_patterns.png",
        bbox_inches="tight",
        metadata=png_metadata,
    )
    figure_3.savefig(
        output_dir / "figure_3_copd_patterns.png", bbox_inches="tight", metadata=png_metadata
    )
    return


@app.cell
def _(sha256):
    def file_sha256(path):
        digest = sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    return (file_sha256,)


@app.cell
def _(subprocess):
    def git_state(root):
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        return head, bool(status.strip())

    return (git_state,)


@app.cell
def _(mo):
    mo.md("""
    ## Deterministic output manifest

    **Purpose:** bind every local artifact to frozen input, SAP, code, topology, and run controls.
    **Method:** hash byte-complete files after deterministic writes and serialize sorted JSON.
    **Rationale:** a second execution can detect any numerical or rendering drift.
    **Audit role:** authorization remains false; the manifest contains no runtime timestamp or credential.
    """)
    return


@app.cell
def _(output_dir):
    output_names = [
        "table_1_resource_quality.csv",
        "table_1_resource_quality.html",
        "table_2_model_readiness_sensitivities.csv",
        "table_2_model_readiness_sensitivities.html",
        "figure_1_data_flow_coverage.png",
        "figure_2_cardiometabolic_patterns.png",
        "figure_3_copd_patterns.png",
        "supplement_temporal_models.csv",
        "supplement_leave_one_year_out.csv",
        "supplement_disruption_audit.csv",
        "supplement_influence_c1.csv",
        "supplement_influence_c2.csv",
        "supplement_spatial_diagnostics.csv",
        "supplement_concordance_summary.csv",
        "supplement_discordance_quartile.csv",
        "supplement_discordance_tertile.csv",
        "supplement_multiplicity_inventory.csv",
    ]
    missing_outputs = [name for name in output_names if not (output_dir / name).is_file()]
    if missing_outputs:
        raise ValueError(f"notebook output inventory incomplete: {missing_outputs}")
    return (output_names,)


@app.cell
def _(project_root):
    notebook_path = project_root / "notebooks/02_chicago_case_studies.py"
    analysis_source_paths = [
        project_root / "src/chicagohealthmap/analysis/case_studies.py",
        project_root / "src/chicagohealthmap/analysis/sap_analyses.py",
        project_root / "src/chicagohealthmap/analysis/spatial.py",
    ]
    return analysis_source_paths, notebook_path


@app.cell
def _(analysis_source_paths, file_sha256, project_root):
    analysis_source_sha256 = {
        path.relative_to(project_root).as_posix(): file_sha256(path)
        for path in analysis_source_paths
    }
    return (analysis_source_sha256,)


@app.cell
def _(file_sha256, output_dir, output_names):
    artifact_binding = {
        "output_sha256": {name: file_sha256(output_dir / name) for name in output_names},
        "output_inventory": [*output_names, "notebook_run_manifest.json"],
    }
    return (artifact_binding,)


@app.cell
def _(
    analysis_source_sha256,
    artifact_binding,
    dataset_path,
    file_sha256,
    git_state,
    notebook_path,
    project_root,
):
    sap_path = project_root / "docs/analysis/statistical_analysis_plan.md"
    uv_lock_path = project_root / "uv.lock"
    git_commit, git_dirty = git_state(project_root)
    run_hashes = {
        **artifact_binding,
        "input_path": dataset_path.relative_to(project_root).as_posix(),
        "input_sha256": file_sha256(dataset_path),
        "sap_path": sap_path.relative_to(project_root).as_posix(),
        "sap_sha256": file_sha256(sap_path),
        "uv_lock_path": uv_lock_path.relative_to(project_root).as_posix(),
        "uv_lock_sha256": file_sha256(uv_lock_path),
        "notebook_path": notebook_path.relative_to(project_root).as_posix(),
        "notebook_sha256": file_sha256(notebook_path),
        "analysis_source_sha256": analysis_source_sha256,
        "git_commit": git_commit,
        "git_dirty": git_dirty,
        "dirty_source_binding": "git_head_plus_explicit_source_sha256",
    }
    return (run_hashes,)


@app.cell
def _(temporal_models):
    provenance_columns = [
        "exposure_source_id",
        "exposure_snapshot_id",
        "outcome_source_id",
        "outcome_snapshot_id",
        "outcome_lineage_id",
    ]
    provenance_values = {
        column: sorted(temporal_models[column].dropna().astype(str).unique())
        for column in provenance_columns
    }
    if any(len(values) != 1 for values in provenance_values.values()):
        raise ValueError(f"temporal provenance is not singular: {provenance_values}")
    if provenance_values["outcome_source_id"] != ["chicago_health_atlas_life_expectancy"]:
        raise ValueError("registered Atlas outcome source changed")
    analysis_provenance = {key: values[0] for key, values in provenance_values.items()}
    return (analysis_provenance,)


@app.cell
def _(
    analysis_provenance,
    c2_weights,
    full_weights,
    permutations,
    results_authorized,
    run_hashes,
    seed,
):
    manifest = {
        **run_hashes,
        "seed": seed,
        "permutations": permutations,
        "time_zone": "America/Chicago",
        "chp_exposure_source_id": analysis_provenance["exposure_source_id"],
        "chp_exposure_snapshot_id": analysis_provenance["exposure_snapshot_id"],
        "atlas_outcome_source_id": analysis_provenance["outcome_source_id"],
        "atlas_outcome_snapshot_id": analysis_provenance["outcome_snapshot_id"],
        "atlas_outcome_lineage_id": analysis_provenance["outcome_lineage_id"],
        "full_77_weights_checksum": full_weights.checksum,
        "eligible_c2_weights_checksum": c2_weights.checksum,
        "manifest_self_hash_policy": "excluded_to_avoid_recursive_hash",
        "results_authorized": results_authorized,
        "primary_adjusted_models_executed": False,
    }
    return (manifest,)


@app.cell
def _(json, manifest, output_dir):
    (output_dir / "notebook_run_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return


@app.cell
def _(manifest, mo):
    mo.md(
        f"""
    ## Run complete

    The governed inventory contains **{len(manifest["output_inventory"])}** local artifacts.
    Adjusted C1/C2 execution remains withheld, spatial escalation is recorded only for future
    model review, and `results_authorized=false` remains in force.
    """
    )
    return


if __name__ == "__main__":
    app.run()
