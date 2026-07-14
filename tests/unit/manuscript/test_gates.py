from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.manuscript.gates import (
    ManuscriptGateError,
    assert_results_authorized,
    evaluate_manuscript_gates,
)


def _write_gate(root: Path, gate: str, payload: object) -> None:
    directory = root / "outputs" / "governance" / "gates"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{gate}.json").write_text(
        json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8"
    )


def _write_authorized_gates(root: Path) -> Path:
    artifact = root / "outputs" / "frozen" / "primary.json"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b'{"estimate": 0.12}\n')
    for gate in ("S4", "S5", "S6"):
        _write_gate(root, gate, {"gate": gate, "status": "passed"})
    _write_gate(
        root,
        "S7",
        {
            "gate": "S7",
            "status": "passed",
            "artifacts": [
                {
                    "artifact_id": "primary-estimate",
                    "path": "outputs/frozen/primary.json",
                    "sha256": sha256(artifact.read_bytes()).hexdigest(),
                }
            ],
        },
    )
    return artifact


def test_results_are_blocked_without_s7(tmp_project) -> None:
    for gate in ("S4", "S5", "S6"):
        tmp_project.write_gate(gate, "passed")
    tmp_project.write_gate("S7", "open")

    with pytest.raises(ManuscriptGateError, match="S7 must pass"):
        assert_results_authorized(tmp_project.paths)


def test_s7_pass_without_frozen_artifact_checksums_is_invalid(tmp_project) -> None:
    for gate in ("S4", "S5", "S6", "S7"):
        tmp_project.write_gate(gate, "passed")

    with pytest.raises(
        ManuscriptGateError, match="S7 requires frozen artifact checksums"
    ):
        assert_results_authorized(tmp_project.paths)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("{", "S4 gate record is not valid JSON"),
        ("[]", "S4 gate record must be an object"),
        ('{"gate":"S4","status":"unknown"}', "S4 gate status is invalid"),
        ('{"gate":"S5","status":"passed"}', "S4 gate identity mismatch"),
    ],
)
def test_gate_records_fail_closed(
    tmp_project, raw: str, message: str
) -> None:
    gate_path = tmp_project.root / "outputs" / "governance" / "gates" / "S4.json"
    gate_path.parent.mkdir(parents=True)
    gate_path.write_text(raw, encoding="utf-8")

    with pytest.raises(ManuscriptGateError, match=message):
        evaluate_manuscript_gates(tmp_project.paths)


@pytest.mark.parametrize("gate", ["S5", "S6", "S7"])
def test_passed_scientific_gate_requires_all_predecessors(
    tmp_project, gate: str
) -> None:
    tmp_project.write_gate(gate, "passed")

    with pytest.raises(
        ManuscriptGateError, match=rf"{gate} cannot pass before"
    ):
        evaluate_manuscript_gates(tmp_project.paths)


@pytest.mark.parametrize(
    "artifacts",
    [
        [],
        ["not-an-object"],
        [{"artifact_id": "a", "path": "a", "sha256": "0" * 64, "extra": "x"}],
        [{"artifact_id": "", "path": "a", "sha256": "0" * 64}],
        [{"artifact_id": "same", "path": "a", "sha256": "0" * 64},
         {"artifact_id": "same", "path": "b", "sha256": "0" * 64}],
    ],
)
def test_s7_artifact_inventory_requires_exact_schema_and_unique_nonblank_ids(
    tmp_project, artifacts: object
) -> None:
    for gate in ("S4", "S5", "S6"):
        tmp_project.write_gate(gate, "passed")
    _write_gate(
        tmp_project.root,
        "S7",
        {"gate": "S7", "status": "passed", "artifacts": artifacts},
    )

    with pytest.raises(
        ManuscriptGateError, match="S7 requires frozen artifact checksums"
    ):
        assert_results_authorized(tmp_project.paths)


@pytest.mark.parametrize("relative_path", ["../escape.txt", "/tmp/escape.txt"])
def test_s7_artifacts_cannot_escape_repository(
    tmp_project, relative_path: str
) -> None:
    for gate in ("S4", "S5", "S6"):
        tmp_project.write_gate(gate, "passed")
    _write_gate(
        tmp_project.root,
        "S7",
        {
            "gate": "S7",
            "status": "passed",
            "artifacts": [
                {"artifact_id": "escape", "path": relative_path, "sha256": "0" * 64}
            ],
        },
    )

    with pytest.raises(ManuscriptGateError, match="escapes repository root"):
        assert_results_authorized(tmp_project.paths)


def test_s7_artifacts_reject_symlinks(tmp_project, tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside-artifact.txt"
    outside.write_text("outside\n", encoding="utf-8")
    linked = tmp_project.root / "outputs" / "frozen" / "linked.txt"
    linked.parent.mkdir(parents=True)
    linked.symlink_to(outside)
    for gate in ("S4", "S5", "S6"):
        tmp_project.write_gate(gate, "passed")
    _write_gate(
        tmp_project.root,
        "S7",
        {
            "gate": "S7",
            "status": "passed",
            "artifacts": [
                {
                    "artifact_id": "linked",
                    "path": "outputs/frozen/linked.txt",
                    "sha256": sha256(outside.read_bytes()).hexdigest(),
                }
            ],
        },
    )

    with pytest.raises(ManuscriptGateError, match="must not use symlinks"):
        assert_results_authorized(tmp_project.paths)


def test_s7_artifact_checksum_must_match(tmp_project) -> None:
    artifact = _write_authorized_gates(tmp_project.root)
    artifact.write_text("tampered\n", encoding="utf-8")

    with pytest.raises(
        ManuscriptGateError, match="S7 artifact checksum mismatch: primary-estimate"
    ):
        assert_results_authorized(tmp_project.paths)


def test_valid_s7_authorizes_results_and_report_is_deterministic(tmp_project) -> None:
    _write_authorized_gates(tmp_project.root)

    assert_results_authorized(tmp_project.paths)
    report = evaluate_manuscript_gates(tmp_project.paths)

    assert report.passed == ("M0", "M1", "M2", "M3", "M4")
    assert report.open == ("S8",)
    assert report.blocked == ("M5", "M6", "M7")
    assert report.results_authorized is True


def test_cli_returns_nonzero_for_open_required_gate(tmp_project, monkeypatch) -> None:
    monkeypatch.chdir(tmp_project.root)

    result = CliRunner().invoke(app, ["manuscript", "gates", "--check"])

    assert result.exit_code == 1
    assert "Manuscript gates failed" in result.output


def test_cli_requires_check_flag(tmp_project, monkeypatch) -> None:
    monkeypatch.chdir(tmp_project.root)

    result = CliRunner().invoke(app, ["manuscript", "gates"])

    assert result.exit_code != 0
    assert "gate validation requires --check" in result.output


def test_cli_prints_deterministic_valid_report(tmp_project, monkeypatch) -> None:
    _write_authorized_gates(tmp_project.root)
    monkeypatch.chdir(tmp_project.root)

    result = CliRunner().invoke(app, ["manuscript", "gates", "--check"])

    assert result.exit_code == 0
    assert json.loads(result.stdout) == {
        "blocked": ["M5", "M6", "M7"],
        "open": ["S8"],
        "passed": ["M0", "M1", "M2", "M3", "M4"],
        "results_authorized": True,
    }


def test_cli_fails_for_open_critical_issue(tmp_project, monkeypatch) -> None:
    _write_authorized_gates(tmp_project.root)
    control = tmp_project.root / "outputs" / "manuscript" / "control"
    control.mkdir(parents=True)
    headers = {
        "claim_ledger.csv": [
            "claim_id", "section", "draft_claim", "claim_class",
            "source_or_artifact_id", "exact_support_location",
            "population_geography_measure_period_match", "support_strength",
            "conflict_or_gap", "allowed_wording", "prohibited_inference",
            "result_status", "owner", "verified_by", "verified_date",
            "final_text_location",
        ],
        "number_ledger.csv": [
            "number_id", "artifact_id", "checksum", "artifact_field", "code_version",
            "population", "exclusions", "geography", "time_period", "measure", "unit",
            "denominator", "raw_value", "display_value", "uncertainty", "result_status",
            "manuscript_locations",
        ],
        "ai_use_ledger.csv": [
            "ai_use_id", "platform", "model", "manufacturer", "start_date", "end_date",
            "use", "affected_artifact", "human_verifier", "verified_date",
        ],
        "issue_ledger.csv": [
            "issue_id", "severity", "gate", "description", "evidence", "owner", "status",
            "resolution",
        ],
    }
    for filename, columns in headers.items():
        pd.DataFrame(columns=columns).to_csv(control / filename, index=False)
    pd.DataFrame(
        [{
            "issue_id": "I-001", "severity": "critical", "gate": "M5",
            "description": "Numerical discrepancy", "evidence": "", "owner": "",
            "status": "open", "resolution": "",
        }]
    ).to_csv(control / "issue_ledger.csv", index=False)
    monkeypatch.chdir(tmp_project.root)

    result = CliRunner().invoke(app, ["manuscript", "gates", "--check"])

    assert result.exit_code == 1
    assert "open critical manuscript issue" in result.output
