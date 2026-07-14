from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def test_data_review_notebook_writes_closed_gate_decision(tmp_path: Path) -> None:
    report = tmp_path / "ehr_quality.json"
    decision = tmp_path / "gate_3_decision.json"
    report.write_text(
        json.dumps(
            {
                "source_id": "fixture",
                "snapshot_id": "fixture_2026-05-27",
                "gate_3_status": "closed",
                "source_rows_read": 0,
                "schema_evidence": {
                    "tables": 21,
                    "field_positions": 549,
                    "verified_positions": 0,
                    "unverified_positions": 549,
                    "analysis_usable_tables": 0,
                },
                "findings": [
                    {
                        "code": "unverified_schema",
                        "severity": "fatal",
                        "message": "schema evidence is unverified",
                        "affected_row_count": 0,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    project_root = Path(__file__).parents[2]
    notebook = project_root / "notebooks" / "01_data_review.py"

    completed = subprocess.run(
        [
            "uv",
            "run",
            str(notebook),
            "--report-path",
            str(report),
            "--decision-path",
            str(decision),
        ],
        cwd=project_root,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(decision.read_text()) == {
        "blocked_analyses": [
            "disease candidate scoring",
            "analysis-ready EHR publication",
            "confirmatory modeling",
        ],
        "blocker_codes": ["unverified_schema"],
        "decision_basis": "schema evidence checkpoint; no source rows or values read",
        "decision_version": 1,
        "gate": "Gate 3",
        "schema_evidence": {
            "analysis_usable_tables": 0,
            "field_positions": 549,
            "tables": 21,
            "unverified_positions": 549,
            "verified_positions": 0,
        },
        "snapshot_id": "fixture_2026-05-27",
        "source_id": "fixture",
        "source_rows_read": 0,
        "status": "closed",
    }


def test_notebook_source_does_not_touch_raw_exports_or_sources() -> None:
    project_root = Path(__file__).parents[2]
    source = (project_root / "notebooks" / "01_data_review.py").read_text()

    assert "sources/" not in source
    assert "data/raw" not in source
    assert "read_csv" not in source
    assert "read_parquet" not in source


def test_data_review_notebook_rejects_a_source_storage_destination(tmp_path: Path) -> None:
    project_root = Path(__file__).parents[2]
    checkpoint = project_root / "outputs" / "quality" / "ehr_quality.json"
    forbidden = project_root / "sources" / "gate_3_decision.json"

    completed = subprocess.run(
        [
            "uv",
            "run",
            str(project_root / "notebooks" / "01_data_review.py"),
            "--report-path",
            str(checkpoint),
            "--decision-path",
            str(forbidden),
        ],
        cwd=project_root,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert completed.returncode != 0
    assert not forbidden.exists()
