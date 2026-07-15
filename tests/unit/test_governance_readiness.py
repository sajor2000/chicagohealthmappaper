from __future__ import annotations

import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.config import PROJECT_ROOT_ENV
from chicagohealthmap.governance.readiness import assess_readiness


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
