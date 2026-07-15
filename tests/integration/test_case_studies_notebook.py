from __future__ import annotations

from hashlib import sha256
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from matplotlib import image as mpimg
import pandas as pd


EXPECTED = {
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
    "notebook_run_manifest.json",
}


def _run_notebook(project_root: Path, output_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "uv",
            "run",
            str(project_root / "notebooks" / "02_chicago_case_studies.py"),
            "--output-dir",
            output_dir.as_posix(),
        ],
        cwd=project_root,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )


def _hashes(directory: Path) -> dict[str, str]:
    return {
        path.name: sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.iterdir())
        if path.is_file()
    }


def test_case_studies_notebook_writes_deterministic_governed_outputs() -> None:
    project_root = Path(__file__).parents[2]
    token = uuid.uuid4().hex
    first = Path("outputs") / "notebooks" / f"pytest-{token}-first"
    second = Path("outputs") / "notebooks" / f"pytest-{token}-second"

    first_run = _run_notebook(project_root, first)
    second_run = _run_notebook(project_root, second)
    try:
        assert first_run.returncode == 0, first_run.stderr
        assert second_run.returncode == 0, second_run.stderr
        first_dir, second_dir = project_root / first, project_root / second
        assert {path.name for path in first_dir.iterdir()} == EXPECTED
        assert _hashes(first_dir) == _hashes(second_dir)

        manifest = json.loads((first_dir / "notebook_run_manifest.json").read_text())
        assert manifest["results_authorized"] is False
        assert manifest["primary_adjusted_models_executed"] is False
        assert manifest["time_zone"] == "America/Chicago"
        assert manifest["full_77_weights_checksum"] == (
            "f1a9b8ade1bf4ed1258b54f97dd78a8c710dc51cc03350053c99df59b2de7922"
        )
        assert manifest["eligible_c2_weights_checksum"] == (
            "927384844fbace67e43cd79a2aa757420e026cac1a063f7b4968b784c7e417b5"
        )
        assert set(manifest["output_sha256"]) == EXPECTED - {"notebook_run_manifest.json"}
        assert manifest["manifest_self_hash_policy"] == "excluded_to_avoid_recursive_hash"
        assert manifest["dirty_source_binding"] == "git_head_plus_explicit_source_sha256"
        git_dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=project_root,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
        )
        assert manifest["git_dirty"] is git_dirty
        for name, digest in manifest["output_sha256"].items():
            assert digest == sha256((first_dir / name).read_bytes()).hexdigest()
        for key in ("input", "sap", "uv_lock", "notebook"):
            path = project_root / manifest[f"{key}_path"]
            assert manifest[f"{key}_sha256"] == sha256(path.read_bytes()).hexdigest()
        for relative, digest in manifest["analysis_source_sha256"].items():
            assert digest == sha256((project_root / relative).read_bytes()).hexdigest()

        table_1 = pd.read_csv(first_dir / "table_1_resource_quality.csv")
        required_audit = {
            "rows",
            "disease_measure_eligible_rows",
            "percentage_denominator_rows",
            "suppression_percentage_denominator_rows",
            "missing_percentage_denominator_rows",
            "reliability_available_rows",
            "reliability_available_percentage_denominator_rows",
            "source_position_contracts",
            "direct_first_party_rows",
            "direct_first_party_percentage",
            "disease_measure_unit",
            "reliability_qualification_status",
            "map_population_areas",
            "map_c2_complete_areas",
            "map_c2_incomplete_areas",
            "map_unavailable_areas",
            "qualification_withheld_areas",
        }
        assert required_audit <= set(table_1.columns)
        community = table_1.loc[table_1["geography_type"].eq("chicago_community_area")]
        copd = community.loc[community["condition_id"].eq("copd")].iloc[0]
        assert (copd["disease_measure_eligible_rows"], copd["rows"]) == (457, 462)
        assert set(
            community.loc[community["condition_id"].ne("copd"), "disease_measure_eligible_rows"]
        ) == {462}
        assert set(community["reliability_qualification_status"]) == {
            "withheld_pending_reliability_rule"
        }
        assert set(community["map_population_areas"]) == {77}
        assert set(community["map_c2_complete_areas"]) == {76}
        assert set(community["map_c2_incomplete_areas"]) == {1}
        assert set(community["map_unavailable_areas"]) == {0}
        assert set(community["qualification_withheld_areas"]) == {77}
        tract_rows = table_1.loc[table_1["geography_type"].eq("census_tract")]
        assert (
            tract_rows[["map_population_areas", "map_c2_complete_areas", "map_c2_incomplete_areas"]]
            .isna()
            .all()
            .all()
        )
        table_1_html = (first_dir / "table_1_resource_quality.html").read_text()
        assert "Table 1. Resource quality" in table_1_html
        assert "Eligible rows / exact source rows" in table_1_html

        table_2 = pd.read_csv(first_dir / "table_2_model_readiness_sensitivities.csv")
        required_model = {
            "estimand_id",
            "readiness_status",
            "withholding_reason",
            "contrast_definition",
            "estimate_unit",
            "scale_iqr",
            "ci_label",
            "n",
            "adjustment_status",
            "analysis_status",
            "interpretation_label",
            "model_choice",
            "moran_residual_model_id",
            "moran_escalation_required",
            "weights_checksum",
            "influence_fragile",
        }
        assert required_model <= set(table_2.columns)
        assert set(
            table_2.loc[table_2["row_type"].eq("adjusted_primary_readiness"), "readiness_status"]
        ) == {"withheld_missing_covariates"}
        sensitivities = table_2.loc[table_2["row_type"].eq("supported_sensitivity")]
        assert set(sensitivities["estimate_unit"]) == {
            "life_expectancy_years_per_frozen_IQR_contrast"
        }
        assert set(sensitivities["ci_label"]) == {"95% CI", "97.5% CI"}
        assert set(sensitivities["analysis_status"]) == {"supported_sensitivity_not_primary"}
        assert set(table_2["moran_residual_model_id"]) == {"C1_unadjusted", "C2_unadjusted"}
        table_2_html = (first_dir / "table_2_model_readiness_sensitivities.html").read_text()
        assert "Table 2. Model readiness and supported sensitivities" in table_2_html

        for figure_name in (
            "figure_1_data_flow_coverage.png",
            "figure_2_cardiometabolic_patterns.png",
            "figure_3_copd_patterns.png",
        ):
            pixels = mpimg.imread(first_dir / figure_name)
            assert float(pixels.std()) > 0.02
    finally:
        shutil.rmtree(project_root / first, ignore_errors=True)
        shutil.rmtree(project_root / second, ignore_errors=True)
