from pathlib import Path

import pandas as pd
import pytest

from chicagohealthmap.manuscript.ledgers import LedgerError, verify_ledgers


def _write_record(control_dir: Path, filename: str, record: dict[str, str]) -> None:
    pd.DataFrame([record]).to_csv(control_dir / filename, index=False)


def _valid_claim(**changes: str) -> dict[str, str]:
    claim = {
        "claim_id": "R-001",
        "section": "Results",
        "draft_claim": "The observed proportion was 12%.",
        "claim_class": "result",
        "source_or_artifact_id": "artifact-001",
        "exact_support_location": "estimate.value",
        "population_geography_measure_period_match": "exact",
        "support_strength": "frozen",
        "conflict_or_gap": "",
        "allowed_wording": "was",
        "prohibited_inference": "caused",
        "result_status": "prespecified",
        "owner": "results agent",
        "verified_by": "",
        "verified_date": "",
        "final_text_location": "Results paragraph 1",
    }
    claim.update(changes)
    return claim


def _valid_number(**changes: str) -> dict[str, str]:
    number = {
        "number_id": "N-001",
        "artifact_id": "artifact-001",
        "checksum": "sha256:abc",
        "artifact_field": "estimate.value",
        "code_version": "abc1234",
        "population": "observed CAPriCORN adults",
        "exclusions": "none",
        "geography": "Chicago community area",
        "time_period": "2022",
        "measure": "EHR-diagnosed proportion",
        "unit": "percent",
        "denominator": "1000",
        "raw_value": "0.12",
        "display_value": "12%",
        "uncertainty": "95% CI, 10%-14%",
        "result_status": "prespecified",
        "manuscript_locations": "Results paragraph 1",
    }
    number.update(changes)
    return number


def _valid_ai_use(**changes: str) -> dict[str, str]:
    ai_use = {
        "ai_use_id": "AI-001",
        "platform": "OpenAI Codex",
        "model": "unavailable",
        "manufacturer": "OpenAI",
        "start_date": "2026-07-14",
        "end_date": "2026-07-14",
        "use": "outline design",
        "affected_artifact": "blueprint",
        "human_verifier": "J Doe",
        "verified_date": "2026-07-14",
    }
    ai_use.update(changes)
    return ai_use


def _valid_issue(**changes: str) -> dict[str, str]:
    issue = {
        "issue_id": "I-001",
        "severity": "critical",
        "gate": "M5",
        "description": "Numerical discrepancy",
        "evidence": "review report",
        "owner": "statistical QA human",
        "status": "open",
        "resolution": "",
    }
    issue.update(changes)
    return issue


def test_empty_header_only_ledgers_are_valid(control_dir: Path, contracts) -> None:
    report = verify_ledgers(control_dir, contracts)

    assert report.claims == 0
    assert report.numbers == 0
    assert report.ai_uses == 0
    assert report.open_critical_issues == 0


def test_valid_ledgers_report_counts(control_dir: Path, contracts) -> None:
    _write_record(control_dir, "claim_ledger.csv", _valid_claim())
    _write_record(control_dir, "number_ledger.csv", _valid_number())
    _write_record(control_dir, "ai_use_ledger.csv", _valid_ai_use())
    _write_record(control_dir, "issue_ledger.csv", _valid_issue())

    report = verify_ledgers(control_dir, contracts)

    assert report.claims == 1
    assert report.numbers == 1
    assert report.ai_uses == 1
    assert report.open_critical_issues == 1


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"source_or_artifact_id": ""}, "result claim R-001 requires a frozen artifact"),
        ({"exact_support_location": ""}, "result claim R-001 requires a frozen artifact"),
        ({"support_strength": "draft"}, "result claim R-001 requires a frozen artifact"),
    ],
)
def test_result_claim_requires_frozen_artifact(
    control_dir: Path,
    contracts,
    changes: dict[str, str],
    message: str,
) -> None:
    _write_record(control_dir, "claim_ledger.csv", _valid_claim(**changes))

    with pytest.raises(LedgerError, match=message):
        verify_ledgers(control_dir, contracts)


def test_verified_non_result_claim_requires_independent_verifier(
    control_dir: Path, contracts
) -> None:
    _write_record(
        control_dir,
        "claim_ledger.csv",
        _valid_claim(
            claim_id="M-001",
            claim_class="method",
            support_strength="verified",
            verified_by="",
        ),
    )

    with pytest.raises(
        LedgerError, match="verified claim M-001 lacks an independent verifier"
    ):
        verify_ledgers(control_dir, contracts)


@pytest.mark.parametrize(
    "changes",
    [
        {"human_verifier": ""},
        {"verified_date": ""},
    ],
)
def test_ai_use_requires_human_verification(
    control_dir: Path, contracts, changes: dict[str, str]
) -> None:
    _write_record(control_dir, "ai_use_ledger.csv", _valid_ai_use(**changes))

    with pytest.raises(LedgerError, match="AI-001 lacks human verification"):
        verify_ledgers(control_dir, contracts)


@pytest.mark.parametrize(
    ("filename", "record", "identifier"),
    [
        ("claim_ledger.csv", _valid_claim(), "claim IDs must be unique"),
        ("number_ledger.csv", _valid_number(), "number IDs must be unique"),
        ("ai_use_ledger.csv", _valid_ai_use(), "AI-use IDs must be unique"),
        ("issue_ledger.csv", _valid_issue(), "issue IDs must be unique"),
    ],
)
def test_ledger_ids_must_be_unique(
    control_dir: Path,
    contracts,
    filename: str,
    record: dict[str, str],
    identifier: str,
) -> None:
    pd.DataFrame([record, record]).to_csv(control_dir / filename, index=False)

    with pytest.raises(LedgerError, match=identifier):
        verify_ledgers(control_dir, contracts)


@pytest.mark.parametrize("mutation", ["missing", "extra", "reordered"])
def test_headers_must_match_exact_schema(
    control_dir: Path, contracts, mutation: str
) -> None:
    path = control_dir / "claim_ledger.csv"
    frame = pd.read_csv(path)
    if mutation == "missing":
        frame = frame.drop(columns=["owner"])
    elif mutation == "extra":
        frame["unexpected"] = pd.Series(dtype="object")
    else:
        frame = frame[list(reversed(frame.columns))]
    frame.to_csv(path, index=False)

    with pytest.raises(LedgerError, match="claim_ledger.csv headers must exactly match"):
        verify_ledgers(control_dir, contracts)


def test_missing_ledger_is_a_ledger_error(control_dir: Path, contracts) -> None:
    (control_dir / "issue_ledger.csv").unlink()

    with pytest.raises(LedgerError, match="issue_ledger.csv is required"):
        verify_ledgers(control_dir, contracts)


def test_invalid_record_schema_is_a_ledger_error(control_dir: Path, contracts) -> None:
    _write_record(control_dir, "issue_ledger.csv", _valid_issue(severity="urgent"))

    with pytest.raises(LedgerError, match="issue_ledger.csv row 1 is invalid"):
        verify_ledgers(control_dir, contracts)


def test_only_open_critical_issues_are_counted(control_dir: Path, contracts) -> None:
    records = [
        _valid_issue(issue_id="I-001", severity="critical", status="open"),
        _valid_issue(issue_id="I-002", severity="critical", status="resolved"),
        _valid_issue(issue_id="I-003", severity="important", status="open"),
        _valid_issue(
            issue_id="I-004", severity="critical", status="accepted_by_human"
        ),
    ]
    pd.DataFrame(records).to_csv(control_dir / "issue_ledger.csv", index=False)

    assert verify_ledgers(control_dir, contracts).open_critical_issues == 1
