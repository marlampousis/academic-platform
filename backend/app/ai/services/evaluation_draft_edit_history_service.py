
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.models import AIReviewEvent

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccess,
)
from app.ai.services.evaluation_draft_retrieval_service import (
    get_saved_evaluation_draft,
)
from app.ai.services.evaluation_draft_version_service import (
    EDIT_ACTION,
    EDIT_SOURCE,
    reconstruct_reviewed_evaluation_draft,
)


@dataclass(frozen=True)
class EvaluationDraftEditHistory:
    artifact_id: int
    original_version: int
    current_version: int
    total_edits: int
    events: list[dict]


def load_evaluation_draft_edit_history(
    db: Session,
    *,
    artifact_id: int,
    access: CommitteeMatchingAccess,
) -> EvaluationDraftEditHistory:
    """
    Return a validated, chronological audit trail.

    The caller must authorize committee read access.
    The original AI artifact is never modified.
    """

    # Validate artifact ownership, status and provenance.
    saved = get_saved_evaluation_draft(
        db,
        artifact_id=artifact_id,
        access=access,
    )

    records = (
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

    # Validate the complete revision sequence before
    # exposing a potentially inconsistent history.
    reviewed = reconstruct_reviewed_evaluation_draft(
        original_draft=saved.evaluation_draft,
        events=records,
        artifact_version=saved.version,
    )

    history = []

    for event in records:
        metadata = event.after_json

        # Ignore unrelated S05 committee feedback.
        if (
            event.action != EDIT_ACTION
            or not isinstance(metadata, dict)
            or metadata.get("source") != EDIT_SOURCE
        ):
            continue

        history.append({
            "event_id": event.id,
            "artifact_id": event.artifact_id,
            "reviewer_id": event.reviewer_id,
            "action": event.action,
            "criterion_id": metadata["criterion_id"],
            "previous_version": metadata[
                "previous_version"
            ],
            "new_version": metadata["new_version"],
            "reason": event.comment,
            "before_json": event.before_json,
            "after_json": metadata["criterion"],
            "created_at": event.created_at.isoformat(),
        })

    return EvaluationDraftEditHistory(
        artifact_id=artifact_id,
        original_version=reviewed.original_version,
        current_version=reviewed.current_version,
        total_edits=reviewed.total_edits,
        events=history,
    )
