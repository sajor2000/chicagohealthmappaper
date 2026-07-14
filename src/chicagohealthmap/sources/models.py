"""Validated, credential-free source and raw snapshot contracts."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, NoReturn

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$")]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SECRET_HEADERS = frozenset({"authorization", "cookie", "proxy-authorization", "x-api-key"})
_SECRET_QUERY_PARAMETERS = frozenset(
    {
        "access_token",
        "api-key",
        "api_key",
        "apikey",
        "authorization",
        "key",
        "password",
        "secret",
        "token",
    }
)


class _FrozenStringDict(dict[str, str]):
    """A serializable mapping that blocks mutation after model validation."""

    @staticmethod
    def _reject_mutation() -> NoReturn:
        raise TypeError("request metadata is immutable")

    def __setitem__(self, key: str, value: str) -> NoReturn:
        self._reject_mutation()

    def __delitem__(self, key: str) -> NoReturn:
        self._reject_mutation()

    def clear(self) -> NoReturn:
        self._reject_mutation()

    def pop(self, key: str, default: Any = None) -> NoReturn:
        self._reject_mutation()

    def popitem(self) -> NoReturn:
        self._reject_mutation()

    def setdefault(self, key: str, default: str | None = None) -> NoReturn:
        self._reject_mutation()

    def update(self, *args: Any, **kwargs: str) -> NoReturn:
        self._reject_mutation()

    # dict's stubs compare __ior__ with overloaded __or__; this intentionally never returns.
    def __ior__(self, value: Any) -> _FrozenStringDict:  # type: ignore[override,misc]
        self._reject_mutation()


def _validate_relative_path(value: str, field_name: str) -> str:
    path = Path(value)
    if not value.strip() or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{field_name} must be a non-empty repository-relative path")
    return value


class ContractModel(BaseModel):
    """Strict immutable base for persisted and loggable contracts."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Transport(StrEnum):
    """Supported ways to acquire a source."""

    local = "local"
    census_api = "census_api"
    socrata = "socrata"
    arcgis = "arcgis"
    http_file = "http_file"
    documented_export = "documented_export"


class SourceSpec(ContractModel):
    """Authoritative origin and acquisition metadata for one source."""

    source_id: Identifier
    organization: NonEmptyText
    dataset_title: NonEmptyText
    transport: Transport
    landing_url: HttpUrl
    documentation_url: HttpUrl
    license: NonEmptyText
    snapshot_subdir: str

    @field_validator("snapshot_subdir")
    @classmethod
    def validate_snapshot_subdir(cls, value: str) -> str:
        return _validate_relative_path(value, "snapshot_subdir")


class RequestRecord(ContractModel):
    """Credential-free metadata safe to persist in acquisition provenance."""

    method: str
    url: HttpUrl
    query: Mapping[str, str] = Field(default_factory=_FrozenStringDict)
    headers: Mapping[str, str] = Field(default_factory=_FrozenStringDict)

    @field_validator("method")
    @classmethod
    def normalize_method(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("method must not be blank")
        return normalized

    @field_validator("query")
    @classmethod
    def reject_secret_query_parameters(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        forbidden = sorted(key for key in value if key.lower() in _SECRET_QUERY_PARAMETERS)
        if forbidden:
            raise ValueError(f"query contains credential parameter(s): {', '.join(forbidden)}")
        return _FrozenStringDict(value)

    @field_validator("headers")
    @classmethod
    def reject_secret_headers(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        forbidden = sorted(key for key in value if key.lower() in _SECRET_HEADERS)
        if forbidden:
            raise ValueError(f"headers contain credential value(s): {', '.join(forbidden)}")
        return _FrozenStringDict(value)


class SnapshotFile(ContractModel):
    """Integrity and size metadata for one immutable raw snapshot file."""

    path: str
    sha256: Sha256
    byte_count: int = Field(ge=0)
    row_count: int | None = Field(default=None, ge=0)
    page_count: int | None = Field(default=None, ge=0)

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        return _validate_relative_path(value, "path")


class ValidationStatus(StrEnum):
    """Outcome of validating a completed snapshot."""

    pending = "pending"
    passed = "passed"
    failed = "failed"


class SnapshotManifest(ContractModel):
    """Provenance manifest for a complete immutable raw snapshot."""

    source_id: Identifier
    snapshot_id: NonEmptyText
    snapshot_date: date
    retrieval_started_at: datetime
    retrieval_completed_at: datetime
    files: tuple[SnapshotFile, ...] = Field(min_length=1)
    validation_status: ValidationStatus

    @field_validator("snapshot_date", mode="before")
    @classmethod
    def require_iso_snapshot_date(cls, value: Any) -> Any:
        if isinstance(value, str) and not _ISO_DATE.fullmatch(value):
            raise ValueError("snapshot_date must use ISO YYYY-MM-DD format")
        return value

    @field_validator("retrieval_started_at", "retrieval_completed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("retrieval timestamps must include a timezone")
        return value

    @model_validator(mode="after")
    def check_retrieval_order(self) -> SnapshotManifest:
        if self.retrieval_completed_at < self.retrieval_started_at:
            raise ValueError("retrieval_completed_at must not precede retrieval_started_at")
        return self
