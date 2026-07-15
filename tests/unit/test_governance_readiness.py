from __future__ import annotations

import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.config import PROJECT_ROOT_ENV
from chicagohealthmap.governance.readiness import assess_readiness
from chicagohealthmap.governance.s5_scorecard import (
    build_s5_scoring_artifacts_packet,
    write_s5_reconciliation_draft_packet,
)


ROOT = Path(__file__).parents[2]


def _copy_readiness_fixture(tmp_path: Path) -> Path:
    root = tmp_path / "fixture"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'fixture'\n", encoding="utf-8")
    for relative in [
        "docs/analysis/gate_2_evidence_packet_attestation.json",
        "docs/analysis/s4_methods_mapping.json",
        "docs/analysis/s5_blinded_scoring_artifacts.json",
        "docs/analysis/s5_case_selection_scorecard.json",
        "outputs/quality/gate_3_decision.json",
        "sources/literature/pubmed/snapshots/2026-07-14/screening.csv",
    ]:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return root


def _write_completed_s5_artifacts(root: Path) -> Path:
    payload = build_s5_scoring_artifacts_packet(ROOT).to_jsonable()
    payload["status"] = "worksheets_completed_reconciliation_pending"
    for worksheet_index, worksheet in enumerate(payload["scorer_worksheets"]):
        worksheet["status"] = "completed"
        worksheet["outcome_information_used"] = False
        for row in worksheet["rows"]:
            row["outcome_information_used"] = False
            row["hard_gate_status"] = "met"
            row["rationale"] = (
                f"{worksheet['scorer_id']} blinded rationale for "
                f"{row['candidate_id']} / {row['domain']}."
            )
            row["score"] = (
                row["maximum_points"] if worksheet_index == 0 else (row["maximum_points"] - 1)
            )
    input_path = root / "docs/analysis/s5_blinded_scoring_artifacts_completed.json"
    input_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return input_path


def test_readiness_records_gate_2_packet_attestation_but_blocks_analysis() -> None:
    report = assess_readiness(ROOT, through="S6")

    assert report.through == "S6"
    assert report.results_authorized is False
    assert report.gates["Gate 2"]["evidence_packet_attestation"] == "accepted"
    assert report.gates["Gate 2"]["status"] == "packet_accepted_screening_pending"
    assert report.gates["Gate 2"]["pending_screening_decisions"] == 1178
    assert report.gates["Gate 3"]["status"] == "closed"
    assert report.gates["S4"]["status"] == "methods_dictionary_accepted_position_mapping_guarded"
    assert report.gates["S4"]["methods_dictionary_status"] == "website_dictionary_authoritative"
    assert report.gates["S4"]["case_study_spatial_frame"] == "City of Chicago"
    assert report.gates["S4"]["position_mapping_status"] == "partial_guarded"
    assert report.gates["S5"]["status"] == "scorecard_template_ready_scoring_pending"
    assert report.gates["S5"]["scorecard_status"] == "scorecard_template_ready"
    assert report.gates["S5"]["worksheet_status"] == "worksheets_ready_reconciliation_pending"
    assert report.gates["S6"]["status"] == "blocked"
    assert "no confirmatory modeling" in report.blocked_actions


def test_readiness_cli_emits_json_and_check_fails(tmp_path: Path, monkeypatch) -> None:
    root = _copy_readiness_fixture(tmp_path)
    monkeypatch.setenv(PROJECT_ROOT_ENV, str(root))
    runner = CliRunner()

    result = runner.invoke(app, ["governance", "readiness", "--through", "S6"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["gates"]["Gate 2"]["evidence_packet_attestation"] == "accepted"

    check = runner.invoke(app, ["governance", "readiness", "--through", "S6", "--check"])
    assert check.exit_code == 1
    assert "S4-S6 readiness remains blocked" in check.stderr


def test_readiness_reports_s5_human_approval_pending_for_valid_reconciliation_draft(
    tmp_path: Path,
) -> None:
    root = _copy_readiness_fixture(tmp_path)
    completed = _write_completed_s5_artifacts(root)
    write_s5_reconciliation_draft_packet(
        completed,
        root / "outputs/governance/case_selection_reconciliation_draft.json",
    )

    report = assess_readiness(root, through="S6")

    assert report.results_authorized is False
    assert report.gates["S5"]["status"] == "reconciled_pending_human_approval"
    assert report.gates["S5"]["reconciliation_status"] == ("reconciled_pending_human_approval")
    assert report.gates["S5"]["results_authorized"] is False
    assert report.gates["S5"]["approval_record_path"] == ("outputs/governance/case_selection.json")
    assert report.gates["S6"]["status"] == "blocked"
    assert "signed S5 portfolio decision" in report.gates["S5"]["blocked_by"]
