
from sqlalchemy.orm import Session

from app.ai.models import AIReviewEvent


VALID_ACTIONS = {
    "AGREE",
    "DISAGREE",
    "REQUEST_CLARIFICATION",
}

VALID_SCOPES = {
    "FULL_REPORT",
    "REQUIREMENT",
}


def list_committee_review_history(
    db: Session,
    *,
    artifact_id: int,
) -> list[dict]:
    """
    Return committee feedback for one saved AI artifact.

    The caller must authorize the reviewer and verify
    the artifact's application ownership.

    Read-only: never modifies existing audit events.
    """

    if artifact_id <= 0:
        raise ValueError("Invalid artifact ID")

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

    history = []

    for event in events:
        metadata = event.after_json

        if not isinstance(metadata, dict):
            continue

        # Exclude reviews from unrelated AI workflows.
        if metadata.get("source") != "COMMITTEE_REVIEW":
            continue

        if metadata.get("schema_version") != 1:
            continue

        scope = metadata.get("review_scope")
        requirement_id = metadata.get("requirement_id")

        if event.action not in VALID_ACTIONS:
            continue

        if scope not in VALID_SCOPES:
            continue

        if scope == "FULL_REPORT" and requirement_id is not None:
            continue

        if scope == "REQUIREMENT" and (
            not isinstance(requirement_id, str)
            or not requirement_id.strip()
        ):
            continue

        history.append({
            "event_id": event.id,
            "artifact_id": event.artifact_id,
            "reviewer_id": event.reviewer_id,
            "action": event.action,
            "comment": event.comment,
            "review_scope": scope,
            "requirement_id": requirement_id,
            "created_at": event.created_at.isoformat(),
        })

    return history
