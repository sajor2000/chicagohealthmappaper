"""Outcome-blinded S5 case-selection scorecard template."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from hashlib import sha256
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


@dataclass(frozen=True, slots=True)
class WorksheetRow:
    """One scorer row for one candidate-domain combination."""

    candidate_id: str
    candidate_display_name: str
    domain: str
    maximum_points: int
    fixed_scoring_rule: str
    hard_gate: str
    required_evidence: str
    score: int | None
    evidence_references: tuple[str, ...]
    rationale: str | None
    hard_gate_status: str
    outcome_information_used: bool


@dataclass(frozen=True, slots=True)
class ScorerWorksheet:
    """One blinded scorer worksheet template."""

    scorer_id: str
    status: str
    outcome_blinded_attestation: str
    outcome_information_used: bool
    rows: tuple[WorksheetRow, ...]


@dataclass(frozen=True, slots=True)
class ReconciliationEntry:
    """One candidate reconciliation placeholder."""

    case_id: str
    reconciled_total_score: int | None
    disagreement_disposition: str | None
    hard_gate_disposition: str
    promoted: bool | None


@dataclass(frozen=True, slots=True)
class ReconciliationTemplate:
    """Outcome-blinded reconciliation record template."""

    status: str
    outcome_information_used: bool
    entries: tuple[ReconciliationEntry, ...]
    portfolio_decision: str


@dataclass(frozen=True, slots=True)
class ApprovalRecordFormat:
    """Case-selection approval record format expected by manuscript control."""

    destination: str
    required_fields: tuple[str, ...]
    case_fields: tuple[str, ...]
    approval_fields: tuple[str, ...]
    required_values: dict[str, Any]


@dataclass(frozen=True, slots=True)
class S5ScoringArtifactsPacket:
    """Two scorer worksheets plus reconciliation and approval-record templates."""

    record_type: str
    gate: str
    status: str
    source_scorecard_path: str
    source_scorecard_sha256: str
    outcome_blinded: bool
    results_authorized: bool
    scorer_worksheets: tuple[ScorerWorksheet, ...]
    reconciliation_template: ReconciliationTemplate
    approval_record_format: ApprovalRecordFormat
    forbidden_information: tuple[str, ...]
    blocked_actions: tuple[str, ...]

    def to_jsonable(self) -> dict[str, Any]:
        """Return deterministic JSON-compatible data."""

        return asdict(self)


_DOMAIN_EVIDENCE_REFERENCES: dict[str, tuple[str, ...]] = {
    "Community-area usability": (
        "docs/analysis/s4_methods_mapping.json",
        "outputs/provenance/variable_lineage.csv",
        "docs/analysis/data_dictionary.md",
    ),
    "Tract usability/precision": (
        "docs/analysis/s4_methods_mapping.json",
        "docs/analysis/methods_discrepancies.md",
        "outputs/provenance/variable_lineage.csv",
    ),
    "Predictor temporal stability": (
        "docs/analysis/s4_methods_mapping.json",
        "docs/analysis/methods_discrepancies.md",
        "docs/methods/data_sources.md",
    ),
    "Phenotype interpretability": (
        "docs/analysis/s4_methods_mapping.json",
        "docs/analysis/methods_discrepancies.md",
        "docs/analysis/data_dictionary.md",
    ),
    "Comparator definition/period": (
        "config/source_registry.yml",
        "docs/methods/data_sources.md",
        "outputs/provenance/variable_lineage.csv",
    ),
    "Evidence and novelty gap": (
        "docs/methods/literature_search_protocol.md",
        "sources/literature/pubmed/snapshots/2026-07-14/records.csv",
        "sources/literature/paperclip/snapshots/2026-07-14/verified_corpus.md",
    ),
    "Translation questionability": (
        "docs/analysis/s4_methods_mapping.json",
        "sources/public/_registry/acquisition_matrix.csv",
        "outputs/provenance/variable_lineage.csv",
    ),
    "Distinct portfolio contribution": (
        "docs/analysis/s4_methods_mapping.json",
        "docs/methods/literature_search_protocol.md",
        "sources/literature/pubmed/snapshots/2026-07-14/records.csv",
    ),
}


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


def _scorecard_path(root: Path) -> Path:
    return _safe_file(root, "docs/analysis/s5_case_selection_scorecard.json")


def _load_scorecard_packet(root: Path) -> S5ScorecardPacket:
    return build_s5_scorecard_packet(root)


def _worksheet_rows(packet: S5ScorecardPacket) -> tuple[WorksheetRow, ...]:
    return tuple(
        WorksheetRow(
            candidate_id=candidate.case_id,
            candidate_display_name=candidate.display_name,
            domain=domain.domain,
            maximum_points=domain.maximum_points,
            fixed_scoring_rule=domain.fixed_scoring_rule,
            hard_gate=domain.hard_gate,
            required_evidence=domain.required_evidence,
            score=None,
            evidence_references=_DOMAIN_EVIDENCE_REFERENCES[domain.domain],
            rationale=None,
            hard_gate_status="pending",
            outcome_information_used=False,
        )
        for candidate in packet.candidate_shells
        for domain in packet.scoring_domains
    )


def build_s5_scoring_artifacts_packet(root: Path) -> S5ScoringArtifactsPacket:
    """Build two blinded scorer worksheets plus reconciliation/approval templates."""

    resolved_root = root.resolve()
    scorecard_path = _scorecard_path(resolved_root)
    packet = _load_scorecard_packet(resolved_root)
    rows = _worksheet_rows(packet)
    worksheets = tuple(
        ScorerWorksheet(
            scorer_id=f"blinded_scorer_{index}",
            status="pending_completion",
            outcome_blinded_attestation=(
                "Complete without life-expectancy values, mortality values, outcome maps, "
                "outcome correlations, model results, or outcome-linked residuals."
            ),
            outcome_information_used=False,
            rows=rows,
        )
        for index in (1, 2)
    )
    return S5ScoringArtifactsPacket(
        record_type="outcome_blinded_s5_scoring_artifacts_template",
        gate="S5",
        status="worksheets_ready_reconciliation_pending",
        source_scorecard_path="docs/analysis/s5_case_selection_scorecard.json",
        source_scorecard_sha256=sha256(scorecard_path.read_bytes()).hexdigest(),
        outcome_blinded=True,
        results_authorized=False,
        scorer_worksheets=worksheets,
        reconciliation_template=ReconciliationTemplate(
            status="pending_reconciliation",
            outcome_information_used=False,
            entries=tuple(
                ReconciliationEntry(
                    case_id=candidate.case_id,
                    reconciled_total_score=None,
                    disagreement_disposition=None,
                    hard_gate_disposition="pending",
                    promoted=None,
                )
                for candidate in packet.candidate_shells
            ),
            portfolio_decision="pending_signed_S5_decision",
        ),
        approval_record_format=ApprovalRecordFormat(
            destination="outputs/governance/case_selection.json",
            required_fields=(
                "record_type",
                "gate",
                "status",
                "outcome_blinded",
                "cases",
                "approval",
            ),
            case_fields=("order", "case_id", "display_name"),
            approval_fields=("human", "date", "decision"),
            required_values={
                "record_type": "outcome_blinded_case_selection",
                "gate": "S5",
                "status": "approved",
                "outcome_blinded": True,
            },
        ),
        forbidden_information=packet.forbidden_information,
        blocked_actions=packet.blocked_actions,
    )


def write_s5_scoring_artifacts_packet(root: Path, output: Path) -> Path:
    """Write S5 blinded scorer worksheet artifacts as deterministic JSON."""

    packet = build_s5_scoring_artifacts_packet(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(packet.to_jsonable(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return output


def write_s5_scorecard_packet(root: Path, output: Path) -> Path:
    """Write the S5 scorecard template as deterministic JSON."""

    packet = build_s5_scorecard_packet(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(packet.to_jsonable(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return output
