import json
from datetime import date
from pathlib import Path
from typing import Any

import typer
import yaml  # type: ignore[import-untyped]

from chicagohealthmap import __version__
from chicagohealthmap.config import ProjectPaths
from chicagohealthmap.sources.first_party import (
    SOURCE_ID,
    SNAPSHOT_SUBDIR,
    FirstPartyInventory,
    FirstPartyValidationError,
    inventory_first_party,
    preserve_first_party,
)
from chicagohealthmap.sources.models import SnapshotManifest
from chicagohealthmap.sources.snapshot import sha256_file

app = typer.Typer(no_args_is_help=True)
sources_app = typer.Typer(no_args_is_help=True)
app.add_typer(sources_app, name="sources")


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


def _print_inventory(inventory: FirstPartyInventory) -> None:
    typer.echo(f"Expected files: {inventory.expected_count}")
    typer.echo(f"Observed files: {inventory.observed_count}")
    typer.echo(f"Observed empty files: {len(inventory.observed_empty_files)}")
    typer.echo(f"Missing files: {len(inventory.missing_files)}")
    typer.echo(f"Unexpected files: {len(inventory.unexpected_files)}")
    if inventory.methods_review_files:
        typer.echo("Methods review: " + ", ".join(inventory.methods_review_files))


@sources_app.command("preserve-first-party")
def preserve_first_party_command(
    source_root: Path = typer.Option(..., exists=True, file_okay=False, readable=True),
    snapshot_date: str = typer.Option(...),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Inventory and immutably preserve the CAPriCORN/ChicagoHealthMap exports."""
    paths = ProjectPaths.discover()
    config = _first_party_config(paths)
    expected = tuple(str(name) for name in config["files"])
    try:
        parsed_snapshot_date = date.fromisoformat(snapshot_date)
    except ValueError as error:
        raise typer.BadParameter(
            "must use ISO YYYY-MM-DD format", param_hint="--snapshot-date"
        ) from error
    if snapshot_date != parsed_snapshot_date.isoformat():
        raise typer.BadParameter("must use ISO YYYY-MM-DD format", param_hint="--snapshot-date")
    inventory = inventory_first_party(source_root, expected)
    _print_inventory(inventory)

    if inventory.missing_files:
        typer.echo("Cannot preserve: missing expected export(s)", err=True)
        raise typer.Exit(code=1)
    if dry_run:
        typer.echo("Dry run: no files written")
        return

    try:
        manifest = preserve_first_party(source_root, paths.sources, parsed_snapshot_date, expected)
    except FirstPartyValidationError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=1) from error
    typer.echo(f"Preserved files: {len(manifest.files)}")
    typer.echo(
        "Snapshot: "
        + str(paths.sources / SNAPSHOT_SUBDIR / "snapshots" / parsed_snapshot_date.isoformat())
    )


@sources_app.command("verify")
def verify_source(
    source: str = typer.Option(..., "--source"),
) -> None:
    """Verify the finalized first-party snapshot against its manifest."""
    paths = ProjectPaths.discover()
    config = _first_party_config(paths)
    configured_source = str(config["source_id"])
    if source != configured_source or source != SOURCE_ID:
        raise typer.BadParameter(f"unknown source: {source}", param_hint="--source")

    snapshot_date = date.fromisoformat(str(config["snapshot_date"]))
    snapshot = paths.sources / SNAPSHOT_SUBDIR / "snapshots" / snapshot_date.isoformat()
    manifest = SnapshotManifest.model_validate(json.loads((snapshot / "manifest.json").read_text()))
    records = {record.path: record for record in manifest.files}
    matching = 0
    mismatching = 0
    missing = 0
    for relative_path, record in records.items():
        candidate = snapshot / relative_path
        if not candidate.is_file():
            missing += 1
        elif (
            candidate.stat().st_size == record.byte_count
            and sha256_file(candidate) == record.sha256
        ):
            matching += 1
        else:
            mismatching += 1

    original = snapshot / "original"
    observed = {
        path.relative_to(snapshot).as_posix() for path in original.rglob("*") if path.is_file()
    }
    unexpected = observed - records.keys()
    typer.echo(f"Matching checksums: {matching}")
    typer.echo(f"Mismatching checksums: {mismatching}")
    typer.echo(f"Missing files: {missing}")
    typer.echo(f"Unexpected files: {len(unexpected)}")
    if mismatching or missing or unexpected:
        raise typer.Exit(code=1)
