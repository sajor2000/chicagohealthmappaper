from pathlib import Path

import yaml  # type: ignore[import-untyped]


ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "literature_queries.yml"
PROTOCOL_PATH = ROOT / "docs" / "methods" / "literature_search_protocol.md"

EXPECTED_QUERIES = {
    "ehr_public_health": '("Electronic Health Records"[MeSH] OR electronic health record*[Title/Abstract] OR EHR[Title/Abstract]) AND ("Public Health Surveillance"[MeSH] OR public health surveillance[Title/Abstract] OR population health surveillance[Title/Abstract])',
    "small_area_chronic_disease": '(neighborhood*[Title/Abstract] OR "small area"[Title/Abstract] OR census tract*[Title/Abstract] OR geospatial[Title/Abstract]) AND (chronic disease*[Title/Abstract] OR hypertension[Title/Abstract] OR diabetes[Title/Abstract] OR COPD[Title/Abstract]) AND (electronic health record*[Title/Abstract] OR health information exchange[Title/Abstract])',
    "urban_life_expectancy": '("Life Expectancy"[MeSH] OR life expectancy[Title/Abstract] OR premature mortality[Title/Abstract]) AND (Chicago[Title/Abstract] OR urban[Title/Abstract] OR neighborhood*[Title/Abstract]) AND (inequit*[Title/Abstract] OR disparit*[Title/Abstract] OR gap[Title/Abstract])',
    "clinical_network_surveillance": '(CAPriCORN[Title/Abstract] OR clinical data research network*[Title/Abstract] OR health information exchange*[Title/Abstract] OR PCORnet[Title/Abstract]) AND (surveillance[Title/Abstract] OR population health[Title/Abstract] OR public health[Title/Abstract])',
    "local_resource_planning": '(federally qualified health center*[Title/Abstract] OR FQHC[Title/Abstract] OR community-based organization*[Title/Abstract]) AND (geospatial[Title/Abstract] OR neighborhood data[Title/Abstract] OR resource allocation[Title/Abstract] OR service planning[Title/Abstract])',
    "candidate_conditions": '(hypertension[Title/Abstract] OR diabetes[Title/Abstract] OR chronic obstructive pulmonary disease[Title/Abstract] OR heart failure[Title/Abstract] OR stroke[Title/Abstract] OR substance use disorder*[Title/Abstract]) AND (life expectancy[Title/Abstract] OR premature mortality[Title/Abstract]) AND (neighborhood*[Title/Abstract] OR census tract*[Title/Abstract] OR small area[Title/Abstract])',
}


def _load_config() -> dict[str, object]:
    return yaml.safe_load(CONFIG_PATH.read_text())


def test_initial_pubmed_queries_are_exact_and_versioned() -> None:
    config = _load_config()
    queries = config["queries"]
    assert isinstance(queries, list)
    assert {query["id"] for query in queries} == set(EXPECTED_QUERIES)

    for query in queries:
        assert query["id"]
        assert query["purpose"]
        assert query["rationale"]
        assert query["planned_evidence_use"]
        assert all(concept.strip() for concept in query["concepts"])
        assert query["active_version"] == 1
        assert query["versions"] == [
            {
                "version": 1,
                "query": EXPECTED_QUERIES[query["id"]],
                "status": "frozen",
                "frozen_on": "2026-07-14",
                "amendment_reason": "Initial prespecified query",
            }
        ]


def test_query_amendment_policy_is_append_only() -> None:
    config = _load_config()
    policy = config["amendment_policy"]
    assert policy["mode"] == "append_only"
    assert policy["replace_existing_versions"] is False
    assert policy["required_fields"] == [
        "version",
        "query",
        "status",
        "frozen_on",
        "amendment_reason",
    ]


def test_screening_protocol_prespecifies_required_rules() -> None:
    protocol = " ".join(PROTOCOL_PATH.read_text().split()).casefold()
    required_text = (
        "English-language human studies",
        "relevant methods papers",
        "urban or subregional geography",
        "EHR, claims, HIE, or clinical-network surveillance",
        "disease mapping",
        "life expectancy or mortality",
        "representativeness",
        "local planning",
        "purely individual prediction models",
        "include",
        "exclude",
        "background",
        "awaiting_full_text",
        "exactly one explicit exclusion reason",
    )
    for text in required_text:
        assert text.casefold() in protocol
