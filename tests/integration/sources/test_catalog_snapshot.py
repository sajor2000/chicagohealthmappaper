from __future__ import annotations

from pathlib import Path

import pytest

from chicagohealthmap.sources.adapters.catalog import (
    CatalogResponseError,
    frozen_catalog_snapshot,
    verify_frozen_catalog_snapshot,
)
from chicagohealthmap.sources.registry import load_registry


ROOT = Path(__file__).parents[3]


@pytest.mark.parametrize(
    "source_id,minimum_files",
    [
        ("chicago_health_atlas_life_expectancy", 17),
        ("chicago_health_atlas_mortality", 13),
        ("cdc_svi_2022_tract", 5),
        ("hrsa_health_centers_current", 3),
    ],
)
def test_frozen_catalog_snapshots_are_hash_and_semantic_verified(
    source_id: str, minimum_files: int
) -> None:
    source = load_registry(ROOT / "config/source_registry.yml").by_id[source_id]
    report = verify_frozen_catalog_snapshot(ROOT, source, "2026-07-13")
    assert report.file_count >= minimum_files
    assert report.snapshot_date == "2026-07-13"
    assert report.legacy_layout is True


def test_frozen_verifier_rejects_date_drift() -> None:
    source = load_registry(ROOT / "config/source_registry.yml").by_id["cdc_svi_2022_tract"]
    with pytest.raises(CatalogResponseError, match="2026-07-13"):
        verify_frozen_catalog_snapshot(ROOT, source, "2026-07-14")


def test_legacy_path_is_inside_public_root() -> None:
    source = load_registry(ROOT / "config/source_registry.yml").by_id["hrsa_health_centers_current"]
    path = frozen_catalog_snapshot(ROOT, source, "2026-07-13")
    assert path.relative_to(ROOT / "sources/public")
    assert not path.is_symlink()
