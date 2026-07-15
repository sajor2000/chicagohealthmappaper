"""Disclosure-safe readiness assessment for scientific gate progression."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from json import JSONDecodeError
from pathlib import Path
from typing import Any

from chicagohealthmap.governance.s5_scorecard import (
    S5ScorecardError,
    validate_s5_reconciliation_draft_payload,
)


class ReadinessError(ValueError):
    """Governance readiness evidence is missing or invalid."""


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    """Machine-readable non-authorizing readiness report."""

    through: str
    results_authorized: bool
    gates: dict[str, dict[str, Any]]
    blocked_actions: tuple[str, ...]

    def to_jsonable(self) -> dict[str, Any]:
        """Return deterministic JSON-compatible data."""

        return asdict(self)


def _safe_file(root: Path, relative_path: str) -> Path:
    path = root / relative_path
    if path.is_symlink():
        raise ReadinessError(f"readiness evidence is a symlink: {relative_path}")
    if not path.is_file():
        raise ReadinessError(f"readiness evidence is missing: {relative_path}")
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, ValueError) as error:
        raise ReadinessError(f"readiness evidence escapes repository: {relative_path}") from error
    return path


def _read_json(root: Path, relative_path: str) -> dict[str, Any]:
    path = _safe_file(root, relative_path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except JSONDecodeError as error:
        raise ReadinessError(f"readiness evidence is invalid JSON: {relative_path}") from error
    if not isinstance(payload, dict):
        raise ReadinessError(f"readiness evidence must be an object: {relative_path}")
    return payload


def _read_csv(root: Path, relative_path: str) -> list[dict[str, str]]:
    path = _safe_file(root, relative_path)
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
    except csv.Error as error:
        raise ReadinessError(f"readiness evidence is malformed CSV: {relative_path}") from error
    if not rows or not rows[0]:
        raise ReadinessError(f"readiness evidence CSV is empty: {relative_path}")
    return rows


def _gate_2(root: Path) -> dict[str, Any]:
    attestation = _read_json(root, "docs/analysis/gate_2_evidence_packet_attestation.json")
    if (
        attestation.get("gate") != "Gate 2"
        or attestation.get("decision") != "accepted"
        or attestation.get("snapshot_date") != "2026-07-14"
    ):
        raise ReadinessError("Gate 2 evidence packet attestation is invalid")
    screening = _read_csv(root, "sources/literature/pubmed/snapshots/2026-07-14/screening.csv")
    pending = sum(row.get("investigator_review") == "pending" for row in screening)
    return {
        "status": "packet_accepted_screening_pending" if pending else "ready_for_review",
        "evidence_packet_attestation": "accepted",
        "attested_on": attestation["attested_on"],
        "snapshot_date": "2026-07-14",
        "screening_rows": len(screening),
        "pending_screening_decisions": pending,
        "remaining": (
            "complete title/abstract screening, full-text expansion, "
            "comparator/novelty adjudication, and evidence-matrix acceptance"
        ),
    }


def _gate_3(root: Path) -> dict[str, Any]:
    decision = _read_json(root, "outputs/quality/gate_3_decision.json")
    schema = decision.get("schema_evidence", {})
    unverified = schema.get("unverified_positions", 549)
    usable = schema.get("analysis_usable_tables", 0)
    return {
        "status": "closed" if decision.get("status") == "closed" else "open",
        "unverified_positions": unverified,
        "analysis_usable_tables": usable,
        "remaining": (
            "data-owner verification of phenotype, numerator, denominator, "
            "suppression, reliability, capture, geography, and time semantics"
        ),
    }


def _s4(root: Path) -> dict[str, Any]:
    try:
        packet = _read_json(root, "docs/analysis/s4_methods_mapping.json")
    except ReadinessError:
        return {
            "status": "blocked",
            "blocked_by": ("S4 methods dictionary mapping packet",),
            "required_evidence": (
                "accepted ChicagoHealthMap website methods dictionary and candidate field mapping"
            ),
        }
    position_mappings = packet.get("position_mappings", {})
    guarded = {
        name
        for name, mapping in position_mappings.items()
        if isinstance(mapping, dict) and str(mapping.get("status", "")).endswith("_guarded")
    }
    has_case_frame = packet.get("case_study_spatial_frame", {}).get("frame") == "City of Chicago"
    has_core_positions = all(
        concept in position_mappings
        for concept in ("geography", "time_period", "phenotype", "numerator", "capture_rate")
    )
    blocked_by: tuple[str, ...]
    if has_case_frame and has_core_positions:
        status = "methods_dictionary_accepted_position_mapping_guarded"
        blocked_by = (
            "adult-denominator reconstruction guard",
            "subgroup block audit",
            "S6 authorization",
        )
        required_evidence = (
            "complete denominator/subgroup audit, S5 outcome-blinded case scoring, and S6 "
            "signed SAP before final analytic dataset or confirmatory modeling"
        )
        position_mapping_status = "partial_guarded" if guarded else "accepted"
    else:
        status = "methods_dictionary_accepted_mapping_pending"
        blocked_by = ("candidate position mapping acceptance",)
        required_evidence = (
            "accept exact source positions for phenotype, numerator, denominator, suppression, "
            "reliability, capture, geography, and time semantics"
        )
        position_mapping_status = "pending"
    return {
        "status": status,
        "methods_dictionary_status": packet.get("status", "unknown"),
        "analysis_authorized": bool(packet.get("analysis_authorized")) is True,
        "case_study_spatial_frame": packet.get("case_study_spatial_frame", {}).get("frame"),
        "position_mapping_status": position_mapping_status,
        "guarded_concepts": tuple(sorted(guarded)),
        "blocked_by": blocked_by,
        "required_evidence": required_evidence,
    }


def _s5(root: Path, s4_status: str) -> dict[str, Any]:
    try:
        scorecard = _read_json(root, "docs/analysis/s5_case_selection_scorecard.json")
    except ReadinessError:
        return {
            "status": "blocked",
            "blocked_by": ("S4", "outcome-blinded candidate scoring"),
            "required_evidence": (
                "investigator approval of outcome-blinded case-study candidate scores"
            ),
        }
    if (
        scorecard.get("record_type") != "outcome_blinded_case_selection_scorecard_template"
        or scorecard.get("gate") != "S5"
        or scorecard.get("status") != "scorecard_template_ready"
        or scorecard.get("outcome_blinded") is not True
        or scorecard.get("results_authorized") is not False
        or scorecard.get("analysis_authorized") is not False
    ):
        raise ReadinessError("S5 scorecard template is invalid")
    scoring = scorecard.get("scoring_domains")
    candidates = scorecard.get("candidate_shells")
    if not isinstance(scoring, list) or len(scoring) != 8:
        raise ReadinessError("S5 scorecard scoring domains are invalid")
    if not isinstance(candidates, list) or len(candidates) != 2:
        raise ReadinessError("S5 scorecard candidate shells are invalid")
    worksheet_status = "not_built"
    try:
        worksheets = _read_json(root, "docs/analysis/s5_blinded_scoring_artifacts.json")
    except ReadinessError:
        worksheets = {}
    if worksheets:
        if (
            worksheets.get("record_type") != "outcome_blinded_s5_scoring_artifacts_template"
            or worksheets.get("gate") != "S5"
            or worksheets.get("status") != "worksheets_ready_reconciliation_pending"
            or worksheets.get("outcome_blinded") is not True
            or worksheets.get("results_authorized") is not False
        ):
            raise ReadinessError("S5 blinded scoring artifacts are invalid")
        raw_worksheets = worksheets.get("scorer_worksheets")
        reconciliation = worksheets.get("reconciliation_template")
        approval = worksheets.get("approval_record_format")
        if (
            not isinstance(raw_worksheets, list)
            or len(raw_worksheets) != 2
            or not isinstance(reconciliation, dict)
            or reconciliation.get("status") != "pending_reconciliation"
            or not isinstance(approval, dict)
            or approval.get("destination") != "outputs/governance/case_selection.json"
        ):
            raise ReadinessError("S5 worksheet structure is invalid")
        worksheet_status = str(worksheets["status"])
    try:
        draft_payload = _read_json(
            root, "outputs/governance/case_selection_reconciliation_draft.json"
        )
    except ReadinessError:
        draft_payload = {}
    if draft_payload:
        try:
            draft = validate_s5_reconciliation_draft_payload(draft_payload)
        except S5ScorecardError as error:
            raise ReadinessError("S5 reconciliation draft is invalid") from error
        return {
            "status": "reconciled_pending_human_approval",
            "scorecard_status": scorecard["status"],
            "worksheet_status": worksheet_status,
            "reconciliation_status": draft.status,
            "results_authorized": draft.results_authorized,
            "approval_record_path": draft.approval_record_path,
            "s4_dependency_status": s4_status,
            "candidate_shells": tuple(candidate.get("case_id", "") for candidate in candidates),
            "blocked_by": (
                "signed S5 portfolio decision",
                "S6 authorization",
            ),
            "required_evidence": (
                "human approval record at outputs/governance/case_selection.json before "
                "outcome linkage or downstream analysis"
            ),
        }
    return {
        "status": "scorecard_template_ready_scoring_pending",
        "scorecard_status": scorecard["status"],
        "worksheet_status": worksheet_status,
        "s4_dependency_status": s4_status,
        "candidate_shells": tuple(candidate.get("case_id", "") for candidate in candidates),
        "blocked_by": (
            "two independent blinded scores",
            "reconciled scorecard",
            "signed S5 portfolio decision",
            "S6 authorization",
        ),
        "required_evidence": (
            "two independent blinded scores, original/reconciled records, fixed anchors, "
            "and signed portfolio decision before outcome linkage"
        ),
    }


def assess_readiness(root: Path, *, through: str = "S6") -> ReadinessReport:
    """Assess Gate 2/S4-S6 readiness without authorizing analysis."""

    if through != "S6":
        raise ReadinessError("only --through S6 is currently supported")
    resolved_root = root.resolve()
    if not (resolved_root / "pyproject.toml").is_file():
        raise ReadinessError("root is not a ChicagoHealthMap repository")
    gate_2 = _gate_2(resolved_root)
    gate_3 = _gate_3(resolved_root)
    s4 = _s4(resolved_root)
    s5 = _s5(resolved_root, str(s4.get("status", "unknown")))
    gates = {
        "Gate 2": gate_2,
        "Gate 3": gate_3,
        "S4": s4,
        "S5": s5,
        "S6": {
            "status": "blocked",
            "blocked_by": ("S4", "S5"),
            "required_evidence": (
                "signed frozen SAP, study manifest, model shells, sensitivity families, "
                "multiplicity rule, and negative-control decision"
            ),
        },
    }
    return ReadinessReport(
        through=through,
        results_authorized=False,
        gates=gates,
        blocked_actions=(
            "no confirmatory modeling",
            "no Results prose",
            "no case promotion",
            "no final analytic dataset",
            "no combined marimo case-study notebook",
        ),
    )
