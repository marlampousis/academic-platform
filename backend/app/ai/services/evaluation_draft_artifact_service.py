
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.evaluation_draft_validation_service import (
    EvaluationDraftContext,
    validate_evaluation_draft,
)


class EvaluationDraftArtifactError(ValueError):
    """Evaluation artifact metadata is invalid."""


def build_evaluation_draft_artifact_payload(
    *,
    draft: AcademicEvaluationDraft,
    validation_context: EvaluationDraftContext,
    source_matching_artifact_id: int,
) -> dict:
    """
    Build a validated, traceable AI evaluation payload.

    No database modifications are performed.
    """

    if source_matching_artifact_id <= 0:
        raise EvaluationDraftArtifactError(
            "Invalid source matching artifact ID"
        )

    # Revalidate against trusted official criteria
    # and candidate evidence before persistence.
    validate_evaluation_draft(
        draft=draft,
        context=validation_context,
    )

    verification = getattr(validation_context, "verification", None)
    return {
        **({"verification_audit": verification} if verification else {}),
        "schema_version": 1,
        "source_matching_artifact_id": (
            source_matching_artifact_id
        ),
        "evaluation_draft": draft.model_dump(
            mode="json"
        ),
        "source_type": "AI_ACADEMIC_MATCHING",
        "requires_human_review": True,
    }
