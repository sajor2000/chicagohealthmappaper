import json
from datetime import date

import pytest

from chicagohealthmap.provenance.citations import CitationError, DataCitation


def _citation(**overrides: object) -> DataCitation:
    values = {
        "source_id": "cdc_places_current_tract",
        "organization": "Centers for Disease Control and Prevention",
        "title": "PLACES: Census Tract Data, 2025 release",
        "version": "2025",
        "year": "2025",
        "url": "https://data.cdc.gov/d/yjkw-uj5s",
        "accessed": date(2026, 7, 14),
        "catalog_id": "yjkw-uj5s",
    }
    values.update(overrides)
    return DataCitation(**values)  # type: ignore[arg-type]


def test_citation_renders_valid_csl_json_and_bibtex_dataset() -> None:
    citation = _citation()
    csl = json.loads(citation.to_csl_json())
    bibtex = citation.to_bibtex()

    assert csl["type"] == "dataset"
    assert csl["accessed"]["date-parts"] == [[2026, 7, 14]]
    assert csl["id"] == "cdc_places_current_tract_2025"
    assert bibtex.startswith("@dataset{cdc_places_current_tract_2025,")
    assert "catalog_id = {yjkw-uj5s}" in bibtex


def test_citation_rejects_missing_required_fields_and_protected_paths() -> None:
    with pytest.raises(CitationError, match="organization"):
        _citation(organization=" ")
    with pytest.raises(CitationError, match="protected path"):
        _citation(url="/Users/investigator/restricted/export")
    with pytest.raises(CitationError, match="protected path"):
        _citation(title="Dataset at /Users/investigator/restricted/export")


def test_first_party_citation_describes_access_restriction_without_paths() -> None:
    citation = _citation(
        source_id="capricorn_chicagohealthmap_export",
        organization="CAPriCORN and CONSCIENCE Project",
        title="Chicago Health Map restricted research extract; access restricted",
        version="extract 2026-05-27",
        year="2026",
        url="https://chicagohealthmap.com/",
        catalog_id=None,
    )
    rendered = citation.to_bibtex()
    assert "access restricted" in rendered
    assert "/Users/" not in rendered
