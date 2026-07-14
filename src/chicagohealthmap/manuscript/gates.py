"""Fail-closed scientific and manuscript gate evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from json import JSONDecodeError
from pathlib import Path
import re
from typing import Any

from chicagohealthmap.config import ProjectPaths
from chicagohealthmap.manuscript.contracts import load_manuscript_contracts


class ManuscriptGateError(ValueError):
    """Raised when gate evidence is invalid or does not authorize an action."""


@dataclass(frozen=True, slots=True)
class GateReport:
    """Deterministically ordered manuscript and scientific gate state."""

    passed: tuple[str, ...]
    open: tuple[str, ...]
    blocked: tuple[str, ...]
    results_authorized: bool


_SCIENTIFIC_GATES = ("S4", "S5", "S6", "S7", "S8")
_RESULT_GATES = _SCIENTIFIC_GATES[:4]
_VALID_STATUSES = frozenset({"passed", "open", "blocked"})
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_ARTIFACT_FIELDS = frozenset({"artifact_id", "path", "sha256"})


def _gate_path(root: Path, gate: str) -> Path:
    return root / "outputs" / "governance" / "gates" / f"{gate}.json"


def _read_gate_record(root: Path, gate: str) -> dict[str, Any] | None:
    path = _gate_path(root, gate)
    if not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except JSONDecodeError as error:
        raise ManuscriptGateError(f"{gate} gate record is not valid JSON") from error
    except (OSError, UnicodeError) as error:
        raise ManuscriptGateError(f"{gate} gate record cannot be read") from error
    if not isinstance(loaded, dict):
        raise ManuscriptGateError(f"{gate} gate record must be an object")
    if loaded.get("gate") != gate:
        raise ManuscriptGateError(f"{gate} gate identity mismatch")
    status = loaded.get("status")
    if not isinstance(status, str) or status not in _VALID_STATUSES:
        raise ManuscriptGateError(f"{gate} gate status is invalid")
    expected_fields = {"gate", "status"}
    if gate == "S7" and status == "passed":
        if set(loaded) not in (expected_fields, expected_fields | {"artifacts"}):
            raise ManuscriptGateError("S7 requires frozen artifact checksums")
    elif set(loaded) != expected_fields:
        raise ManuscriptGateError(f"{gate} gate record fields are invalid")
    return loaded


def _read_scientific_gates(root: Path) -> dict[str, str]:
    statuses: dict[str, str] = {}
    for gate in _SCIENTIFIC_GATES:
        record = _read_gate_record(root, gate)
        statuses[gate] = "missing" if record is None else record["status"]

    for index, gate in enumerate(_RESULT_GATES[1:], start=1):
        if statuses[gate] != "passed":
            continue
        missing = tuple(
            predecessor
            for predecessor in _RESULT_GATES[:index]
            if statuses[predecessor] != "passed"
        )
        if missing:
            raise ManuscriptGateError(
                f"{gate} cannot pass before {', '.join(missing)}"
            )
    return statuses


def _path_uses_symlink(root: Path, relative: Path) -> bool:
    candidate = root
    for part in relative.parts:
        candidate /= part
        if candidate.is_symlink():
            return True
    return False


def _validate_s7_artifacts(root: Path) -> None:
    record = _read_gate_record(root, "S7")
    artifacts = None if record is None else record.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        raise ManuscriptGateError("S7 requires frozen artifact checksums")

    identifiers: list[str] = []
    for artifact in artifacts:
        if not isinstance(artifact, dict) or set(artifact) != _ARTIFACT_FIELDS:
            raise ManuscriptGateError("S7 requires frozen artifact checksums")
        artifact_id = artifact.get("artifact_id")
        raw_path = artifact.get("path")
        digest = artifact.get("sha256")
        if (
            not isinstance(artifact_id, str)
            or not artifact_id.strip()
            or artifact_id != artifact_id.strip()
            or not isinstance(raw_path, str)
            or not raw_path
            or not isinstance(digest, str)
            or _SHA256.fullmatch(digest) is None
        ):
            raise ManuscriptGateError("S7 requires frozen artifact checksums")
        identifiers.append(artifact_id)

    if len(set(identifiers)) != len(identifiers):
        raise ManuscriptGateError("S7 requires frozen artifact checksums")

    for artifact in artifacts:
        artifact_id = artifact["artifact_id"]
        raw_path = artifact["path"]
        digest = artifact["sha256"]
        relative = Path(raw_path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ManuscriptGateError("S7 artifact escapes repository root")
        if _path_uses_symlink(root, relative):
            raise ManuscriptGateError("S7 artifact paths must not use symlinks")
        candidate = root / relative
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root.resolve(strict=True))
        except (OSError, ValueError):
            raise ManuscriptGateError(
                f"S7 artifact checksum mismatch: {artifact_id}"
            ) from None
        if not resolved.is_file():
            raise ManuscriptGateError(
                f"S7 artifact checksum mismatch: {artifact_id}"
            )
        hasher = sha256()
        try:
            with resolved.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    hasher.update(chunk)
        except OSError as error:
            raise ManuscriptGateError(
                f"S7 artifact checksum mismatch: {artifact_id}"
            ) from error
        if hasher.hexdigest() != digest:
            raise ManuscriptGateError(
                f"S7 artifact checksum mismatch: {artifact_id}"
            )


def assert_results_authorized(paths: ProjectPaths) -> None:
    """Fail unless S4 through S7 passed in order with valid frozen artifacts."""
    statuses = _read_scientific_gates(paths.root)
    for gate in _RESULT_GATES:
        if statuses[gate] != "passed":
            raise ManuscriptGateError(
                f"{gate} must pass before results are authorized"
            )
    _validate_s7_artifacts(paths.root)


def evaluate_manuscript_gates(paths: ProjectPaths) -> GateReport:
    """Evaluate configured manuscript dependencies against gate evidence."""
    contracts = load_manuscript_contracts(paths.root)
    scientific = _read_scientific_gates(paths.root)
    if scientific["S7"] == "passed":
        _validate_s7_artifacts(paths.root)

    passed: list[str] = []
    blocked: list[str] = []
    resolved = {
        gate for gate in _SCIENTIFIC_GATES if scientific[gate] == "passed"
    }
    for name in (f"M{index}" for index in range(8)):
        contract = contracts.gates[name]
        if any(required not in resolved for required in contract.requires):
            blocked.append(name)
        else:
            passed.append(name)
            resolved.add(name)

    return GateReport(
        passed=tuple(passed),
        open=tuple(
            gate for gate in _SCIENTIFIC_GATES if scientific[gate] != "passed"
        ),
        blocked=tuple(blocked),
        results_authorized=all(
            scientific[gate] == "passed" for gate in _RESULT_GATES
        ),
    )
