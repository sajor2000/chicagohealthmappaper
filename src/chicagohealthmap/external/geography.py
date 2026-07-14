"""Strict geography validation and area-weighted tract overlays."""

from __future__ import annotations

import re
from dataclasses import dataclass

import geopandas as gpd  # type: ignore[import-untyped]
import pandas as pd  # type: ignore[import-untyped]


class GeographyError(ValueError):
    """Geography identity, geometry, CRS, or overlay weights are invalid."""


def validate_tract_geoid(value: str) -> str:
    if not re.fullmatch(r"\d{11}", value):
        raise GeographyError("tract GEOID must be exactly 11-digit")
    if not value.startswith("17"):
        raise GeographyError("tract GEOID must use Illinois state FIPS 17")
    return value


def validate_tract_geography(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    required = {"STATEFP", "COUNTYFP", "GEOID", "tract_vintage", "geometry"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise GeographyError(f"tract geography is missing columns: {missing}")
    if frame.crs is None:
        raise GeographyError("tract geography must declare a CRS")
    if frame.empty or frame.geometry.isna().any() or frame.geometry.is_empty.any():
        raise GeographyError("tract geometry must be present and nonempty")
    if not frame.geometry.is_valid.all():
        raise GeographyError("tract geometry must be valid")
    for value in frame["GEOID"].astype(str):
        validate_tract_geoid(value)
    if set(frame["STATEFP"].astype(str)) != {"17"}:
        raise GeographyError("tracts must use Illinois state FIPS 17")
    if set(frame["COUNTYFP"].astype(str)) != {"031"}:
        raise GeographyError("included Chicago tracts must use Cook County FIPS 031")
    if not set(frame["tract_vintage"].astype(str)) <= {"2019", "2020", "2023", "2024"}:
        raise GeographyError("tract vintage is not an approved frozen TIGER release")
    return frame.copy()


@dataclass(frozen=True)
class OverlayResult:
    weights: pd.DataFrame
    slivers: pd.DataFrame
    crossing_tract_ids: tuple[str, ...]


def build_tract_community_overlay(
    tracts: gpd.GeoDataFrame,
    communities: gpd.GeoDataFrame,
    *,
    sliver_tolerance: float = 1e-6,
    weight_tolerance: float = 1e-6,
) -> OverlayResult:
    """Build polygon-intersection weights; centroid-only assignment is never used."""

    tracts = validate_tract_geography(tracts)
    if communities.crs is None or tracts.crs != communities.crs:
        raise GeographyError("tract and community geometries must share a declared CRS")
    if not tracts.crs.is_projected:
        raise GeographyError("overlay requires a projected CRS for area weights")
    if "community_area_id" not in communities or not communities.geometry.is_valid.all():
        raise GeographyError("community areas require valid geometry and community_area_id")
    tract_areas = tracts.set_index("GEOID").geometry.area
    intersections = gpd.overlay(
        tracts[["GEOID", "geometry"]],
        communities[["community_area_id", "geometry"]],
        how="intersection",
        keep_geom_type=False,
    )
    intersections["intersection_area"] = intersections.geometry.area
    intersections["weight"] = intersections.apply(
        lambda row: row["intersection_area"] / tract_areas.loc[row["GEOID"]], axis=1
    )
    intersections = intersections.rename(columns={"GEOID": "geography_id"})
    weights = intersections[
        ["geography_id", "community_area_id", "intersection_area", "weight"]
    ].sort_values(["geography_id", "community_area_id"], ignore_index=True)
    sums = weights.groupby("geography_id")["weight"].sum()
    if (
        set(sums.index) != set(tracts["GEOID"].astype(str))
        or not ((sums - 1.0).abs() <= weight_tolerance).all()
    ):
        raise GeographyError("overlay weights must sum to 1 for every included Chicago tract")
    slivers = weights.loc[weights["weight"] < sliver_tolerance].reset_index(drop=True)
    crossing = tuple(sorted(sums.index[weights.groupby("geography_id").size() > 1]))
    return OverlayResult(weights=weights, slivers=slivers, crossing_tract_ids=crossing)
