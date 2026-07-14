from dataclasses import dataclass
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Literal, TypeVar

import pandas as pd  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from chicagohealthmap.manuscript.models import ManuscriptContracts


class LedgerError(ValueError):
    """Raised when a manuscript control ledger violates its contract."""


class LedgerModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ClaimRecord(LedgerModel):
    claim_id: str
    section: str
    draft_claim: str
    claim_class: Literal[
        "result",
        "method",
        "resource",
        "novelty",
        "prior_evidence",
        "interpretation",
        "policy",
        "limitation",
    ]
    source_or_artifact_id: str
    exact_support_location: str
    population_geography_measure_period_match: str
    support_strength: str
    conflict_or_gap: str
    allowed_wording: str
    prohibited_inference: str
    result_status: Literal[
        "prespecified", "secondary", "exploratory", "post_hoc", "not_applicable"
    ]
    owner: str
    verified_by: str
    verified_date: date | None
    final_text_location: str

    @field_validator("verified_date", mode="before")
    @classmethod
    def empty_verified_date_is_none(cls, value: object) -> object:
        return None if value == "" else value


class NumberRecord(LedgerModel):
    number_id: str
    artifact_id: str
    checksum: str
    artifact_field: str
    code_version: str
    population: str
    exclusions: str
    geography: str
    time_period: str
    measure: str
    unit: str
    denominator: str
    raw_value: str
    display_value: str
    uncertainty: str
    result_status: Literal["prespecified", "secondary", "exploratory", "post_hoc"]
    manuscript_locations: str


class AiUseRecord(LedgerModel):
    ai_use_id: str
    platform: str
    model: str
    manufacturer: str
    start_date: date
    end_date: date
    use: str
    affected_artifact: str
    human_verifier: str
    verified_date: date | None

    @field_validator("verified_date", mode="before")
    @classmethod
    def empty_verified_date_is_none(cls, value: object) -> object:
        return None if value == "" else value


class IssueRecord(LedgerModel):
    issue_id: str
    severity: Literal["critical", "important", "minor"]
    gate: str
    description: str
    evidence: str
    owner: str
    status: Literal["open", "resolved", "accepted_by_human"]
    resolution: str


@dataclass(frozen=True)
class LedgerReport:
    claims: int
    numbers: int
    ai_uses: int
    open_critical_issues: int


_CLAIM_HEADERS = tuple(ClaimRecord.model_fields)
_NUMBER_HEADERS = tuple(NumberRecord.model_fields)
_AI_USE_HEADERS = tuple(AiUseRecord.model_fields)
_ISSUE_HEADERS = tuple(IssueRecord.model_fields)

_Record = TypeVar("_Record", bound=LedgerModel)


def _read_records(
    control_dir: Path,
    filename: str,
    headers: tuple[str, ...],
    model: type[_Record],
) -> list[_Record]:
    path = control_dir / filename
    if not path.is_file():
        raise LedgerError(f"{filename} is required")
    try:
        frame = pd.read_csv(path, keep_default_na=False, dtype=str)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise LedgerError(f"{filename} is not a readable ledger: {error}") from error
    if tuple(frame.columns) != headers:
        raise LedgerError(
            f"{filename} headers must exactly match: {', '.join(headers)}"
        )

    records: list[_Record] = []
    for row_number, row in enumerate(frame.to_dict("records"), start=1):
        try:
            records.append(model.model_validate(row))
        except ValidationError as error:
            raise LedgerError(f"{filename} row {row_number} is invalid: {error}") from error
    return records


def _require_unique(
    records: Sequence[LedgerModel], field: str, label: str
) -> None:
    identifiers = [str(getattr(record, field)) for record in records]
    if len(set(identifiers)) != len(identifiers):
        raise LedgerError(f"{label} IDs must be unique")


def verify_ledgers(
    control_dir: Path, contracts: ManuscriptContracts
) -> LedgerReport:
    """Validate all manuscript ledgers and return their gate-relevant counts."""
    if not isinstance(contracts, ManuscriptContracts):
        raise TypeError("contracts must be a ManuscriptContracts instance")

    claims = _read_records(
        control_dir, "claim_ledger.csv", _CLAIM_HEADERS, ClaimRecord
    )
    numbers = _read_records(
        control_dir, "number_ledger.csv", _NUMBER_HEADERS, NumberRecord
    )
    ai_uses = _read_records(
        control_dir, "ai_use_ledger.csv", _AI_USE_HEADERS, AiUseRecord
    )
    issues = _read_records(
        control_dir, "issue_ledger.csv", _ISSUE_HEADERS, IssueRecord
    )

    _require_unique(claims, "claim_id", "claim")
    _require_unique(numbers, "number_id", "number")
    _require_unique(ai_uses, "ai_use_id", "AI-use")
    _require_unique(issues, "issue_id", "issue")

    for claim in claims:
        if claim.claim_class == "result" and (
            not claim.source_or_artifact_id.strip()
            or not claim.exact_support_location.strip()
            or claim.support_strength != "frozen"
        ):
            raise LedgerError(
                f"result claim {claim.claim_id} requires a frozen artifact"
            )
        if (
            claim.claim_class != "result"
            and claim.support_strength == "verified"
            and not claim.verified_by.strip()
        ):
            raise LedgerError(
                f"verified claim {claim.claim_id} lacks an independent verifier"
            )

    for record in ai_uses:
        if not record.human_verifier.strip() or record.verified_date is None:
            raise LedgerError(f"{record.ai_use_id} lacks human verification")

    return LedgerReport(
        claims=len(claims),
        numbers=len(numbers),
        ai_uses=len(ai_uses),
        open_critical_issues=sum(
            issue.severity == "critical" and issue.status == "open"
            for issue in issues
        ),
    )
