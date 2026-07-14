import geopandas as gpd
import pytest
from shapely.geometry import Polygon

from chicagohealthmap.external.geography import (
    GeographyError,
    build_tract_community_overlay,
    validate_tract_geography,
)


def _tracts() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "STATEFP": ["17", "17"],
            "COUNTYFP": ["031", "031"],
            "GEOID": ["17031000001", "17031000002"],
            "tract_vintage": ["2020", "2024"],
        },
        geometry=[
            Polygon([(0, 0), (2, 0), (2, 1), (0, 1)]),
            Polygon([(0, 1), (1, 1), (1, 2), (0, 2)]),
        ],
        crs="EPSG:3435",
    )


def test_tract_validation_requires_geoid_state_county_valid_geometry_and_crs() -> None:
    validated = validate_tract_geography(_tracts())
    assert set(validated["tract_vintage"]) == {"2020", "2024"}

    bad = _tracts()
    bad.loc[0, "GEOID"] = "17031"
    with pytest.raises(GeographyError, match="11-digit"):
        validate_tract_geography(bad)


def test_overlay_uses_intersection_area_and_records_crossing_tracts_and_slivers() -> None:
    tracts = _tracts().iloc[[0]].copy()
    communities = gpd.GeoDataFrame(
        {"community_area_id": ["01", "02"]},
        geometry=[
            Polygon([(0, 0), (1.5, 0), (1.5, 1), (0, 1)]),
            Polygon([(1.5, 0), (2, 0), (2, 1), (1.5, 1)]),
        ],
        crs=tracts.crs,
    )

    result = build_tract_community_overlay(tracts, communities, sliver_tolerance=0.01)

    assert result.weights["weight"].tolist() == pytest.approx([0.75, 0.25])
    assert result.weights.groupby("geography_id")["weight"].sum().tolist() == pytest.approx([1.0])
    assert result.crossing_tract_ids == ("17031000001",)
    assert result.slivers.empty
