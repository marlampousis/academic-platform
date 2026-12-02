
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


CommitteeReviewAction = Literal[
    "AGREE",
    "DISAGREE",
    "REQUEST_CLARIFICATION",
]

CommitteeReviewScope = Literal[
    "FULL_REPORT",
    "REQUIREMENT",
]


class CommitteeReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: CommitteeReviewAction

    comment: str | None = Field(
        default=None,
        max_length=4000,
    )

    requirement_id: str | None = Field(
        default=None,
        max_length=120,
    )

    @field_validator("requirement_id")
    @classmethod
    def validate_requirement_id(cls, value):
        if value is None:
            return None

        value = value.strip()

        if not value:
            raise ValueError(
                "requirement_id cannot be empty"
            )

        return value

    @model_validator(mode="after")
    def validate_feedback(self):
        if self.comment is not None:
            self.comment = self.comment.strip() or None

        if (
            self.action in {
                "DISAGREE",
                "REQUEST_CLARIFICATION",
            }
            and not self.comment
        ):
            raise ValueError(
                "A comment is required for disagreement "
                "or clarification requests"
            )

        return self

    @property
    def review_scope(self) -> CommitteeReviewScope:
        return (
            "REQUIREMENT"
            if self.requirement_id is not None
            else "FULL_REPORT"
        )


class CommitteeReviewResponse(BaseModel):
    event_id: int
    artifact_id: int
    reviewer_id: int
    action: CommitteeReviewAction
    comment: str | None
    review_scope: CommitteeReviewScope
    requirement_id: str | None
    created_at: str
