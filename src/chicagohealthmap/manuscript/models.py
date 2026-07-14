from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, HttpUrl, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class JournalContract(StrictModel):
    article_type: Literal["Original Investigation"]
    main_text_words: Literal[3000]
    abstract_words: Literal[350]
    title_characters: Literal[100]
    key_points_words: Literal[100]
    max_main_displays: Literal[5]
    reference_range: tuple[Literal[50], Literal[75]]
    abstract_headings: tuple[str, ...]
    key_point_headings: tuple[Literal["Question", "Findings", "Meaning"], ...]
    official_url: HttpUrl
    accessed: date
    revalidate_days_before_submission: Literal[30]


class StyleContract(StrictModel):
    required_measure_phrase: str
    paragraph_pattern: Literal["finding -> boundary -> implication"]
    prohibited_observational_verbs: tuple[str, ...]
    unsupported_superlatives: tuple[str, ...]
    policy_boundary: str


class AgentRole(StrictModel):
    responsibility: tuple[str, ...]
    permitted_inputs: tuple[str, ...]
    permitted_outputs: tuple[str, ...]
    prohibited_actions: tuple[str, ...]
    human_approval_required: tuple[str, ...]


class GateContract(StrictModel):
    requires: tuple[str, ...]
    artifacts: tuple[str, ...]
    acceptance: tuple[str, ...]


class ManuscriptContracts(StrictModel):
    journal: JournalContract
    style: StyleContract
    agents: dict[str, AgentRole]
    gates: dict[str, GateContract]

    @field_validator("gates")
    @classmethod
    def require_all_manuscript_gates(
        cls, value: dict[str, GateContract]
    ) -> dict[str, GateContract]:
        expected = {f"M{index}" for index in range(8)}
        if set(value) != expected:
            raise ValueError(f"gates must be exactly {sorted(expected)}")
        return value
