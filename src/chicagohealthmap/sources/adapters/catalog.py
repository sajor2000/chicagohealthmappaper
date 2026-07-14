"""Fail-closed adapters for verified catalog, ArcGIS, and official bulk sources."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import HttpUrl

from chicagohealthmap.sources.adapters.base import AcquisitionPlan
from chicagohealthmap.sources.http import AcquisitionError, HttpAcquirer
from chicagohealthmap.sources.models import SnapshotManifest
from chicagohealthmap.sources.registry import RegistrySource
from chicagohealthmap.sources.snapshot import SnapshotWriter, sha256_file

_FROZEN_DATE = "2026-07-13"
_LEGACY_DIRS = {
    "chicago_health_atlas_life_expectancy": "chicago_health_atlas",
    "chicago_health_atlas_mortality": "chicago_health_atlas",
    "cdc_svi_2022_tract": "cdc_atsdr_svi",
    "hrsa_health_centers_current": "hrsa_health_centers",
}
_ATLAS_TOPICS = {
    "chicago_health_atlas_life_expectancy": "VRLE",
    "chicago_health_atlas_mortality": "VRDTHR",
}
_SVI_REQUIRED = frozenset(
    {"FIPS", "RPL_THEMES", "RPL_THEME1", "RPL_THEME2", "RPL_THEME3", "RPL_THEME4", "F_TOTAL"}
)
_HRSA_REQUIRED = frozenset(
    {
        "Health Center Type",
        "Health Center Number",
        "BPHC Assigned Number",
        "Site Name",
        "Site Address",
        "Site City",
        "Site State Abbreviation",
        "Site Postal Code",
        "Site Status Description",
        "Health Center Type Description",
        "Health Center Name",
        "Geocoding Artifact Address Primary X Coordinate",
        "Geocoding Artifact Address Primary Y Coordinate",
        "State and County Federal Information Processing Standard Code",
        "Data Warehouse Record Create Date",
    }
)


class CatalogResponseError(RuntimeError):
    """A disclosure-safe catalog transport or semantic validation failure."""


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def _json_object(content: bytes, label: str) -> dict[str, object]:
    try:
        value = json.loads(content)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise CatalogResponseError(f"{label} is not valid JSON") from error
    if not isinstance(value, dict):
        raise CatalogResponseError(f"{label} must be a JSON object")
    if "error" in value:
        raise CatalogResponseError(f"{label} contains an ArcGIS error")
    return value


def _finite_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class ArcGisAdapter:
    """Read layer metadata and retrieve an exact, deterministically ordered ID universe."""

    def __init__(
        self,
        *,
        service_url: str,
        expected_object_id_field: str,
        expected_layer_name: str | None = None,
        return_geometry: bool = False,
        client: httpx.Client | None = None,
    ) -> None:
        parts = urlsplit(service_url)
        if (
            parts.scheme != "https"
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            raise ValueError("ArcGIS service URL must be credential-free HTTPS")
        self.service_url = service_url.rstrip("/")
        self.expected_object_id_field = expected_object_id_field
        self.expected_layer_name = expected_layer_name
        self.return_geometry = return_geometry
        self._client = client

    def _request(self, url: str, parameters: tuple[tuple[str, str], ...]) -> bytes:
        try:
            return HttpAcquirer(
                client=self._client,
                expected_content_types=("application/json",),
                max_response_bytes=32 * 1024 * 1024,
                sleep=lambda _: None,
            ).request_bytes(method="GET", url=url, query=parameters)
        except AcquisitionError:
            raise CatalogResponseError("ArcGIS request failed") from None

    def fetch(self, writer: SnapshotWriter) -> SnapshotManifest:
        try:
            metadata_parameters = (("f", "json"),)
            metadata_content = self._request(self.service_url, metadata_parameters)
            metadata = _json_object(metadata_content, "ArcGIS metadata")
            object_id_field = metadata.get("objectIdField")
            maximum = metadata.get("maxRecordCount")
            if (
                object_id_field != self.expected_object_id_field
                or not isinstance(maximum, int)
                or isinstance(maximum, bool)
                or maximum <= 0
                or self.expected_layer_name is not None
                and metadata.get("name") != self.expected_layer_name
            ):
                raise CatalogResponseError("ArcGIS metadata identity drift")
            writer.write_bytes("original/metadata/layer.json", metadata_content)

            query_url = f"{self.service_url}/query"
            ids_parameters = (("where", "1=1"), ("returnIdsOnly", "true"), ("f", "json"))
            ids_content = self._request(query_url, ids_parameters)
            ids_payload = _json_object(ids_content, "ArcGIS ID response")
            ids = ids_payload.get("objectIds")
            if (
                ids_payload.get("objectIdFieldName") != object_id_field
                or not isinstance(ids, list)
                or any(not isinstance(item, int) or isinstance(item, bool) for item in ids)
                or len(ids) != len(set(ids))
            ):
                raise CatalogResponseError("ArcGIS registered object IDs are invalid")
            ordered_ids = sorted(ids)
            writer.write_bytes("original/object_ids.json", ids_content)

            observed: list[int] = []
            page_number = 0
            for start in range(0, len(ordered_ids), maximum):
                page_number += 1
                page_ids = ordered_ids[start : start + maximum]
                parameters = (
                    ("where", "1=1"),
                    ("outFields", "*"),
                    ("returnGeometry", str(self.return_geometry).lower()),
                    ("orderByFields", f"{object_id_field} ASC"),
                    ("objectIds", ",".join(str(item) for item in page_ids)),
                    ("resultRecordCount", str(maximum)),
                    ("f", "json"),
                )
                content = self._request(query_url, parameters)
                payload = _json_object(content, "ArcGIS feature page")
                features = payload.get("features")
                if not isinstance(features, list) or len(features) > maximum:
                    raise CatalogResponseError("ArcGIS malformed or excess feature page")
                page_observed: list[int] = []
                for feature in features:
                    if not isinstance(feature, dict) or not isinstance(
                        feature.get("attributes"), dict
                    ):
                        raise CatalogResponseError("ArcGIS feature schema is invalid")
                    item = feature["attributes"].get(object_id_field)
                    if not isinstance(item, int) or isinstance(item, bool):
                        raise CatalogResponseError("ArcGIS feature object ID is invalid")
                    if self.return_geometry:
                        geometry = feature.get("geometry")
                        if not isinstance(geometry, dict) or not all(
                            _finite_number(geometry.get(axis)) for axis in ("x", "y")
                        ):
                            raise CatalogResponseError("ArcGIS geometry is invalid")
                    page_observed.append(item)
                if len(page_observed) != len(set(page_observed)):
                    raise CatalogResponseError("ArcGIS duplicate object ID is fatal")
                if page_observed != sorted(page_observed):
                    raise CatalogResponseError("ArcGIS object ID order is not deterministic")
                observed.extend(page_observed)
                if (
                    payload.get("exceededTransferLimit") not in {False, None}
                    and page_observed != page_ids
                ):
                    raise CatalogResponseError("ArcGIS page remained transfer-limited")
                path = f"original/pages/page-{page_number:04d}.json"
                writer.write_bytes(path, content)
                writer.annotate_file(path, row_count=len(features), page_count=1)

            if len(observed) != len(set(observed)):
                raise CatalogResponseError("ArcGIS duplicate object ID is fatal")
            missing = set(ordered_ids) - set(observed)
            extra = set(observed) - set(ordered_ids)
            if missing or extra:
                raise CatalogResponseError("ArcGIS missing registered object IDs")
            if observed != ordered_ids:
                raise CatalogResponseError("ArcGIS object ID order is not deterministic")
            request_manifest = {
                "service_url": self.service_url,
                "object_id_field": object_id_field,
                "max_record_count": maximum,
                "registered_id_count": len(ordered_ids),
                "page_count": page_number,
                "where": "1=1",
                "out_fields": "*",
                "return_geometry": self.return_geometry,
                "order_by_fields": f"{object_id_field} ASC",
            }
            writer.write_bytes("requests/request_manifest.json", _json_bytes(request_manifest))
            return writer.finalize()
        except BaseException:
            writer.cleanup()
            raise


class OfficialBulkAdapter:
    """Acquire one exact official file with strict response identity and provenance."""

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        max_bytes: int = 512 * 1024 * 1024,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._client = client
        self._max_bytes = max_bytes
        self._sleep = sleep

    def response(self, source: RegistrySource) -> tuple[bytes, dict[str, object]]:
        endpoint = str(source.endpoint_url)
        if urlsplit(endpoint).hostname != source.official_domain:
            raise CatalogResponseError("official bulk endpoint domain drift")
        expected = {
            ".csv": ("text/csv", "application/csv", "application/octet-stream"),
            ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",),
        }.get(Path(urlsplit(endpoint).path).suffix.casefold(), ())
        if not expected:
            raise CatalogResponseError("official bulk content type is unexpected")
        metadata: dict[str, str] = {}
        try:
            content = HttpAcquirer(
                client=self._client,
                expected_content_types=expected,
                max_response_bytes=self._max_bytes,
                sleep=self._sleep,
            ).request_bytes(
                method=source.request.method,
                url=endpoint,
                query=tuple(source.request.parameters.items()),
                response_metadata=metadata,
            )
        except AcquisitionError as error:
            if "redirect" in str(error).casefold():
                raise CatalogResponseError("official bulk redirect is disabled") from None
            raise CatalogResponseError("official bulk request failed") from None
        resolved = metadata["resolved_url"]
        if resolved != endpoint or urlsplit(resolved).hostname != source.official_domain:
            raise CatalogResponseError("official bulk resolved URL drift")
        for name in ("etag", "last_modified", "content_length"):
            if not metadata[name].strip():
                raise CatalogResponseError(f"official bulk {name.replace('_', '-')} is missing")
        if metadata["etag"].strip().casefold().startswith("w/"):
            raise CatalogResponseError("official bulk ETag must be strong")
        try:
            length = int(metadata["content_length"])
        except ValueError:
            raise CatalogResponseError("official bulk content-length is invalid") from None
        if length <= 0 or length > self._max_bytes:
            raise CatalogResponseError("official bulk response exceeds byte bound")
        if len(content) != length:
            raise CatalogResponseError("official bulk content-length mismatch")
        provenance: dict[str, object] = {
            "requested_url": endpoint,
            "resolved_url": resolved,
            "content_type": metadata["content_type"],
            "content_length": length,
            "etag": metadata["etag"],
            "last_modified": metadata["last_modified"],
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        return content, provenance

    def fetch(self, source: RegistrySource, writer: SnapshotWriter) -> SnapshotManifest:
        try:
            if writer.source_id != source.source_id:
                raise ValueError("snapshot writer source does not match official bulk source")
            content, provenance = self.response(source)
            if source.source_id == "cdc_svi_2022_tract":
                validate_svi_csv(content)
            elif source.source_id == "hrsa_health_centers_current":
                validate_hrsa_csv(content)
            else:
                raise ValueError("source is not an approved catalog official bulk source")
            name = Path(urlsplit(str(source.endpoint_url)).path).name
            writer.write_bytes(f"original/data/{name}", content)
            writer.write_bytes("requests/acquisition.json", _json_bytes(provenance))
            return writer.finalize()
        except BaseException:
            writer.cleanup()
            raise


def validate_atlas_payload(payload: object, *, topic: str, period: str) -> int:
    if not isinstance(payload, dict) or not isinstance(payload.get("params"), dict):
        raise CatalogResponseError("Atlas payload schema is invalid")
    params = payload["params"]
    if params.get("topic") != topic:
        raise CatalogResponseError("Atlas topic identity drift")
    if (
        params.get("period") != period
        or params.get("population") != ""
        or params.get("layer") != "neighborhood"
    ):
        raise CatalogResponseError("Atlas geography, period, or population identity drift")
    results = payload.get("results")
    if not isinstance(results, list) or payload.get("count") != len(results):
        raise CatalogResponseError("Atlas result count mismatch")
    identifiers: set[str] = set()
    for row in results:
        if not isinstance(row, dict) or set(row) != {"g", "l", "a", "p", "d", "v", "se"}:
            raise CatalogResponseError("Atlas result schema is invalid")
        if row["a"] != topic or row["d"] != period or row["l"] != "neighborhood" or row["p"] != "":
            raise CatalogResponseError("Atlas row identity drift")
        if not isinstance(row["g"], str) or row["g"] in identifiers:
            raise CatalogResponseError("Atlas geography identifier is invalid")
        identifiers.add(row["g"])
        if row["v"] is not None and not _finite_number(row["v"]):
            raise CatalogResponseError("Atlas estimate is invalid")
        if row["se"] is not None and not _finite_number(row["se"]):
            raise CatalogResponseError("Atlas uncertainty is invalid")
    if len(results) != 77:
        raise CatalogResponseError("Atlas community-area count must equal 77")
    return len(results)


def _csv_rows(content: bytes, label: str) -> tuple[list[str], list[dict[str, str]]]:
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""))
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    except (UnicodeError, csv.Error) as error:
        raise CatalogResponseError(f"{label} CSV is malformed") from error
    if not fields or not rows:
        raise CatalogResponseError(f"{label} CSV is empty")
    return fields, rows


def validate_svi_csv(content: bytes) -> int:
    fields, rows = _csv_rows(content, "SVI")
    if not _SVI_REQUIRED.issubset(fields):
        raise CatalogResponseError("SVI schema lacks registered index, theme, or flag fields")
    seen: set[str] = set()
    for row in rows:
        fips = row["FIPS"]
        if len(fips) != 11 or not fips.isdigit() or not fips.startswith("17") or fips in seen:
            raise CatalogResponseError("SVI tract GEOID is invalid")
        seen.add(fips)
        for field in ("RPL_THEMES", "RPL_THEME1", "RPL_THEME2", "RPL_THEME3", "RPL_THEME4"):
            try:
                value = float(row[field])
            except ValueError:
                raise CatalogResponseError("SVI rank value is invalid") from None
            if not math.isfinite(value) or value < -999 or value > 1:
                raise CatalogResponseError("SVI rank value is invalid")
        if not row["F_TOTAL"].lstrip("-").isdigit():
            raise CatalogResponseError("SVI flag value is invalid")
    return len(rows)


def validate_hrsa_csv(content: bytes) -> int:
    fields, rows = _csv_rows(content, "HRSA")
    if not _HRSA_REQUIRED.issubset(fields):
        raise CatalogResponseError(
            "HRSA schema lacks registered site, status, geography, or program fields"
        )
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (row["Health Center Number"], row["BPHC Assigned Number"])
        if not all(key) or key in seen:
            raise CatalogResponseError("HRSA site identifier is invalid")
        seen.add(key)
        for field in (
            "Site Name",
            "Health Center Name",
            "Site State Abbreviation",
            "Site Status Description",
            "Health Center Type Description",
            "Data Warehouse Record Create Date",
        ):
            if not row[field].strip():
                raise CatalogResponseError("HRSA required site metadata is missing")
        raw_x = row["Geocoding Artifact Address Primary X Coordinate"].strip()
        raw_y = row["Geocoding Artifact Address Primary Y Coordinate"].strip()
        if bool(raw_x) != bool(raw_y):
            raise CatalogResponseError("HRSA coordinate suppression is inconsistent")
        if not raw_x:
            continue
        try:
            x = float(raw_x)
            y = float(raw_y)
        except ValueError:
            raise CatalogResponseError("HRSA coordinate is invalid") from None
        if (
            not math.isfinite(x)
            or not math.isfinite(y)
            or not -180 <= x <= 180
            or not -90 <= y <= 90
        ):
            raise CatalogResponseError("HRSA coordinate is invalid")
    return len(rows)


@dataclass(frozen=True, slots=True)
class FrozenCatalogReport:
    source_id: str
    snapshot_date: str
    file_count: int
    row_count: int
    legacy_layout: bool = True


def frozen_catalog_snapshot(root: Path, source: RegistrySource, snapshot_date: str) -> Path:
    if snapshot_date != _FROZEN_DATE:
        raise CatalogResponseError("catalog reuse is limited to frozen 2026-07-13 artifacts")
    legacy = _LEGACY_DIRS.get(source.source_id)
    if legacy is None:
        raise CatalogResponseError("source has no registered frozen catalog snapshot")
    public = (root / "sources/public").resolve(strict=True)
    path = root / "sources/public" / legacy / "snapshots" / snapshot_date
    if path.is_symlink() or path.resolve(strict=True).parent.parent.parent != public:
        raise CatalogResponseError("frozen catalog snapshot path is unsafe")
    return path


def _checksum_inventory(root: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in (root / "sources/public/CHECKSUMS.sha256").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        digest, relative = line.split("  ", 1)
        if len(digest) != 64 or relative in result:
            raise CatalogResponseError("public checksum inventory is invalid")
        result[relative] = digest
    return result


def verify_frozen_catalog_snapshot(
    root: Path, source: RegistrySource, snapshot_date: str = _FROZEN_DATE
) -> FrozenCatalogReport:
    snapshot = frozen_catalog_snapshot(root, source, snapshot_date)
    topic = _ATLAS_TOPICS.get(source.source_id)
    if topic:
        files = [snapshot / "original/coverage" / f"{topic}.json"]
        files.extend(sorted((snapshot / "original/data" / topic).glob("*.json")))
        files.extend(sorted((snapshot / "original/metadata").glob("*.json")))
    else:
        files = sorted(path for path in snapshot.rglob("*") if path.is_file())
    if not files or any(path.is_symlink() for path in files):
        raise CatalogResponseError("frozen catalog file inventory is unsafe or empty")
    checksums = _checksum_inventory(root)
    for path in files:
        relative = path.relative_to(root).as_posix()
        expected = checksums.get(relative)
        if expected is None or sha256_file(path) != expected:
            raise CatalogResponseError("frozen catalog checksum verification failed")
    row_count = 0
    if topic:
        coverage = json.loads((snapshot / "original/coverage" / f"{topic}.json").read_text())
        coverages = coverage.get("coverages", {}).get("neighborhood")
        if coverage.get("params") != {"topic": topic} or not isinstance(coverages, list):
            raise CatalogResponseError("Atlas coverage metadata drift")
        periods = {str(item.get("period")) for item in coverages if item.get("population") == ""}
        data_files = sorted((snapshot / "original/data" / topic).glob("*.json"))
        if periods != {path.stem for path in data_files}:
            raise CatalogResponseError("Atlas coverage and data periods differ")
        for path in data_files:
            row_count += validate_atlas_payload(
                json.loads(path.read_text()), topic=topic, period=path.stem
            )
        topics = json.loads((snapshot / "original/metadata/topics.json").read_text()).get(
            "results", []
        )
        entry = next((item for item in topics if item.get("key") == topic), None)
        if not isinstance(entry, dict) or not entry.get("datasets"):
            raise CatalogResponseError("Atlas indicator organization metadata is missing")
    elif source.source_id == "cdc_svi_2022_tract":
        row_count = validate_svi_csv((snapshot / "original/2022/data/Illinois.csv").read_bytes())
    elif source.source_id == "hrsa_health_centers_current":
        row_count = validate_hrsa_csv(
            (
                snapshot / "original/data/Health_Center_Service_Delivery_and_LookAlike_Sites.csv"
            ).read_bytes()
        )
    return FrozenCatalogReport(source.source_id, snapshot_date, len(files), row_count)


class CatalogAdapter:
    """Plan the exact Task 11 catalog route and verify frozen compatibility snapshots."""

    def plan(self, source: RegistrySource) -> AcquisitionPlan:
        if source.source_id not in _LEGACY_DIRS:
            raise ValueError("source is not an approved Task 15 catalog source")
        topic = _ATLAS_TOPICS.get(source.source_id)
        destinations = (
            (f"original/coverage/{topic}.json", f"original/data/{topic}/", "original/metadata/")
            if topic
            else (
                f"original/data/{Path(urlsplit(str(source.endpoint_url)).path).name}",
                "requests/acquisition.json",
            )
        )
        return AcquisitionPlan(
            source_id=source.source_id,
            url=HttpUrl(str(source.endpoint_url)),
            parameters=tuple(source.request.parameters.items()),
            transport=source.transport,
            destination_paths=destinations,
            required_environment_variables=(),
            fallback_status=source.fallback.status,
        )
