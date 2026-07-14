from __future__ import annotations

import csv
import io
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from chicagohealthmap.cli import app
from chicagohealthmap.sources.registry import (
    REQUIRED_SOURCE_IDS,
    SourceRegistry,
    export_acquisition_matrix_bytes,
    load_registry,
)


ROOT = Path(__file__).parents[3]
REGISTRY_PATH = ROOT / "config" / "source_registry.yml"
MATRIX_PATH = ROOT / "sources" / "public" / "_registry" / "acquisition_matrix.csv"

AUTHORITATIVE_DOMAINS = {
    "api.census.gov",
    "chicagohealthatlas.org",
    "data.cdc.gov",
    "data.cityofchicago.org",
    "data.hrsa.gov",
    "gisportal.hrsa.gov",
    "metop.io",
    "svi.cdc.gov",
    "www.atsdr.cdc.gov",
    "www.census.gov",
    "www2.census.gov",
}


@pytest.fixture(scope="module")
def registry() -> SourceRegistry:
    return load_registry(REGISTRY_PATH)


def test_registry_contains_exact_required_source_ids(registry: SourceRegistry) -> None:
    assert {source.source_id for source in registry.sources} == REQUIRED_SOURCE_IDS


def test_every_source_has_complete_acquisition_contract(registry: SourceRegistry) -> None:
    for source in registry.sources:
        assert source.organization
        assert source.dataset_title
        assert source.analytical_purpose
        assert source.transport
        assert source.official_domain
        assert source.landing_url
        assert source.documentation_url
        assert source.endpoint_url
        assert source.release
        assert source.years
        assert source.geography
        assert source.license
        assert source.access_date.isoformat() == "2026-07-14"
        assert source.citation
        assert source.expected_grain
        assert source.primary_key
        assert source.request.method == "GET"
        assert source.request.url == source.endpoint_url
        assert source.fallback.policy
        assert source.fallback.status
        assert source.verification.status in {"verified", "unverified", "drift_detected"}
        assert source.verification.evidence_urls


def test_urls_use_declared_authoritative_domains(registry: SourceRegistry) -> None:
    for source in registry.sources:
        assert source.official_domain in AUTHORITATIVE_DOMAINS
        for url in (
            source.landing_url,
            source.documentation_url,
            source.endpoint_url,
            *source.verification.evidence_urls,
        ):
            hostname = urlsplit(str(url)).hostname
            assert hostname in AUTHORITATIVE_DOMAINS, (source.source_id, url)


def test_service_sources_have_catalog_ids(registry: SourceRegistry) -> None:
    by_id = registry.by_id
    assert by_id["chicago_health_atlas_life_expectancy"].catalog_id == "VRLE"
    assert by_id["chicago_health_atlas_mortality"].catalog_id == "VRDTHR"
    assert by_id["cdc_places_current_tract"].catalog_id == "yjkw-uj5s"
    assert by_id["chicago_community_areas_current"].catalog_id == "igwz-8jzy"
    assert (
        by_id["hrsa_health_centers_current"].catalog_id
        == "PrimaryHealthCareFacilities_FS/MapServer/0"
    )


def test_registered_vintages_tables_and_methods_are_exact(registry: SourceRegistry) -> None:
    by_id = registry.by_id
    tables = {"B01001", "B03002", "B15003", "B17001", "B19013", "B23025", "B25044", "B27001"}
    for year in (2019, 2022, 2024):
        source = by_id[f"census_acs_{year}_5y"]
        assert source.years == (str(year),)
        assert set(source.request.parameters["tables"].split(",")) == tables
    for year in (2019, 2020, 2023, 2024):
        assert by_id[f"census_tiger_{year}_tract"].years == (str(year),)

    places = by_id["cdc_places_current_tract"]
    assert places.release == "2025 release; BRFSS model inputs 2023/2022; 2023 tract boundaries"
    assert places.request.parameters == {"$limit": "100000", "$where": "stateabbr='IL'"}
    assert "model-based" in places.analytical_purpose.lower()

    svi = by_id["cdc_svi_2022_tract"]
    assert "MP_CROWD" in svi.verification.notes
    assert "2024-12-11" in svi.verification.notes


def test_health_atlas_indicators_are_not_conflated(registry: SourceRegistry) -> None:
    by_id = registry.by_id
    life = by_id["chicago_health_atlas_life_expectancy"]
    mortality = by_id["chicago_health_atlas_mortality"]
    assert life.catalog_id == "VRLE"
    assert life.years == tuple(str(year) for year in range(2010, 2025))
    assert life.geography == "77 Chicago community areas (API layer: neighborhood)"
    assert life.expected_grain == "community area × annual period × population stratum"
    assert "standard error may be null" in life.verification.notes
    assert mortality.catalog_id == "VRDTHR"
    assert mortality.years[-1] == "2020-2024"
    assert mortality.expected_grain == "community area × five-year period × population stratum"
    assert "standard error" in mortality.verification.notes


def test_no_unapproved_service_layers_are_registered(registry: SourceRegistry) -> None:
    serialized = "\n".join(
        f"{source.source_id} {source.dataset_title} {source.analytical_purpose}".lower()
        for source in registry.sources
    )
    for forbidden in ("police", "311", "pharmacy", "wic"):
        assert forbidden not in serialized


def test_duplicate_source_ids_are_rejected(registry: SourceRegistry) -> None:
    payload = registry.model_dump(mode="json")
    payload["sources"].append(payload["sources"][0])
    with pytest.raises(ValidationError, match="source_id values must be unique"):
        SourceRegistry.model_validate(payload)


def test_request_credentials_are_rejected(registry: SourceRegistry) -> None:
    payload = registry.model_dump(mode="json")
    payload["sources"][0]["request"]["parameters"]["api_key"] = "secret"
    with pytest.raises(ValidationError):
        SourceRegistry.model_validate(payload)


def test_matrix_ids_equal_yaml_ids_and_bytes_are_deterministic(registry: SourceRegistry) -> None:
    first = export_acquisition_matrix_bytes(registry)
    second = export_acquisition_matrix_bytes(registry)
    assert first == second == MATRIX_PATH.read_bytes()
    rows = list(csv.DictReader(io.StringIO(first.decode("utf-8"))))
    assert {row["source_id"] for row in rows} == REQUIRED_SOURCE_IDS
    assert [row["source_id"] for row in rows] == sorted(REQUIRED_SOURCE_IDS)


def test_sources_list_is_credential_free(registry: SourceRegistry) -> None:
    result = CliRunner().invoke(app, ["sources", "list"])
    assert result.exit_code == 0, result.output
    assert result.output.count("\n") == len(registry.sources)
    assert "chicago_health_atlas_life_expectancy" in result.output
    assert "verified" in result.output
    assert "token" not in result.output.casefold()
    assert "key=" not in result.output.casefold()


def test_sources_matrix_check_matches_tracked_bytes() -> None:
    result = CliRunner().invoke(app, ["sources", "matrix", "--check"])
    assert result.exit_code == 0, result.output
    assert "matches" in result.output.casefold()
