"""Outcome-blinded S5 case-selection scorecard template."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from json import JSONDecodeError
from pathlib import Path
from typing import Any


class S5ScorecardError(ValueError):
    """S5 scorecard evidence is missing or invalid."""


@dataclass(frozen=True, slots=True)
class ScorecardDomain:
    """One fixed S5 scorecard scoring domain."""

    domain: str
    maximum_points: int
    fixed_scoring_rule: str
    hard_gate: str
    required_evidence: str
    narrative_sap_section: str
    status: str


@dataclass(frozen=True, slots=True)
class CandidateShell:
    """Outcome-blinded candidate shell; no scores or result fields."""

    case_id: str
    display_name: str
    component_conditions: tuple[str, ...]
    score_status: str
    reconciled_score: int | None


@dataclass(frozen=True, slots=True)
class S5ScorecardPacket:
    """Machine-readable, non-authorizing S5 scorecard template."""

    record_type: str
    gate: str
    status: str
    outcome_blinded: bool
    analysis_authorized: bool
    results_authorized: bool
    case_study_spatial_frame: dict[str, str]
    source_scope: dict[str, str]
    scoring_domains: tuple[ScorecardDomain, ...]
    portfolio_rules: tuple[ScorecardDomain, ...]
    candidate_shells: tuple[CandidateShell, ...]
    forbidden_information: tuple[str, ...]
    blocked_actions: tuple[str, ...]
    required_next_evidence: tuple[str, ...]

    def to_jsonable(self) -> dict[str, Any]:
        """Return deterministic JSON-compatible data."""

        return asdict(self)


def _safe_file(root: Path, relative_path: str) -> Path:
    path = root / relative_path
    if path.is_symlink():
        raise S5ScorecardError(f"S5 scorecard evidence is a symlink: {relative_path}")
    if not path.is_file():
        raise S5ScorecardError(f"S5 scorecard evidence is missing: {relative_path}")
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, ValueError) as error:
        raise S5ScorecardError(
            f"S5 scorecard evidence escapes repository: {relative_path}"
        ) from error
    return path


def _read_json(root: Path, relative_path: str) -> dict[str, Any]:
    try:
        payload = json.loads(_safe_file(root, relative_path).read_text(encoding="utf-8"))
    except JSONDecodeError as error:
        raise S5ScorecardError(f"S5 scorecard evidence is invalid JSON: {relative_path}") from error
    if not isinstance(payload, dict):
        raise S5ScorecardError(f"S5 scorecard evidence must be an object: {relative_path}")
    return payload


def _case_selection_rows(sap: dict[str, Any]) -> list[dict[str, Any]]:
    annexes = sap.get("annexes")
    if not isinstance(annexes, list):
        raise S5ScorecardError("SAP workbook spec contains no annexes")
    for annex in annexes:
        if isinstance(annex, dict) and annex.get("name") == "Case Selection":
            rows = annex.get("rows")
            if isinstance(rows, list) and rows:
                if all(isinstance(row, dict) for row in rows):
                    return rows
    raise S5ScorecardError("SAP workbook spec contains no Case Selection rows")


def _domain_from_row(row: dict[str, Any]) -> ScorecardDomain:
    try:
        maximum_points = int(row["Maximum Points"])
    except (KeyError, TypeError, ValueError) as error:
        raise S5ScorecardError("Case Selection row has invalid points") from error
    fields = {
        "domain": row.get("Domain"),
        "fixed_scoring_rule": row.get("Fixed Scoring Rule"),
        "hard_gate": row.get("Hard Gate"),
        "required_evidence": row.get("Required Evidence"),
        "narrative_sap_section": row.get("Narrative SAP Section"),
        "status": row.get("Status"),
    }
    if any(not isinstance(value, str) or not value for value in fields.values()):
        raise S5ScorecardError("Case Selection row is incomplete")
    return ScorecardDomain(maximum_points=maximum_points, **fields)  # type: ignore[arg-type]


def _validate_s4_packet(packet: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    if packet.get("status") != "website_dictionary_authoritative":
        raise S5ScorecardError("S4 methods dictionary is not accepted")
    if packet.get("analysis_authorized") is not False:
        raise S5ScorecardError("S4 packet must not authorize analysis")
    frame = packet.get("case_study_spatial_frame")
    scope = packet.get("source_scope")
    mappings = packet.get("position_mappings")
    if (
        not isinstance(frame, dict)
        or frame.get("frame") != "City of Chicago"
        or not isinstance(scope, dict)
        or scope.get("geographic_scope") != "six-county Chicagoland"
        or not isinstance(mappings, dict)
    ):
        raise S5ScorecardError("S4 packet does not define the Chicago case-study frame")
    required = {"geography", "time_period", "phenotype", "numerator", "capture_rate"}
    if not required.issubset(mappings):
        raise S5ScorecardError("S4 packet lacks core guarded position mappings")
    return (
        {str(key): str(value) for key, value in frame.items()},
        {str(key): str(value) for key, value in scope.items()},
    )


def build_s5_scorecard_packet(root: Path) -> S5ScorecardPacket:
    """Build the non-authorizing, outcome-blinded S5 scorecard template."""

    resolved_root = root.resolve()
    sap = _read_json(resolved_root, "docs/analysis/sap_workbook_spec.json")
    s4 = _read_json(resolved_root, "docs/analysis/s4_methods_mapping.json")
    frame, scope = _validate_s4_packet(s4)
    domains = tuple(_domain_from_row(row) for row in _case_selection_rows(sap))
    scoring = tuple(domain for domain in domains if domain.maximum_points > 0)
    portfolio = tuple(domain for domain in domains if domain.maximum_points == 0)
    if sum(domain.maximum_points for domain in scoring) != 100:
        raise S5ScorecardError("S5 scorecard scoring domains must sum to 100")
    if len(scoring) != 8 or len(portfolio) != 2:
        raise S5ScorecardError("S5 scorecard domain structure is invalid")
    return S5ScorecardPacket(
        record_type="outcome_blinded_case_selection_scorecard_template",
        gate="S5",
        status="scorecard_template_ready",
        outcome_blinded=True,
        analysis_authorized=False,
        results_authorized=False,
        case_study_spatial_frame=frame,
        source_scope=scope,
        scoring_domains=scoring,
        portfolio_rules=portfolio,
        candidate_shells=(
            CandidateShell(
                case_id="cardiometabolic_bundle",
                display_name="Cardiometabolic bundle",
                component_conditions=("hypertension", "diabetes"),
                score_status="pending_two_blinded_scorers",
                reconciled_score=None,
            ),
            CandidateShell(
                case_id="respiratory_copd",
                display_name="Respiratory COPD candidate",
                component_conditions=("copd",),
                score_status="pending_two_blinded_scorers",
                reconciled_score=None,
            ),
        ),
        forbidden_information=(
            "life-expectancy values",
            "mortality values",
            "outcome maps",
            "outcome correlations",
            "model results",
            "outcome-linked residuals",
        ),
        blocked_actions=(
            "no outcome unblinding",
            "no confirmatory modeling",
            "no Results prose",
            "no final analytic dataset",
            "no combined marimo case-study notebook",
        ),
        required_next_evidence=(
            "two independent blinded scorer worksheets",
            "original and reconciled scores",
            "disagreement disposition",
            "signed S5 portfolio decision",
        ),
    )


def write_s5_scorecard_packet(root: Path, output: Path) -> Path:
    """Write the S5 scorecard template as deterministic JSON."""

    packet = build_s5_scorecard_packet(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(packet.to_jsonable(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return output
