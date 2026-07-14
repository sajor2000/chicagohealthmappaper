import csv
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).parents[2]
PUBMED = ROOT / "sources/literature/pubmed/snapshots/2026-07-14"
PAPERCLIP = ROOT / "sources/literature/paperclip/snapshots/2026-07-14"
ALLOWED_DECISIONS = {"include", "exclude", "background", "awaiting_full_text"}
ALLOWED_VERIFICATION = {"OK", "gap", "unverified", "unavailable_full_text"}


def _csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_pubmed_pages_reconcile_to_unique_records() -> None:
    manifest = json.loads((PUBMED / "search_manifest.json").read_text(encoding="utf-8"))
    records = _csv_rows(PUBMED / "records.csv")
    configured = yaml.safe_load((ROOT / "config/literature_queries.yml").read_text())
    frozen = {item["id"]: item["versions"][0]["query"] for item in configured["queries"]}

    assert manifest["execution_date"] == "2026-07-14"
    assert manifest["investigator_review"] == "pending"
    assert {search["query_id"] for search in manifest["searches"]} == set(frozen)
    observed: dict[str, set[str]] = {}
    all_pmids: set[str] = set()
    for search in manifest["searches"]:
        assert search["original_query"] == frozen[search["query_id"]]
        assert search["applied_filters"] == {"language": "english"}
        page_pmids = [pmid for page in search["pages"] for pmid in page["pmids"]]
        assert len(page_pmids) == search["total_count"]
        assert len(set(page_pmids)) == search["total_count"]
        observed[search["query_id"]] = set(page_pmids)
        all_pmids.update(page_pmids)

    assert len(records) == len(all_pmids)
    assert len({row["pmid"] for row in records}) == len(records)
    for row in records:
        expected = sorted(query_id for query_id, pmids in observed.items() if row["pmid"] in pmids)
        assert row["query_ids"] == ";".join(expected)


def test_screening_contract_is_conservative_and_pending_review() -> None:
    records = _csv_rows(PUBMED / "records.csv")
    screening = _csv_rows(PUBMED / "screening.csv")

    assert {row["pmid"] for row in screening} == {row["pmid"] for row in records}
    for row in screening:
        assert row["decision"] in ALLOWED_DECISIONS
        assert row["reviewer"] == "codex_initial_screen"
        assert row["investigator_review"] == "pending"
        if row["title_abstract_status"] == "pending_initial_screen":
            assert row["full_text_required"] == "unknown"
        assert bool(row["exclusion_reason"]) is (row["decision"] == "exclude")


def test_full_text_and_evidence_claims_use_explicit_verification_status() -> None:
    full_text = _csv_rows(PAPERCLIP / "full_text_manifest.csv")
    assert all(row["verification_status"] in ALLOWED_VERIFICATION for row in full_text)

    matrix = (ROOT / "docs/methods/evidence_matrix.md").read_text(encoding="utf-8")
    assert "Investigator review: **pending**" in matrix
    assert "| gap |" in matrix
    assert "Gate 2 status: **pending investigator review**" in matrix


def test_tavily_failure_is_preserved_exactly() -> None:
    rows = _csv_rows(ROOT / "sources/literature/tool_failures.csv")
    assert any(
        row["tool"] == "Tavily MCP"
        and row["failure_code"] == "monthly_cap_reached_bonus_eligible"
        and row["date"] == "2026-07-14"
        for row in rows
    )
