from pathlib import Path

import pytest
from pydantic import ValidationError

from chicagohealthmap.manuscript.contracts import load_manuscript_contracts
from chicagohealthmap.manuscript.models import JournalContract


def test_repository_contracts_freeze_approved_limits() -> None:
    root = Path(__file__).resolve().parents[3]
    contracts = load_manuscript_contracts(root)
    assert contracts.journal.article_type == "Original Investigation"
    assert contracts.journal.main_text_words == 3000
    assert contracts.journal.abstract_words == 350
    assert contracts.journal.title_characters == 100
    assert contracts.journal.key_points_words == 100
    assert contracts.journal.max_main_displays == 5
    assert contracts.journal.reference_range == (50, 75)
    assert contracts.style.required_measure_phrase == (
        "EHR-diagnosed proportion among observed CAPriCORN adults"
    )
    assert set(contracts.agents) == {
        "orchestrator_editor", "artifact_lineage_agent", "methods_reporting_agent",
        "results_agent", "case_study_1_agent", "case_study_2_agent",
        "evidence_claims_agent", "discussion_policy_agent", "statistical_qa_agent",
        "jama_style_qa_agent",
    }
    assert contracts.gates["M1"].requires == ("S4", "S5", "S6", "S7")


def test_journal_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        JournalContract.model_validate(
            {
                "article_type": "Original Investigation",
                "main_text_words": 3000,
                "abstract_words": 350,
                "title_characters": 100,
                "key_points_words": 100,
                "max_main_displays": 5,
                "reference_range": [50, 75],
                "abstract_headings": ["Importance", "Objective", "Design", "Setting", "Participants", "Exposures", "Main Outcomes and Measures", "Results", "Conclusions and Relevance"],
                "key_point_headings": ["Question", "Findings", "Meaning"],
                "official_url": "https://jamanetwork.com/journals/jama-health-forum/pages/instructions-for-authors",
                "accessed": "2026-07-14",
                "revalidate_days_before_submission": 30,
                "unexpected": True,
            }
        )
