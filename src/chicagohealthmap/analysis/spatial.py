"""Deterministic spatial diagnostics governed by the signed Chicago SAP."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json

import numpy as np
import pandas as pd  # type: ignore[import-untyped]
from shapely import get_coordinates, wkt  # type: ignore[import-untyped]
from shapely.errors import GEOSException  # type: ignore[import-untyped]
from shapely.geometry.base import BaseGeometry  # type: ignore[import-untyped]

from chicagohealthmap.analysis.case_studies import CaseStudyAnalysisError

PERMUTATION_RULE = "two_sided_abs_deviation_from_expected_add_one"
SUPPORTIVE_ROLE = "supportive_sensitivity_not_primary"
CONSTRUCTION_METHOD = "first_order_queen_contiguity"
TRANSFORMATION = "row_standardized"
ISLAND_POLICY = "fail_closed_no_neighbor_repair"
CANONICALIZATION = "lexicographically_ordered_geography_ids"


@dataclass(frozen=True, eq=False)
class SpatialWeights:
    """Canonical first-order queen weights and their frozen run metadata."""

    geography_ids: tuple[str, ...]
    matrix: np.ndarray
    binary_matrix: np.ndarray
    neighbor_indices: tuple[tuple[int, ...], ...]
    neighbor_ids: tuple[tuple[str, ...], ...]
    checksum: str
    construction_method: str = CONSTRUCTION_METHOD
    transformation: str = TRANSFORMATION
    island_policy: str = ISLAND_POLICY
    canonicalization: str = CANONICALIZATION


@dataclass(frozen=True)
class MoranResult:
    """Observed Global Moran diagnostic and deterministic permutation metadata."""

    observed_i: float
    expected_i: float
    permutation_p_value: float
    permutations: int
    seed: int
    n: int
    weights_checksum: str
    escalation_required: bool
    analysis_role: str = SUPPORTIVE_ROLE
    permutation_rule: str = PERMUTATION_RULE
    weights_transformation: str = "row_standardized"


def build_queen_weights(frame: pd.DataFrame) -> SpatialWeights:
    """Build canonical row-standardized queen weights without repairing islands."""

    required = {"geography_id", "geometry_wkt"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise CaseStudyAnalysisError(f"spatial geometry frame is missing columns: {missing}")
    if frame.empty:
        raise CaseStudyAnalysisError("spatial geometry frame is empty")
    if frame["geography_id"].isna().any():
        raise CaseStudyAnalysisError("spatial geometry frame has null geography IDs")
    if frame["geometry_wkt"].isna().any():
        raise CaseStudyAnalysisError("spatial geometry frame has null WKT")

    working = frame[["geography_id", "geometry_wkt"]].copy()
    working["geography_id"] = working["geography_id"].astype(str)
    if working["geography_id"].str.strip().eq("").any():
        raise CaseStudyAnalysisError("spatial geometry frame has blank geography IDs")
    duplicates = sorted(
        working.loc[working["geography_id"].duplicated(False), "geography_id"].unique()
    )
    if duplicates:
        raise CaseStudyAnalysisError(
            f"spatial geometry frame has duplicate geography IDs: {duplicates}"
        )
    working = working.sort_values("geography_id", kind="mergesort").reset_index(drop=True)

    geometries = tuple(
        _validated_geometry(geography_id, geometry_text)
        for geography_id, geometry_text in working.itertuples(index=False, name=None)
    )
    geography_ids = tuple(working["geography_id"])
    n = len(geography_ids)
    binary = np.zeros((n, n), dtype=np.uint8)
    for left in range(n):
        for right in range(left + 1, n):
            try:
                if geometries[left].relate_pattern(geometries[right], "T********"):
                    raise CaseStudyAnalysisError(
                        "distinct geometry interiors intersect for geography IDs "
                        f"{geography_ids[left]} and {geography_ids[right]}"
                    )
                if geometries[left].touches(geometries[right]):
                    binary[left, right] = 1
                    binary[right, left] = 1
            except GEOSException as exc:
                raise CaseStudyAnalysisError(
                    "queen topology comparison failed for geography IDs "
                    f"{geography_ids[left]} and {geography_ids[right]}"
                ) from exc

    neighbor_indices = tuple(tuple(np.flatnonzero(row).tolist()) for row in binary)
    islands = [
        geography_ids[index] for index, neighbors in enumerate(neighbor_indices) if not neighbors
    ]
    if islands:
        raise CaseStudyAnalysisError(f"queen weights have islands with no neighbors: {islands}")
    row_counts = binary.sum(axis=1, dtype=float)
    matrix = binary.astype(float) / row_counts[:, None]
    neighbor_ids = tuple(
        tuple(geography_ids[index] for index in indices) for indices in neighbor_indices
    )
    checksum = _weights_checksum(
        geography_ids,
        binary,
        matrix,
        construction_method=CONSTRUCTION_METHOD,
        transformation=TRANSFORMATION,
        island_policy=ISLAND_POLICY,
        canonicalization=CANONICALIZATION,
    )
    binary = _immutable_array(binary)
    matrix = _immutable_array(matrix)
    return SpatialWeights(
        geography_ids=geography_ids,
        matrix=matrix,
        binary_matrix=binary,
        neighbor_indices=neighbor_indices,
        neighbor_ids=neighbor_ids,
        checksum=checksum,
    )


def permutation_moran(
    residuals: pd.Series,
    weights: SpatialWeights,
    permutations: int = 9999,
    seed: int = 20260715,
) -> MoranResult:
    """Calculate Global Moran's I and its exact governed permutation diagnostic."""

    _validate_run_configuration(permutations, seed)
    _validate_weights(weights)
    if residuals.index.has_duplicates:
        raise CaseStudyAnalysisError("Moran residual IDs contain duplicates")
    residual_ids = tuple(str(value) for value in residuals.index)
    if len(set(residual_ids)) != len(residual_ids):
        raise CaseStudyAnalysisError("Moran residual IDs contain duplicates after normalization")
    expected_ids = set(weights.geography_ids)
    actual_ids = set(residual_ids)
    if actual_ids != expected_ids:
        missing = sorted(expected_ids - actual_ids)
        extra = sorted(actual_ids - expected_ids)
        raise CaseStudyAnalysisError(
            f"Moran residual ID mismatch: missing={missing}, extra={extra}"
        )

    values_by_id = pd.Series(residuals.to_numpy(), index=residual_ids)
    raw_values = values_by_id.to_numpy()
    if np.iscomplexobj(raw_values):
        raise CaseStudyAnalysisError("Moran residuals contain complex values")
    if values_by_id.map(lambda value: isinstance(value, (bool, np.bool_))).any():
        raise CaseStudyAnalysisError("Moran residuals contain boolean values")
    numeric = pd.to_numeric(values_by_id.loc[list(weights.geography_ids)], errors="coerce")
    values = numeric.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise CaseStudyAnalysisError("Moran residuals contain missing or nonfinite values")
    centered = values - values.mean()
    denominator = float(centered @ centered)
    if denominator <= 0 or not np.isfinite(denominator):
        raise CaseStudyAnalysisError("Moran residuals are constant")

    observed = _moran_i(centered, weights.matrix)
    expected = -1.0 / (len(values) - 1)
    rng = np.random.default_rng(seed)
    permutation_statistics = np.array(
        [_moran_i(rng.permutation(centered), weights.matrix) for _ in range(permutations)]
    )
    threshold = abs(observed - expected)
    extreme = int(np.sum(np.abs(permutation_statistics - expected) >= threshold))
    p_value = (extreme + 1) / (permutations + 1)
    return MoranResult(
        observed_i=observed,
        expected_i=expected,
        permutation_p_value=p_value,
        permutations=permutations,
        seed=seed,
        n=len(values),
        weights_checksum=weights.checksum,
        escalation_required=_requires_spatial_escalation(observed, p_value),
    )


def _validated_geometry(geography_id: str, geometry_text: object) -> BaseGeometry:
    if not isinstance(geometry_text, str):
        raise CaseStudyAnalysisError(f"geometry {geography_id} has malformed WKT")
    try:
        geometry = wkt.loads(geometry_text)
    except (GEOSException, ValueError, TypeError) as exc:
        raise CaseStudyAnalysisError(f"geometry {geography_id} has malformed WKT") from exc
    if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        raise CaseStudyAnalysisError(f"geometry {geography_id} is not a polygon or multipolygon")
    if geometry.is_empty:
        raise CaseStudyAnalysisError(f"geometry {geography_id} is empty")
    coordinates = get_coordinates(geometry, include_z=True, include_m=True)
    if coordinates.size == 0 or not np.isfinite(coordinates[:, :2]).all():
        raise CaseStudyAnalysisError(f"geometry {geography_id} has nonfinite coordinates")
    if geometry.has_z and not np.isfinite(coordinates[:, 2]).all():
        raise CaseStudyAnalysisError(f"geometry {geography_id} has nonfinite coordinates")
    if geometry.has_m and not np.isfinite(coordinates[:, 3]).all():
        raise CaseStudyAnalysisError(f"geometry {geography_id} has nonfinite coordinates")
    if not geometry.is_valid:
        raise CaseStudyAnalysisError(f"geometry {geography_id} is invalid")
    return geometry


def _moran_i(centered: np.ndarray, matrix: np.ndarray) -> float:
    denominator = float(centered @ centered)
    statistic = (
        len(centered) / float(matrix.sum()) * float(centered @ matrix @ centered) / denominator
    )
    if not np.isfinite(statistic):
        raise CaseStudyAnalysisError("Moran statistic is not finite")
    return statistic


def _weights_checksum(
    geography_ids: tuple[str, ...],
    binary: np.ndarray,
    matrix: np.ndarray,
    *,
    construction_method: str,
    transformation: str,
    island_policy: str,
    canonicalization: str,
) -> str:
    canonical = {
        "geography_ids": geography_ids,
        "binary_matrix": binary.astype(int).tolist(),
        "row_standardized_matrix": matrix.tolist(),
        "construction_method": construction_method,
        "transformation": transformation,
        "island_policy": island_policy,
        "canonicalization": canonicalization,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def _validate_weights(weights: SpatialWeights) -> None:
    n = len(weights.geography_ids)
    if n < 2 or len(set(weights.geography_ids)) != n:
        raise CaseStudyAnalysisError("spatial weights have invalid geography IDs")
    if weights.geography_ids != tuple(sorted(weights.geography_ids)):
        raise CaseStudyAnalysisError(
            "spatial weight geography IDs are not lexicographically sorted"
        )
    actual_metadata = (
        weights.construction_method,
        weights.transformation,
        weights.island_policy,
        weights.canonicalization,
    )
    expected_metadata = (
        CONSTRUCTION_METHOD,
        TRANSFORMATION,
        ISLAND_POLICY,
        CANONICALIZATION,
    )
    if actual_metadata != expected_metadata:
        raise CaseStudyAnalysisError("spatial weights metadata does not match the frozen contract")
    if weights.matrix.shape != (n, n) or weights.binary_matrix.shape != (n, n):
        raise CaseStudyAnalysisError("spatial weights matrices have invalid dimensions")
    if not np.isfinite(weights.matrix).all() or np.any(weights.matrix < 0):
        raise CaseStudyAnalysisError("spatial weights matrix has invalid values")
    if not np.array_equal(weights.binary_matrix, weights.binary_matrix.T):
        raise CaseStudyAnalysisError("spatial binary weights are not symmetric")
    if not np.isin(weights.binary_matrix, (0, 1)).all():
        raise CaseStudyAnalysisError("spatial binary weights contain nonbinary values")
    if np.any(np.diag(weights.matrix)) or np.any(np.diag(weights.binary_matrix)):
        raise CaseStudyAnalysisError("spatial weights diagonal is not zero")
    if not np.allclose(weights.matrix.sum(axis=1), 1.0, rtol=0, atol=1e-12):
        raise CaseStudyAnalysisError("spatial weights are not row standardized")
    if any(not neighbors for neighbors in weights.neighbor_indices):
        raise CaseStudyAnalysisError("spatial weights contain islands")
    expected_indices = tuple(tuple(np.flatnonzero(row).tolist()) for row in weights.binary_matrix)
    expected_ids = tuple(
        tuple(weights.geography_ids[index] for index in indices) for indices in expected_indices
    )
    if weights.neighbor_indices != expected_indices or weights.neighbor_ids != expected_ids:
        raise CaseStudyAnalysisError("spatial weights neighbor metadata is inconsistent")
    expected_matrix = (
        weights.binary_matrix.astype(float)
        / weights.binary_matrix.sum(axis=1, dtype=float)[:, None]
    )
    if not np.allclose(weights.matrix, expected_matrix, rtol=0, atol=1e-15):
        raise CaseStudyAnalysisError("spatial standardized weights do not match binary weights")
    checksum = _weights_checksum(
        weights.geography_ids,
        weights.binary_matrix,
        weights.matrix,
        construction_method=weights.construction_method,
        transformation=weights.transformation,
        island_policy=weights.island_policy,
        canonicalization=weights.canonicalization,
    )
    if checksum != weights.checksum:
        raise CaseStudyAnalysisError("spatial weights checksum does not match their structure")


def _validate_run_configuration(permutations: int, seed: int) -> None:
    if isinstance(permutations, bool) or not isinstance(permutations, int) or permutations < 1:
        raise CaseStudyAnalysisError("Moran permutations must be an integer of at least 1")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise CaseStudyAnalysisError("Moran seed must be a nonnegative integer")


def _requires_spatial_escalation(observed_i: float, p_value: float) -> bool:
    return abs(observed_i) >= 0.10 and p_value < 0.05


def _immutable_array(values: np.ndarray) -> np.ndarray:
    data = values.tobytes(order="C")
    return np.frombuffer(data, dtype=values.dtype).reshape(values.shape)
