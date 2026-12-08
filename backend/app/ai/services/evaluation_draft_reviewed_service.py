
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.models import AIReviewEvent

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccess,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    SavedEvaluationDraft,
    get_saved_evaluation_draft,
)

from app.ai.services.evaluation_draft_version_service import (
    ReviewedEvaluationDraft,
    reconstruct_reviewed_evaluation_draft,
)


@dataclass(frozen=True)
class SavedReviewedEvaluation:
    original: SavedEvaluationDraft
    reviewed: ReviewedEvaluationDraft


def load_reviewed_evaluation_draft(
    db: Session,
    *,
    artifact_id: int,
    access: CommitteeMatchingAccess,
) -> SavedReviewedEvaluation:
    """
    Return the original AI draft plus applied human edits.

    The caller must authorize committee read access.
    The original Gemini payload is never modified.
    """

    saved = get_saved_evaluation_draft(
        db,
        artifact_id=artifact_id,
        access=access,
    )

    events = (
        db.query(AIReviewEvent)
        .filter(
            AIReviewEvent.artifact_id == artifact_id
        )
        .order_by(
            AIReviewEvent.created_at.asc(),
            AIReviewEvent.id.asc(),
        )
        .all()
    )

    reviewed = reconstruct_reviewed_evaluation_draft(
        original_draft=saved.evaluation_draft,
        events=events,
        artifact_version=saved.version,
    )

    return SavedReviewedEvaluation(
        original=saved,
        reviewed=reviewed,
    )
