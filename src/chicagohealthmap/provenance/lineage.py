"""Variable- and artifact-level provenance contracts."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping, Set
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd  # type: ignore[import-untyped]

from chicagohealthmap.config import ProjectPaths
from chicagohealthmap.external.normalize import (
    REQUIRED_PROVENANCE_COLUMNS,
    verify_public_provenance,
)
from chicagohealthmap.provenance.citations import citations_for_project, write_citations
from chicagohealthmap.sources.registry import load_registry


class LineageError(ValueError):
    """Processed fields or published artifacts have incomplete lineage."""


@dataclass(frozen=True)
class LineageRecord:
    output_dataset: str
    output_field: str
    transformation_function: str
    transformation_version: str
    input_dataset: str
    input_field: str
    source_id: str
    snapshot_id: str
    evidence_decision_reference: str

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if not value.strip():
                raise LineageError(f"{name} must not be blank")


@dataclass(frozen=True)
class TableFigureSource:
    artifact_id: str
    artifact_type: str
    dataset_id: str


def verify_processed_fields(
    processed_fields: Mapping[str, Set[str]], lineage: Iterable[LineageRecord]
) -> None:
    observed = {(record.output_dataset, record.output_field) for record in lineage}
    missing = sorted(
        (dataset, field)
        for dataset, fields in processed_fields.items()
        for field in fields
        if (dataset, field) not in observed
    )
    if missing:
        rendered = ", ".join(f"{dataset}.{field}" for dataset, field in missing)
        raise LineageError(f"processed fields lack lineage: {rendered}")


def verify_artifact_references(
    references: Iterable[TableFigureSource], registered_datasets: Set[str]
) -> None:
    unregistered = sorted(
        {record.dataset_id for record in references if record.dataset_id not in registered_datasets}
    )
    if unregistered:
        raise LineageError(
            f"artifact references unregistered dataset(s): {', '.join(unregistered)}"
        )


def _write_csv(path: Path, rows: list[dict[str, object]], fields: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_provenance_reports(
    output_dir: Path,
    *,
    inventory: Iterable[Mapping[str, object]],
    lineage: Iterable[LineageRecord],
    artifact_sources: Iterable[TableFigureSource],
) -> tuple[Path, Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    inventory_rows = sorted(
        (dict(row) for row in inventory), key=lambda row: tuple(map(str, row.values()))
    )
    lineage_rows = sorted((asdict(row) for row in lineage), key=lambda row: tuple(row.values()))
    artifact_rows = sorted(
        (asdict(row) for row in artifact_sources), key=lambda row: tuple(row.values())
    )
    inventory_fields = tuple(inventory_rows[0]) if inventory_rows else ("source_id", "snapshot_id")
    lineage_fields = tuple(LineageRecord.__dataclass_fields__)
    artifact_fields = tuple(TableFigureSource.__dataclass_fields__)
    paths = (
        output_dir / "data_source_inventory.csv",
        output_dir / "variable_lineage.csv",
        output_dir / "table_figure_sources.csv",
    )
    _write_csv(paths[0], inventory_rows, inventory_fields)
    _write_csv(paths[1], lineage_rows, lineage_fields)
    _write_csv(paths[2], artifact_rows, artifact_fields)
    return paths


def build_project_provenance(paths: ProjectPaths) -> tuple[Path, ...]:
    """Build citations, inventory, and complete field lineage for materialized public tables."""

    registry = verify_public_provenance(paths)
    parquet_paths = sorted((paths.processed / "public").glob("*.parquet"))
    if not parquet_paths:
        raise LineageError("no normalized public tables were materialized")
    inventory = [
        {
            "source_id": source.source_id,
            "snapshot_id": f"{source.source_id}_2026-07-13",
            "organization": source.organization,
            "dataset_title": source.dataset_title,
            "release_vintage": source.release,
            "access_date": source.access_date.isoformat(),
            "license": source.license,
            "catalog_id": source.catalog_id or "",
            "citation_id": next(
                item.citation_id
                for item in citations_for_project(paths)
                if item.source_id == source.source_id
            ),
        }
        for source in sorted(registry.sources, key=lambda item: item.source_id)
    ]
    inventory.extend(
        {
            "source_id": citation.source_id,
            "snapshot_id": f"{citation.source_id}_{citation.version.split()[-1]}",
            "organization": citation.organization,
            "dataset_title": citation.title,
            "release_vintage": citation.version,
            "access_date": citation.accessed.isoformat(),
            "license": "restricted" if "restricted" in citation.title else "public website methods",
            "catalog_id": citation.catalog_id or "",
            "citation_id": citation.citation_id,
        }
        for citation in citations_for_project(paths)
        if citation.source_id.startswith(("capricorn_", "chicagohealthmap_"))
    )
    records: list[LineageRecord] = []
    processed_fields: dict[str, set[str]] = {}
    for parquet_path in parquet_paths:
        frame = pd.read_parquet(parquet_path)
        dataset = parquet_path.stem
        processed_fields[dataset] = set(frame.columns)
        source_ids = sorted(set(frame["source_id"].astype(str)))
        snapshot_ids = sorted(set(frame["snapshot_id"].astype(str)))
        if not source_ids or not snapshot_ids:
            raise LineageError(f"{dataset} has incomplete source identity")
        for field in frame.columns:
            for source_id in source_ids:
                source_rows = frame.loc[frame["source_id"].astype(str) == source_id]
                source_snapshots = sorted(set(source_rows["snapshot_id"].astype(str)))
                if len(source_snapshots) != 1:
                    raise LineageError(f"{dataset}.{field} has ambiguous snapshot identity")
                if field in REQUIRED_PROVENANCE_COLUMNS:
                    input_fields = {"provenance contract"}
                else:
                    input_fields = set()
                    for raw_map in source_rows["source_field_map"].drop_duplicates():
                        field_map = json.loads(str(raw_map))
                        input_fields.add(str(field_map.get(field, field)))
                transformation = {
                    "cdc_places_current_tract": "normalize_places",
                    "chicago_health_atlas_life_expectancy": "normalize_atlas",
                    "chicago_health_atlas_mortality": "normalize_atlas",
                    "census_acs_2022_5y": "normalize_acs",
                    "census_acs_2024_5y": "normalize_acs",
                }.get(dataset, "normalize_all_public")
                for input_field in sorted(input_fields):
                    records.append(
                        LineageRecord(
                            output_dataset=dataset,
                            output_field=field,
                            transformation_function=transformation,
                            transformation_version="1",
                            input_dataset="immutable frozen snapshot",
                            input_field=input_field,
                            source_id=source_id,
                            snapshot_id=source_snapshots[0],
                            evidence_decision_reference=f"config/source_registry.yml#{source_id}",
                        )
                    )
    verify_processed_fields(processed_fields, records)
    reports = write_provenance_reports(
        paths.provenance, inventory=inventory, lineage=records, artifact_sources=[]
    )
    return (*reports, *write_citations(paths))


def verify_project_provenance(paths: ProjectPaths) -> None:
    """Verify materialized reports remain complete and registered."""

    verify_public_provenance(paths)
    required = {
        "data_source_inventory.csv",
        "variable_lineage.csv",
        "table_figure_sources.csv",
        "data_sources.csl.json",
        "data_sources.bib",
    }
    missing = sorted(name for name in required if not (paths.provenance / name).is_file())
    if missing:
        raise LineageError(f"provenance artifacts are missing: {', '.join(missing)}")
    inventory = pd.read_csv(paths.provenance / "data_source_inventory.csv", dtype=str)
    lineage = pd.read_csv(paths.provenance / "variable_lineage.csv", dtype=str)
    artifacts = pd.read_csv(paths.provenance / "table_figure_sources.csv", dtype=str)
    registered = {
        source.source_id
        for source in load_registry(paths.root / "config/source_registry.yml").sources
    }
    if not registered <= set(inventory["source_id"]):
        raise LineageError("data source inventory is incomplete")
    if lineage.empty or lineage.isna().any(axis=None):
        raise LineageError("variable lineage is incomplete")
    parquet_paths = sorted((paths.processed / "public").glob("*.parquet"))
    registered_datasets = {path.stem for path in parquet_paths}
    verify_artifact_references(
        [
            TableFigureSource(
                artifact_id=str(row.artifact_id),
                artifact_type=str(row.artifact_type),
                dataset_id=str(row.dataset_id),
            )
            for row in artifacts.itertuples(index=False)
        ],
        registered_datasets,
    )
    try:
        csl = json.loads((paths.provenance / "data_sources.csl.json").read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise LineageError("CSL citation file is invalid") from error
    expected_citations = citations_for_project(paths)
    if (
        not isinstance(csl, list)
        or {item.get("id") for item in csl if isinstance(item, dict)}
        != {item.citation_id for item in expected_citations}
        or any(
            not isinstance(item, dict)
            or item.get("type") != "dataset"
            or not item.get("title")
            or not item.get("URL")
            for item in csl
        )
    ):
        raise LineageError("dataset citations are incomplete")
    bibtex = (paths.provenance / "data_sources.bib").read_text(encoding="utf-8")
    if bibtex.count("@dataset{") != len(expected_citations):
        raise LineageError("BibTeX dataset citations are incomplete")
    for parquet_path in parquet_paths:
        fields = set(pd.read_parquet(parquet_path).columns)
        observed = set(lineage.loc[lineage["output_dataset"] == parquet_path.stem, "output_field"])
        if not fields <= observed:
            raise LineageError(f"processed fields lack lineage: {parquet_path.stem}")
