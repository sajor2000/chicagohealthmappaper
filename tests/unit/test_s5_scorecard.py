from __future__ import annotations

import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.config import PROJECT_ROOT_ENV
from chicagohealthmap.governance.s5_scorecard import (
    build_s5_scorecard_packet,
    build_s5_scoring_artifacts_packet,
)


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


def test_s5_scoring_artifacts_create_two_blinded_worksheets() -> None:
    packet = build_s5_scoring_artifacts_packet(ROOT)

    assert packet.record_type == "outcome_blinded_s5_scoring_artifacts_template"
    assert packet.status == "worksheets_ready_reconciliation_pending"
    assert packet.outcome_blinded is True
    assert packet.results_authorized is False
    assert len(packet.scorer_worksheets) == 2
    assert [worksheet.scorer_id for worksheet in packet.scorer_worksheets] == [
        "blinded_scorer_1",
        "blinded_scorer_2",
    ]
    for worksheet in packet.scorer_worksheets:
        assert worksheet.status == "pending_completion"
        assert worksheet.outcome_information_used is False
        assert len(worksheet.rows) == 16
        assert all(row.score is None for row in worksheet.rows)
        assert all(row.evidence_references for row in worksheet.rows)
        assert all(row.outcome_information_used is False for row in worksheet.rows)
    first_row = packet.scorer_worksheets[0].rows[0]
    assert "docs/analysis/s4_methods_mapping.json" in first_row.evidence_references
    assert "outputs/provenance/variable_lineage.csv" in first_row.evidence_references


def test_s5_scoring_artifacts_define_reconciliation_and_approval_format() -> None:
    packet = build_s5_scoring_artifacts_packet(ROOT)

    assert packet.reconciliation_template.status == "pending_reconciliation"
    assert packet.reconciliation_template.outcome_information_used is False
    assert [entry.case_id for entry in packet.reconciliation_template.entries] == [
        "cardiometabolic_bundle",
        "respiratory_copd",
    ]
    assert all(
        entry.reconciled_total_score is None for entry in packet.reconciliation_template.entries
    )
    assert packet.approval_record_format.destination == "outputs/governance/case_selection.json"
    assert packet.approval_record_format.required_fields == (
        "record_type",
        "gate",
        "status",
        "outcome_blinded",
        "cases",
        "approval",
    )
    assert packet.approval_record_format.case_fields == ("order", "case_id", "display_name")
    assert packet.approval_record_format.approval_fields == ("human", "date", "decision")


def test_s5_scoring_artifacts_preserve_pending_domains_without_approval() -> None:
    packet = build_s5_scoring_artifacts_packet(ROOT)

    rows = packet.scorer_worksheets[0].rows
    by_domain = {(row.candidate_id, row.domain): row for row in rows}
    phenotype = by_domain[("cardiometabolic_bundle", "Phenotype interpretability")]
    novelty = by_domain[("respiratory_copd", "Evidence and novelty gap")]
    assert "docs/analysis/methods_discrepancies.md" in phenotype.evidence_references
    assert "docs/methods/literature_search_protocol.md" in novelty.evidence_references
    assert phenotype.hard_gate_status == "pending"
    assert novelty.hard_gate_status == "pending"


def test_s5_scoring_artifacts_exclude_broad_planning_references() -> None:
    packet = build_s5_scoring_artifacts_packet(ROOT)

    forbidden = {
        "docs/analysis/s5_case_selection_scorecard.json",
        "docs/analysis/statistical_analysis_plan.md",
    }
    row_references = {
        reference
        for worksheet in packet.scorer_worksheets
        for row in worksheet.rows
        for reference in row.evidence_references
    }

    assert row_references.isdisjoint(forbidden)


def test_s5_scoring_artifacts_cli_writes_json(tmp_path: Path, monkeypatch) -> None:
    root = _copy_s5_fixture(tmp_path)
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(root))
    scorecard = root / "docs/analysis/s5_case_selection_scorecard.json"
    scorecard_result = CliRunner().invoke(
        app,
        ["governance", "s5-scorecard", "build", "--output", str(scorecard)],
    )
    assert scorecard_result.exit_code == 0
    output = root / "docs/analysis/s5_blinded_scoring_artifacts.json"

    result = CliRunner().invoke(
        app,
        ["governance", "s5-scorecard", "worksheets", "--output", str(output)],
    )

    assert result.exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["record_type"] == "outcome_blinded_s5_scoring_artifacts_template"
    assert len(payload["scorer_worksheets"]) == 2
    assert payload["approval_record_format"]["destination"] == (
        "outputs/governance/case_selection.json"
    )
    assert json.loads(result.stdout)["output_path"].endswith(
        "docs/analysis/s5_blinded_scoring_artifacts.json"
    )
