
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


EvaluationEditAction = Literal["EDIT_CRITERION"]


class EvaluationCriterionEditRequest(BaseModel):
    """
    Human correction to one AI-generated criterion.

    Evidence references and official criterion identity
    are deliberately not editable in this request.
    """

    model_config = ConfigDict(extra="forbid")

    criterion_id: int = Field(gt=0)

    # The version the reviewer opened.
    # Prevents silently overwriting newer edits.
    expected_version: int = Field(ge=1)

    assessment: str = Field(
        min_length=1,
        max_length=10000,
    )

    strengths: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    weaknesses: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    missing_information: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    uncertainty: str | None = Field(
        default=None,
        max_length=4000,
    )

    # Mandatory human explanation for the change.
    reason: str = Field(
        min_length=1,
        max_length=4000,
    )

    @field_validator(
        "assessment",
        "reason",
    )
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError(
                "Required text cannot be blank"
            )

        return value

    @field_validator(
        "strengths",
        "weaknesses",
        "missing_information",
    )
    @classmethod
    def validate_text_lists(
        cls,
        values: list[str],
    ) -> list[str]:
        cleaned = []

        for value in values:
            text = value.strip()

            if not text:
                raise ValueError(
                    "Review lists cannot contain blank entries"
                )

            if len(text) > 2000:
                raise ValueError(
                    "Review list entry exceeds 2000 characters"
                )

            cleaned.append(text)

        return cleaned

    @field_validator("uncertainty")
    @classmethod
    def validate_uncertainty(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        return value.strip() or None


class EvaluationCriterionEditResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: int = Field(gt=0)
    artifact_id: int = Field(gt=0)
    reviewer_id: int = Field(gt=0)

    action: EvaluationEditAction = "EDIT_CRITERION"

    criterion_id: int = Field(gt=0)

    previous_version: int = Field(ge=1)
    new_version: int = Field(ge=2)

    reason: str = Field(min_length=1)

    created_at: str = Field(min_length=1)


class EvaluationReviewVersionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_id: int = Field(gt=0)

    original_version: int = 1

    current_version: int = Field(ge=1)

    total_edits: int = Field(ge=0)

    requires_human_review: bool = True
