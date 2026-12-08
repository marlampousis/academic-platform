
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


EvidenceCollection = Literal[
    "degrees",
    "publications",
    "research_projects",
    "teaching_experience",
]


class EvaluationEvidenceReference(BaseModel):
    collection: EvidenceCollection
    record_id: int = Field(gt=0)
    model_config = ConfigDict(extra="forbid")


class CriterionEvaluationDraft(BaseModel):
    criterion_id: int = Field(gt=0)
    criterion_code: str = Field(min_length=1)
    criterion_name: str = Field(min_length=1)

    assessment: str = Field(min_length=1)

    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)

    missing_information: list[str] = Field(
        default_factory=list
    )

    evidence_references: list[
        EvaluationEvidenceReference
    ] = Field(default_factory=list)

    uncertainty: str | None = None

    @model_validator(mode="after")
    def validate_evidence_references(self):
        keys = [
            (ref.collection, ref.record_id)
            for ref in self.evidence_references
        ]

        if len(keys) != len(set(keys)):
            raise ValueError(
                "Duplicate evidence references are not allowed"
            )

        return self

    model_config = ConfigDict(extra="forbid")


class AcademicEvaluationDraft(BaseModel):
    application_id: int = Field(gt=0)
    committee_id: int = Field(gt=0)
    committee_assignment_id: int = Field(gt=0)

    criterion_drafts: list[
        CriterionEvaluationDraft
    ] = Field(min_length=1)

    overall_summary: str = Field(min_length=1)

    requires_human_review: Literal[True] = True

    @model_validator(mode="after")
    def validate_unique_criteria(self):
        ids = [
            criterion.criterion_id
            for criterion in self.criterion_drafts
        ]

        if len(ids) != len(set(ids)):
            raise ValueError(
                "Each criterion must appear exactly once"
            )

        return self
    
    model_config = ConfigDict(extra="forbid")