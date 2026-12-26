
from dataclasses import dataclass

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)


class EvaluationDraftValidationError(ValueError):
    """AI draft does not match the authorized context."""


@dataclass(frozen=True)
class EvaluationDraftContext:
    application_id: int
    committee_id: int
    committee_assignment_id: int

    # criterion_id -> (official code, official name)
    active_criteria: dict[int, tuple[str, str]]

    # Academic records authorized for this candidate.
    allowed_evidence: frozenset[tuple[str, int]]
    verification: dict | None = None


def validate_evaluation_draft(
    draft: AcademicEvaluationDraft,
    context: EvaluationDraftContext,
) -> None:
    """Validate an AI draft against trusted context.

    The context must be constructed from authorized
    database records, never from Gemini's response.
    """

    if (
        draft.application_id != context.application_id
        or draft.committee_id != context.committee_id
        or draft.committee_assignment_id
        != context.committee_assignment_id
    ):
        raise EvaluationDraftValidationError(
            "Evaluation draft identity mismatch"
        )

    if not draft.requires_human_review:
        raise EvaluationDraftValidationError(
            "Human review is mandatory"
        )

    expected_ids = set(context.active_criteria)

    if not expected_ids:
        raise EvaluationDraftValidationError(
            "No active evaluation criteria"
        )

    received_ids = {
        item.criterion_id
        for item in draft.criterion_drafts
    }

    if received_ids != expected_ids:
        raise EvaluationDraftValidationError(
            "Evaluation draft criterion coverage mismatch"
        )

    for item in draft.criterion_drafts:
        official_code, official_name = (
            context.active_criteria[item.criterion_id]
        )

        if (
            item.criterion_code != official_code
            or item.criterion_name != official_name
        ):
            raise EvaluationDraftValidationError(
                f"Criterion identity mismatch: "
                f"{item.criterion_id}"
            )

        for reference in item.evidence_references:
            key = (
                reference.collection,
                reference.record_id,
            )

            if key not in context.allowed_evidence:
                raise EvaluationDraftValidationError(
                    "Evidence reference is not authorized: "
                    f"{reference.collection}/"
                    f"{reference.record_id}"
                )
