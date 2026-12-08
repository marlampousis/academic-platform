
from dataclasses import dataclass

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
    CriterionEvaluationDraft,
)
from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
)
from app.ai.services.evaluation_draft_quality_service import (
    EvaluationDraftQualityError,
    validate_evaluation_draft_quality,
)


class EvaluationDraftEditError(ValueError):
    """Proposed human edit is invalid."""


class EvaluationDraftVersionConflict(
    EvaluationDraftEditError
):
    """The reviewer edited an outdated draft version."""


EDITABLE_FIELDS = (
    "assessment",
    "strengths",
    "weaknesses",
    "missing_information",
    "uncertainty",
)


@dataclass(frozen=True)
class PreparedCriterionEdit:
    criterion_id: int
    previous_version: int
    new_version: int
    before_json: dict
    after_json: dict


def prepare_evaluation_criterion_edit(
    *,
    draft: AcademicEvaluationDraft,
    request: EvaluationCriterionEditRequest,
    current_version: int,
) -> PreparedCriterionEdit:
    """
    Prepare a human correction without database writes.

    Preserve criterion identity and evidence references.
    Check version consistency and the edited section's
    deterministic quality rules.
    """

    if current_version < 1:
        raise EvaluationDraftEditError(
            "Invalid current draft version"
        )

    if request.expected_version != current_version:
        raise EvaluationDraftVersionConflict(
            "The draft has changed since it was opened"
        )

    matches = [
        section
        for section in draft.criterion_drafts
        if section.criterion_id == request.criterion_id
    ]

    if len(matches) != 1:
        raise EvaluationDraftEditError(
            "Criterion is not present exactly once"
        )

    original = matches[0]
    before = original.model_dump(mode="json")

    updated_data = dict(before)

    for field in EDITABLE_FIELDS:
        updated_data[field] = getattr(request, field)

    updated = CriterionEvaluationDraft.model_validate(
        updated_data
    )

    after = updated.model_dump(mode="json")

    if before == after:
        raise EvaluationDraftEditError(
            "The proposed correction makes no changes"
        )

    # Validate only the edited criterion. This allows
    # reviewers to correct an older AI artifact even
    # when another criterion still has quality issues.
    check_draft = draft.model_copy(
        update={"criterion_drafts": [updated]},
        deep=True,
    )

    try:
        validate_evaluation_draft_quality(check_draft)
    except EvaluationDraftQualityError as exc:
        raise EvaluationDraftEditError(
            "The corrected criterion fails quality checks"
        ) from exc

    return PreparedCriterionEdit(
        criterion_id=request.criterion_id,
        previous_version=current_version,
        new_version=current_version + 1,
        before_json=before,
        after_json=after,
    )
