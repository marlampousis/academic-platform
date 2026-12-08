
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)


class EvaluationDraftQualityError(ValueError):
    """AI evaluation failed a deterministic quality rule."""


def validate_evaluation_draft_quality(
    draft: AcademicEvaluationDraft,
) -> None:
    """
    Enforce quality rules that can be checked reliably.

    The current evaluation input does not contain
    verified interview records.
    """

    for section in draft.criterion_drafts:

        if section.criterion_code != "INTERVIEW":
            continue

        if section.evidence_references:
            raise EvaluationDraftQualityError(
                "Interview has unsupported evidence references"
            )

        if section.strengths:
            raise EvaluationDraftQualityError(
                "Interview strengths require interview evidence"
            )

        if section.weaknesses:
            raise EvaluationDraftQualityError(
                "Missing interview evidence is not a weakness"
            )

        if not section.missing_information:
            raise EvaluationDraftQualityError(
                "Interview must identify missing information"
            )

        if not section.uncertainty:
            raise EvaluationDraftQualityError(
                "Interview must explain uncertainty"
            )
