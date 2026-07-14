"""Inventory and immutable preservation of first-party Health Map exports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from chicagohealthmap.sources.models import SnapshotFile, SnapshotManifest, SourceSpec, Transport
from chicagohealthmap.sources.snapshot import SnapshotWriter, sha256_file

SOURCE_ID = "capricorn_chicagohealthmap_export_2026_05_27"
SNAPSHOT_SUBDIR = "first_party/capricorn"
EXPECTED_EMPTY_FILES = ("drug_providers.text", "wic_locations.text")

SOURCE_SPEC = SourceSpec.model_validate(
    {
        "source_id": SOURCE_ID,
        "organization": "CAPriCORN and CONSCIENCE Project",
        "dataset_title": "Chicago Health Map data exports",
        "transport": Transport.documented_export,
        "landing_url": "https://capricorncdrn.org/",
        "documentation_url": "https://capricorncdrn.org/",
        "license": "Redistribution terms not established; local preservation only",
        "snapshot_subdir": SNAPSHOT_SUBDIR,
    }
)


@dataclass(frozen=True, slots=True)
class FirstPartyInventory:
    """Observed state of an exact expected first-party export set."""

    expected_files: tuple[str, ...]
    files: tuple[SnapshotFile, ...]
    missing_files: tuple[str, ...]
    unexpected_files: tuple[str, ...]
    observed_empty_files: tuple[str, ...]
    methods_review_files: tuple[str, ...]

    @property
    def expected_count(self) -> int:
        return len(self.expected_files)

    @property
    def observed_count(self) -> int:
        return len(self.files)

    @property
    def zero_byte_files(self) -> tuple[str, ...]:
        return self.observed_empty_files


class FirstPartyValidationError(RuntimeError):
    """Raised when first-party exports cannot be safely preserved."""

    def __init__(self, message: str, inventory: FirstPartyInventory) -> None:
        super().__init__(message)
        self.inventory = inventory


def inventory_first_party(source_root: Path, expected: tuple[str, ...]) -> FirstPartyInventory:
    """Hash present expected exports and report missing, extra, and empty files."""
    source_root = Path(source_root)
    expected_set = frozenset(expected)
    observed_names = frozenset(path.name for path in source_root.glob("*.text") if path.is_file())
    missing = tuple(name for name in expected if name not in observed_names)
    unexpected = tuple(sorted(observed_names - expected_set))

    files = tuple(
        SnapshotFile(
            path=name,
            sha256=sha256_file(source_root / name),
            byte_count=(source_root / name).stat().st_size,
        )
        for name in expected
        if name in observed_names
    )
    observed_empty = tuple(file.path for file in files if file.byte_count == 0)
    methods_review = tuple(name for name in EXPECTED_EMPTY_FILES if name in observed_empty)
    return FirstPartyInventory(
        expected_files=expected,
        files=files,
        missing_files=missing,
        unexpected_files=unexpected,
        observed_empty_files=observed_empty,
        methods_review_files=methods_review,
    )


def preserve_first_party(
    source_root: Path,
    snapshot_root: Path,
    snapshot_date: date,
    expected: tuple[str, ...],
) -> SnapshotManifest:
    """Validate all expected exports, then copy and atomically publish them."""
    inventory = inventory_first_party(source_root, expected)
    if inventory.missing_files:
        missing = ", ".join(inventory.missing_files)
        raise FirstPartyValidationError(f"missing expected export(s): {missing}", inventory)

    expected_records = {record.path: record for record in inventory.files}
    with SnapshotWriter(snapshot_root, SOURCE_SPEC, snapshot_date) as writer:
        for name in expected:
            copied = writer.copy_file(Path(source_root) / name, f"original/{name}")
            if copied.sha256 != expected_records[name].sha256:
                raise FirstPartyValidationError(
                    f"source export changed during preservation: {name}", inventory
                )
        return writer.finalize()
