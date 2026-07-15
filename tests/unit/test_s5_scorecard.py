from __future__ import annotations

import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.config import PROJECT_ROOT_ENV
from chicagohealthmap.governance.s5_scorecard import build_s5_scorecard_packet


ROOT = Path(__file__).parents[2]


def _copy_s5_fixture(tmp_path: Path) -> Path:
    root = tmp_path / "fixture"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'fixture'\n", encoding="utf-8")
    for relative in [
        "docs/analysis/sap_workbook_spec.json",
        "docs/analysis/s4_methods_mapping.json",
    ]:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return root


def test_s5_scorecard_packet_is_outcome_blinded_and_non_authorizing() -> None:
    packet = build_s5_scorecard_packet(ROOT)

    assert packet.gate == "S5"
    assert packet.status == "scorecard_template_ready"
    assert packet.outcome_blinded is True
    assert packet.results_authorized is False
    assert packet.analysis_authorized is False
    assert packet.case_study_spatial_frame["frame"] == "City of Chicago"
    assert packet.forbidden_information == (
        "life-expectancy values",
        "mortality values",
        "outcome maps",
        "outcome correlations",
        "model results",
        "outcome-linked residuals",
    )
    assert "no final analytic dataset" in packet.blocked_actions


def test_s5_scorecard_packet_preserves_fixed_100_point_anchors() -> None:
    packet = build_s5_scorecard_packet(ROOT)

    assert sum(domain.maximum_points for domain in packet.scoring_domains) == 100
    assert [domain.domain for domain in packet.scoring_domains] == [
        "Community-area usability",
        "Tract usability/precision",
        "Predictor temporal stability",
        "Phenotype interpretability",
        "Comparator definition/period",
        "Evidence and novelty gap",
        "Translation questionability",
        "Distinct portfolio contribution",
    ]
    assert all(
        domain.status in {"PENDING S5", "PENDING S4-S5"} for domain in packet.scoring_domains
    )
    assert packet.portfolio_rules[0].domain == "Cardiometabolic bundle"
    assert packet.portfolio_rules[1].domain == "Portfolio and tie-break"


def test_s5_scorecard_packet_records_candidate_shells_without_scores() -> None:
    packet = build_s5_scorecard_packet(ROOT)

    assert [candidate.case_id for candidate in packet.candidate_shells] == [
        "cardiometabolic_bundle",
        "respiratory_copd",
    ]
    assert all(
        candidate.score_status == "pending_two_blinded_scorers"
        for candidate in packet.candidate_shells
    )
    assert all(candidate.reconciled_score is None for candidate in packet.candidate_shells)
    assert packet.candidate_shells[0].component_conditions == ("hypertension", "diabetes")
    assert packet.candidate_shells[1].component_conditions == ("copd",)


def test_s5_scorecard_cli_writes_json(tmp_path: Path, monkeypatch) -> None:
    root = _copy_s5_fixture(tmp_path)
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(root))
    output = root / "docs/analysis/s5_case_selection_scorecard.json"

    result = CliRunner().invoke(
        app,
        ["governance", "s5-scorecard", "build", "--output", str(output)],
    )

    assert result.exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["record_type"] == "outcome_blinded_case_selection_scorecard_template"
    assert payload["status"] == "scorecard_template_ready"
    assert payload["case_study_spatial_frame"]["frame"] == "City of Chicago"
    assert len(payload["scoring_domains"]) == 8
    assert json.loads(result.stdout)["output_path"].endswith(
        "docs/analysis/s5_case_selection_scorecard.json"
    )
