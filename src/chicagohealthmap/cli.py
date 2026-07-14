import json
from datetime import date
from json import JSONDecodeError
from pathlib import Path
from typing import Any

import typer
import yaml  # type: ignore[import-untyped]
from pydantic import ValidationError

from chicagohealthmap import __version__
from chicagohealthmap.config import ProjectPaths
from chicagohealthmap.ingest.schemas import SchemaContractError, load_schema_catalog
from chicagohealthmap.sources.first_party import (
    SOURCE_ID,
    SNAPSHOT_SUBDIR,
    WEBSITE_SOURCE_SPEC,
    ArchiveSafetyError,
    FirstPartyInventory,
    FirstPartyValidationError,
    WebsiteArchiveExpectation,
    WebsiteArchiveSettings,
    inventory_first_party,
    preserve_first_party,
    preserve_website_archives,
)
from chicagohealthmap.sources.models import SnapshotManifest
from chicagohealthmap.sources.registry import (
    export_acquisition_matrix_bytes,
    load_registry,
)
from chicagohealthmap.sources.snapshot import (
    SnapshotError,
    SnapshotExistsError,
    sha256_file,
)

app = typer.Typer(no_args_is_help=True)
sources_app = typer.Typer(no_args_is_help=True)
ehr_app = typer.Typer(no_args_is_help=True)
app.add_typer(sources_app, name="sources")
app.add_typer(ehr_app, name="ehr")


@app.callback()
def main() -> None:
    """Run Chicago Health Map scientific pipelines."""


@app.command()
def version() -> None:
    typer.echo(f"chicagohealthmap {__version__}")


def _first_party_config(paths: ProjectPaths) -> dict[str, Any]:
    config_path = paths.root / "config" / "first_party_sources.yml"
    loaded = yaml.safe_load(config_path.read_text())
    if not isinstance(loaded, dict):
        raise typer.BadParameter("first-party source configuration must be a mapping")
    return loaded


def _load_first_party_config(paths: ProjectPaths) -> dict[str, Any]:
    try:
        return _first_party_config(paths)
    except (OSError, yaml.YAMLError):
        typer.echo("First-party source configuration is missing or invalid", err=True)
        raise typer.Exit(code=1) from None


def _first_party_settings(paths: ProjectPaths) -> tuple[str, date, tuple[str, ...]]:
    config = _load_first_party_config(paths)
    try:
        configured_source = config["source_id"]
        raw_snapshot_date = config["snapshot_date"]
        raw_files = config["files"]
        if not isinstance(configured_source, str) or not configured_source:
            raise ValueError
        if not isinstance(raw_snapshot_date, str):
            raise ValueError
        configured_date = date.fromisoformat(raw_snapshot_date)
        if raw_snapshot_date != configured_date.isoformat():
            raise ValueError
        if (
            not isinstance(raw_files, list)
            or not raw_files
            or any(not isinstance(name, str) or not name for name in raw_files)
            or len(set(raw_files)) != len(raw_files)
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        typer.echo("First-party source configuration is missing or invalid", err=True)
        raise typer.Exit(code=1) from None
    return configured_source, configured_date, tuple(raw_files)


def _website_archive_settings(paths: ProjectPaths) -> WebsiteArchiveSettings:
    config = _load_first_party_config(paths)
    try:
        raw = config["website_methods"]
        if not isinstance(raw, dict):
            raise ValueError
        source_id = raw["source_id"]
        raw_date = raw["snapshot_date"]
        expected_archive_count = raw["expected_archive_count"]
        expected_member_count = raw["expected_member_count"]
        expected_duplicate_count = raw["expected_duplicate_content_count"]
        raw_archives = raw["archives"]
        if not isinstance(source_id, str) or source_id != WEBSITE_SOURCE_SPEC.source_id:
            raise ValueError
        if not isinstance(raw_date, str):
            raise ValueError
        snapshot_date = date.fromisoformat(raw_date)
        if raw_date != snapshot_date.isoformat():
            raise ValueError
        counts = (expected_archive_count, expected_member_count, expected_duplicate_count)
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in counts
        ):
            raise ValueError
        if not isinstance(raw_archives, list) or len(raw_archives) != expected_archive_count:
            raise ValueError
        archive_settings: list[WebsiteArchiveExpectation] = []
        for item in raw_archives:
            if not isinstance(item, dict) or set(item) != {"filename", "sha256"}:
                raise ValueError
            filename = item["filename"]
            digest = item["sha256"]
            if (
                not isinstance(filename, str)
                or not filename
                or Path(filename).name != filename
                or not isinstance(digest, str)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
            ):
                raise ValueError
            archive_settings.append(WebsiteArchiveExpectation(filename=filename, sha256=digest))
        if len({archive.filename.casefold() for archive in archive_settings}) != len(
            archive_settings
        ):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        typer.echo("Website archive configuration is missing or invalid", err=True)
        raise typer.Exit(code=1) from None
    return WebsiteArchiveSettings(
        source_id=source_id,
        snapshot_date=snapshot_date,
        expected_archive_count=expected_archive_count,
        expected_member_count=expected_member_count,
        expected_duplicate_content_count=expected_duplicate_count,
        archives=tuple(archive_settings),
    )


def _print_inventory(inventory: FirstPartyInventory) -> None:
    typer.echo(f"Expected files: {inventory.expected_count}")
    typer.echo(f"Observed files: {inventory.observed_count}")
    typer.echo(f"Observed empty files: {len(inventory.observed_empty_files)}")
    typer.echo(f"Missing files: {len(inventory.missing_files)}")
    typer.echo(f"Unexpected files: {len(inventory.unexpected_files)}")
    if inventory.methods_review_files:
        typer.echo("Methods review: " + ", ".join(inventory.methods_review_files))


def _ehr_blocker_payload(paths: ProjectPaths, snapshot_date: date) -> dict[str, Any]:
    """Build a disclosure-safe schema-evidence checkpoint without reading source rows."""

    catalog = load_schema_catalog(paths.root / "config" / "first_party_schemas.yml")
    fields = [field for table in catalog.tables.values() for field in table.fields]
    verified = sum(field.evidence_status.value == "verified" for field in fields)
    usable = sum(table.analysis_usable for table in catalog.tables.values())
    evidence = {
        "tables": len(catalog.tables),
        "field_positions": len(fields),
        "verified_positions": verified,
        "unverified_positions": len(fields) - verified,
        "analysis_usable_tables": usable,
    }
    findings: list[dict[str, Any]] = []
    if evidence["unverified_positions"] or usable != len(catalog.tables):
        findings.append(
            {
                "code": "unverified_schema",
                "severity": "fatal",
                "message": "semantic field contracts are not fully evidence-verified",
                "affected_row_count": 0,
            }
        )
    return {
        "source_id": SOURCE_ID,
        "snapshot_id": f"{SOURCE_ID}_{snapshot_date.isoformat()}",
        "gate_3_status": "closed" if findings else "eligible_for_review",
        "source_rows_read": 0,
        "schema_evidence": evidence,
        "findings": findings,
    }


def _write_ehr_checkpoint(paths: ProjectPaths, payload: dict[str, Any]) -> None:
    quality_dir = paths.outputs / "quality"
    quality_dir.mkdir(parents=True, exist_ok=True)
    (quality_dir / "ehr_quality.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    evidence = payload["schema_evidence"]
    summary = (
        "# EHR quality checkpoint\n\n"
        f"**Gate 3: {str(payload['gate_3_status']).upper()}**\n\n"
        "No source rows or values were read. This report contains schema-evidence counts only.\n\n"
        f"- tables: {evidence['tables']}\n"
        f"- field positions: {evidence['field_positions']}\n"
        f"- verified positions: {evidence['verified_positions']}\n"
        f"- unverified positions: {evidence['unverified_positions']}\n"
        f"- analysis-usable tables: {evidence['analysis_usable_tables']}\n"
    )
    (quality_dir / "ehr_quality_summary.md").write_text(summary, encoding="utf-8")


def _run_ehr_schema_checkpoint(snapshot_date: str) -> None:
    paths = ProjectPaths.discover()
    _, configured_date, _ = _first_party_settings(paths)
    try:
        parsed_date = date.fromisoformat(snapshot_date)
    except ValueError as error:
        raise typer.BadParameter(
            "must use ISO YYYY-MM-DD format", param_hint="--snapshot-date"
        ) from error
    if snapshot_date != parsed_date.isoformat() or parsed_date != configured_date:
        raise typer.BadParameter(
            f"must match configured snapshot date {configured_date.isoformat()}",
            param_hint="--snapshot-date",
        )
    try:
        payload = _ehr_blocker_payload(paths, parsed_date)
        _write_ehr_checkpoint(paths, payload)
    except (OSError, SchemaContractError):
        typer.echo("EHR schema checkpoint could not be generated", err=True)
        raise typer.Exit(code=1) from None
    if payload["gate_3_status"] == "closed":
        evidence = payload["schema_evidence"]
        typer.echo(
            "Gate 3 closed: "
            f"{evidence['unverified_positions']} unverified field positions across "
            f"{evidence['tables']} tables; no source rows read and no Parquet written",
            err=True,
        )
        raise typer.Exit(code=1)
    typer.echo("Schema evidence checkpoint is eligible for scientific review")


@ehr_app.command("ingest")
def ehr_ingest_command(snapshot_date: str = typer.Option(...)) -> None:
    """Stop before EHR ingestion unless every semantic position is verified."""

    _run_ehr_schema_checkpoint(snapshot_date)


@ehr_app.command("quality")
def ehr_quality_command(snapshot_date: str = typer.Option(...)) -> None:
    """Write a disclosure-safe Gate 3 checkpoint without guessing source semantics."""

    _run_ehr_schema_checkpoint(snapshot_date)


@sources_app.command("preserve-first-party")
def preserve_first_party_command(
    source_root: Path = typer.Option(..., exists=True, file_okay=False, readable=True),
    snapshot_date: str = typer.Option(...),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Inventory and immutably preserve the CAPriCORN/ChicagoHealthMap exports."""
    paths = ProjectPaths.discover()
    _, configured_snapshot_date, expected = _first_party_settings(paths)
    try:
        parsed_snapshot_date = date.fromisoformat(snapshot_date)
    except ValueError as error:
        raise typer.BadParameter(
            "must use ISO YYYY-MM-DD format", param_hint="--snapshot-date"
        ) from error
    if snapshot_date != parsed_snapshot_date.isoformat():
        raise typer.BadParameter("must use ISO YYYY-MM-DD format", param_hint="--snapshot-date")
    if parsed_snapshot_date != configured_snapshot_date:
        raise typer.BadParameter(
            f"must match configured snapshot date {configured_snapshot_date.isoformat()}",
            param_hint="--snapshot-date",
        )
    try:
        inventory = inventory_first_party(source_root, expected)
    except (OSError, ValidationError):
        typer.echo("Could not inventory the supplied source exports", err=True)
        raise typer.Exit(code=1) from None
    _print_inventory(inventory)

    if inventory.missing_files:
        typer.echo("Cannot preserve: missing expected export(s)", err=True)
        raise typer.Exit(code=1)
    if dry_run:
        typer.echo("Dry run: no files written")
        return

    try:
        manifest = preserve_first_party(source_root, paths.sources, parsed_snapshot_date, expected)
    except SnapshotExistsError:
        typer.echo(f"Snapshot already finalized for {parsed_snapshot_date.isoformat()}", err=True)
        raise typer.Exit(code=1) from None
    except FirstPartyValidationError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    except (SnapshotError, OSError, ValidationError):
        typer.echo("Snapshot preservation could not be completed", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Preserved files: {len(manifest.files)}")
    typer.echo(
        "Snapshot: "
        + str(paths.sources / SNAPSHOT_SUBDIR / "snapshots" / parsed_snapshot_date.isoformat())
    )


def _canonical_registry_paths(paths: ProjectPaths) -> tuple[Path, Path]:
    return (
        paths.root / "config" / "source_registry.yml",
        paths.root / "sources" / "public" / "_registry" / "acquisition_matrix.csv",
    )


@sources_app.command("list")
def list_sources_command() -> None:
    """List credential-free public-source identity and verification metadata."""
    paths = ProjectPaths.discover()
    registry_path, _ = _canonical_registry_paths(paths)
    try:
        registry = load_registry(registry_path)
    except (OSError, yaml.YAMLError, ValidationError):
        typer.echo("Canonical source registry is missing or invalid", err=True)
        raise typer.Exit(code=1) from None
    for source in sorted(registry.sources, key=lambda item: item.source_id):
        typer.echo(
            "\t".join(
                (
                    source.source_id,
                    source.organization,
                    source.transport,
                    source.release,
                    source.verification.status,
                )
            )
        )


@sources_app.command("matrix")
def source_matrix_command(check: bool = typer.Option(False, "--check")) -> None:
    """Render or check the deterministic acquisition review matrix."""
    paths = ProjectPaths.discover()
    registry_path, matrix_path = _canonical_registry_paths(paths)
    try:
        rendered = export_acquisition_matrix_bytes(load_registry(registry_path))
        if check:
            if matrix_path.read_bytes() != rendered:
                typer.echo("Acquisition matrix differs from canonical registry", err=True)
                raise typer.Exit(code=1)
            typer.echo("Acquisition matrix matches canonical registry")
            return
        matrix_path.parent.mkdir(parents=True, exist_ok=True)
        matrix_path.write_bytes(rendered)
    except (OSError, yaml.YAMLError, ValidationError):
        typer.echo("Canonical source registry or acquisition matrix is unavailable", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Wrote acquisition matrix: {matrix_path}")


@sources_app.command("preserve-website-archives")
def preserve_website_archives_command(
    archives: list[Path] = typer.Option(
        ..., "--archive", exists=True, dir_okay=False, readable=True
    ),
    snapshot_date: str = typer.Option(...),
) -> None:
    """Preserve and safely extract exact Chicago Health Map website captures."""
    try:
        parsed_snapshot_date = date.fromisoformat(snapshot_date)
    except ValueError as error:
        raise typer.BadParameter(
            "must use ISO YYYY-MM-DD format", param_hint="--snapshot-date"
        ) from error
    if snapshot_date != parsed_snapshot_date.isoformat():
        raise typer.BadParameter("must use ISO YYYY-MM-DD format", param_hint="--snapshot-date")

    paths = ProjectPaths.discover()
    settings = _website_archive_settings(paths)
    if parsed_snapshot_date != settings.snapshot_date:
        raise typer.BadParameter(
            f"must match configured snapshot date {settings.snapshot_date.isoformat()}",
            param_hint="--snapshot-date",
        )
    try:
        report = preserve_website_archives(
            tuple(archives), paths.sources, parsed_snapshot_date, settings
        )
    except SnapshotExistsError:
        typer.echo(f"Snapshot already finalized for {snapshot_date}", err=True)
        raise typer.Exit(code=1) from None
    except (ArchiveSafetyError, SnapshotError, OSError, ValidationError) as error:
        typer.echo(f"Website archive preservation failed: {error}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Archive records: {len(report.archives)}")
    typer.echo(f"Website members: {len(report.members)}")
    typer.echo(f"Duplicate content records: {len(report.duplicate_contents)}")
    typer.echo("Unsafe members: 0")
    typer.echo(
        "Snapshot: "
        + str(
            paths.sources
            / WEBSITE_SOURCE_SPEC.snapshot_subdir
            / "snapshots"
            / parsed_snapshot_date.isoformat()
        )
    )


@sources_app.command("verify")
def verify_source(
    source: str = typer.Option(..., "--source"),
) -> None:
    """Verify the finalized first-party snapshot against its manifest."""
    paths = ProjectPaths.discover()
    configured_source, snapshot_date, expected_files = _first_party_settings(paths)
    if source != configured_source or source != SOURCE_ID:
        raise typer.BadParameter(f"unknown source: {source}", param_hint="--source")

    snapshot = paths.sources / SNAPSHOT_SUBDIR / "snapshots" / snapshot_date.isoformat()
    try:
        manifest = SnapshotManifest.model_validate(
            json.loads((snapshot / "manifest.json").read_text())
        )
    except (OSError, JSONDecodeError, ValidationError):
        typer.echo("Snapshot metadata is missing or invalid", err=True)
        raise typer.Exit(code=1) from None

    identity_errors: list[str] = []
    if manifest.source_id != configured_source:
        identity_errors.append("Manifest source mismatch")
    if manifest.snapshot_date != snapshot_date:
        identity_errors.append("Manifest snapshot date mismatch")
    expected_snapshot_id = f"{configured_source}_{snapshot_date.isoformat()}"
    if manifest.snapshot_id != expected_snapshot_id:
        identity_errors.append("Manifest snapshot identity mismatch")

    expected_paths = {f"original/{name}" for name in expected_files}
    records = {record.path: record for record in manifest.files}
    manifest_duplicates = len(manifest.files) - len(records)
    manifest_paths = set(records)
    manifest_missing = expected_paths - manifest_paths
    manifest_unexpected = manifest_paths - expected_paths

    original = snapshot / "original"
    try:
        observed = {
            path.relative_to(snapshot).as_posix() for path in original.rglob("*") if path.is_file()
        }
    except OSError:
        typer.echo("Snapshot files could not be inventoried", err=True)
        raise typer.Exit(code=1) from None
    missing_paths = expected_paths - observed
    unexpected_paths = observed - expected_paths

    matching = 0
    mismatching = 0
    try:
        for relative_path in sorted(expected_paths & manifest_paths & observed):
            record = records[relative_path]
            candidate = snapshot / relative_path
            if (
                candidate.stat().st_size == record.byte_count
                and sha256_file(candidate) == record.sha256
            ):
                matching += 1
            else:
                mismatching += 1
    except OSError:
        typer.echo("Snapshot files could not be read", err=True)
        raise typer.Exit(code=1) from None

    for message in identity_errors:
        typer.echo(message)
    typer.echo(f"Manifest duplicate entries: {manifest_duplicates}")
    typer.echo(f"Manifest missing entries: {len(manifest_missing)}")
    typer.echo(f"Manifest unexpected entries: {len(manifest_unexpected)}")
    typer.echo(f"Matching checksums: {matching}")
    typer.echo(f"Mismatching checksums: {mismatching}")
    typer.echo(f"Missing files: {len(missing_paths)}")
    typer.echo(f"Unexpected files: {len(unexpected_paths)}")
    if (
        identity_errors
        or manifest_duplicates
        or manifest_missing
        or manifest_unexpected
        or mismatching
        or missing_paths
        or unexpected_paths
    ):
        raise typer.Exit(code=1)
