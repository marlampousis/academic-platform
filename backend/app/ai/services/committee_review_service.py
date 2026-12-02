
from sqlalchemy.orm import Session

from app.ai.models import AIReviewEvent
from app.ai.schemas.committee_review import (
    CommitteeReviewRequest,
)


def create_committee_review_event(
    db: Session,
    *,
    artifact_id: int,
    reviewer_id: int,
    request: CommitteeReviewRequest,
) -> AIReviewEvent:
    """
    Append reviewer feedback to the AI audit trail.

    The caller must verify authorization, artifact identity,
    review status and requirement_id before invocation.

    The original AI matching report is not modified.
    """

    event = AIReviewEvent(
        artifact_id=artifact_id,
        reviewer_id=reviewer_id,
        action=request.action,
        comment=request.comment,
        before_json=None,
        after_json={
            "source": "COMMITTEE_REVIEW",
            "review_scope": request.review_scope,
            "requirement_id": request.requirement_id,
            "schema_version": 1,
        },
    )

    db.add(event)
    db.flush()
    db.refresh(event)

    return event
