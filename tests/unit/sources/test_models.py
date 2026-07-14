from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from chicagohealthmap.sources.models import (
    RequestRecord,
    SnapshotFile,
    SnapshotManifest,
    SourceSpec,
    Transport,
    ValidationStatus,
)


def valid_source_spec(**overrides: object) -> SourceSpec:
    values: dict[str, object] = {
        "source_id": "census_acs_2024_5y",
        "organization": "US Census Bureau",
        "dataset_title": "2024 American Community Survey 5-Year Estimates",
        "transport": Transport.census_api,
        "landing_url": "https://www.census.gov/programs-surveys/acs",
        "documentation_url": "https://api.census.gov/data/2024/acs/acs5.html",
        "license": "US government public data",
        "snapshot_subdir": "census_acs",
    }
    values.update(overrides)
    return SourceSpec.model_validate(values)


def valid_manifest(**overrides: object) -> SnapshotManifest:
    values: dict[str, object] = {
        "source_id": "census_acs_2024_5y",
        "snapshot_id": "census_acs_2024_5y_2024-12-19",
        "snapshot_date": "2024-12-19",
        "retrieval_started_at": datetime(2024, 12, 19, 14, 0, tzinfo=timezone.utc),
        "retrieval_completed_at": datetime(2024, 12, 19, 14, 1, tzinfo=timezone.utc),
        "files": [
            {
                "path": "response.json",
                "sha256": "a" * 64,
                "byte_count": 128,
                "row_count": 3,
                "page_count": None,
            }
        ],
        "validation_status": ValidationStatus.passed,
    }
    values.update(overrides)
    return SnapshotManifest.model_validate(values)


def test_source_spec_requires_authoritative_origin() -> None:
    spec = valid_source_spec()

    assert spec.source_id == "census_acs_2024_5y"


@pytest.mark.parametrize(
    "field",
    [
        "organization",
        "dataset_title",
        "landing_url",
        "documentation_url",
        "license",
        "snapshot_subdir",
    ],
)
def test_source_spec_rejects_missing_authority_field(field: str) -> None:
    with pytest.raises(ValidationError):
        valid_source_spec(**{field: None})


@pytest.mark.parametrize("field", ["organization", "dataset_title", "license"])
def test_source_spec_rejects_blank_authority_text(field: str) -> None:
    with pytest.raises(ValidationError):
        valid_source_spec(**{field: "   "})


@pytest.mark.parametrize(
    "source_id",
    ["Census_ACS", "census-acs", "census acs", "census.acs", "census/acs"],
)
def test_source_spec_rejects_malformed_source_identifier(source_id: str) -> None:
    with pytest.raises(ValidationError, match="source_id"):
        valid_source_spec(source_id=source_id)


def test_source_spec_accepts_lowercase_letters_digits_and_underscores() -> None:
    assert valid_source_spec(source_id="acs_2024_5y").source_id == "acs_2024_5y"


@pytest.mark.parametrize("snapshot_subdir", ["/tmp/raw", "../raw", "raw/../../secret"])
def test_source_spec_rejects_snapshot_subdir_outside_repository(snapshot_subdir: str) -> None:
    with pytest.raises(ValidationError, match="snapshot_subdir"):
        valid_source_spec(snapshot_subdir=snapshot_subdir)


def test_transport_exposes_supported_values() -> None:
    assert {transport.value for transport in Transport} == {
        "local",
        "census_api",
        "socrata",
        "arcgis",
        "http_file",
        "documented_export",
    }


@pytest.mark.parametrize("header", ["authorization", "Authorization", "x-api-key", "cookie"])
def test_request_record_rejects_secret_headers(header: str) -> None:
    with pytest.raises(ValidationError, match="headers"):
        RequestRecord(method="GET", url="https://example.org/data", headers={header: "secret"})


@pytest.mark.parametrize("field", ["authorization", "api_key", "password", "token"])
def test_request_record_rejects_credential_fields(field: str) -> None:
    with pytest.raises(ValidationError):
        RequestRecord.model_validate(
            {"method": "GET", "url": "https://example.org/data", field: "secret"}
        )


@pytest.mark.parametrize("parameter", ["key", "api_key", "access_token", "password"])
def test_request_record_rejects_secret_query_parameters(parameter: str) -> None:
    with pytest.raises(ValidationError, match="query"):
        RequestRecord(
            method="GET",
            url="https://example.org/data",
            query={parameter: "secret"},
        )


def test_request_record_keeps_non_secret_request_metadata() -> None:
    record = RequestRecord(
        method="get",
        url="https://example.org/data",
        query={"year": "2024"},
        headers={"accept": "application/json"},
    )

    assert record.method == "GET"
    assert record.query == {"year": "2024"}


def test_request_record_metadata_cannot_be_mutated_after_validation() -> None:
    record = RequestRecord(
        method="GET",
        url="https://example.org/data",
        query={"year": "2024"},
        headers={"accept": "application/json"},
    )

    with pytest.raises(TypeError):
        record.query["key"] = "secret"
    with pytest.raises(TypeError):
        record.headers["authorization"] = "secret"


@pytest.mark.parametrize(
    "snapshot_date", ["2024-1-02", "01/02/2024", "20240102", "2024-01-02T00:00:00Z"]
)
def test_snapshot_date_requires_iso_calendar_format(snapshot_date: str) -> None:
    with pytest.raises(ValidationError, match="snapshot_date"):
        valid_manifest(snapshot_date=snapshot_date)


def test_snapshot_manifest_contains_file_integrity_and_counts() -> None:
    manifest = valid_manifest()

    assert manifest.files == (
        SnapshotFile(
            path="response.json",
            sha256="a" * 64,
            byte_count=128,
            row_count=3,
            page_count=None,
        ),
    )
    assert manifest.validation_status is ValidationStatus.passed


@pytest.mark.parametrize(
    "sha256",
    ["a" * 63, "a" * 65, "A" * 64, "g" * 64, "sha256:" + "a" * 64],
)
def test_snapshot_file_requires_lowercase_sha256(sha256: str) -> None:
    with pytest.raises(ValidationError, match="sha256"):
        SnapshotFile(path="response.json", sha256=sha256, byte_count=1)


@pytest.mark.parametrize("path", ["/tmp/response.json", "../response.json", "raw/../../secret"])
def test_snapshot_file_path_must_be_repository_relative(path: str) -> None:
    with pytest.raises(ValidationError, match="path"):
        SnapshotFile(path=path, sha256="a" * 64, byte_count=1)


def test_snapshot_manifest_rejects_completion_before_start() -> None:
    with pytest.raises(ValidationError, match="retrieval_completed_at"):
        valid_manifest(
            retrieval_started_at=datetime(2024, 12, 19, 14, 1, tzinfo=timezone.utc),
            retrieval_completed_at=datetime(2024, 12, 19, 14, 0, tzinfo=timezone.utc),
        )
