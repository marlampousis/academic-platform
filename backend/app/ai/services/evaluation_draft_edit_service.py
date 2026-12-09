
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.models import AIArtifact, AIReviewEvent
from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
)
from app.ai.services.committee_matching_access_service import (
    authorize_committee_matching_access,
)
from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftNotFound,
    get_saved_evaluation_draft,
)
from app.ai.services.evaluation_draft_edit_validation_service import (
    prepare_evaluation_criterion_edit,
)
from app.ai.services.evaluation_draft_version_service import (
    EDIT_ACTION,
    EDIT_SOURCE,
    reconstruct_reviewed_evaluation_draft,
)
from app.ai.services.evaluation_assignment_lock_service import (
    lock_evaluation_assignment,
)

from app.ai.services.evaluation_draft_edit_eligibility_service import (
    ensure_evaluation_draft_edit_allowed,
)

@dataclass(frozen=True)
class SavedCriterionEdit:
    event_id: int
    artifact_id: int
    reviewer_id: int
    criterion_id: int
    previous_version: int
    new_version: int


def save_evaluation_criterion_edit(
    db: Session,
    *,
    application_id: int,
    artifact_id: int,
    reviewer_id: int,
    reviewer_role: str,
    request: EvaluationCriterionEditRequest,
) -> SavedCriterionEdit:
    """
    Save a human correction to one evaluation criterion.

    The original Gemini payload remains unchanged.

    The caller must not perform an additional commit.
    This function owns the transaction.
    """

    try:
        # 1. Authorize before exposing or editing the artifact.
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=reviewer_id,
            reviewer_role=reviewer_role,
            require_write=True,
        )

        # Lock the shared committee assignment first.
        # Official report submission must acquire
        # this same lock before changing report status.
        locked_assignment = lock_evaluation_assignment(
            db,
            assignment_id=access.assignment_id,
        )

        # Recheck the assignment under the lock.
        if (
            locked_assignment.id != access.assignment_id
            or locked_assignment.application_id != application_id
            or locked_assignment.committee_id != access.committee_id
            or locked_assignment.status != "IN_EVALUATION"
        ):
            raise ValueError(
                "Committee assignment is not editable"
            )

        # The reviewer cannot change an AI evaluation
        # after submitting the official report.
        ensure_evaluation_draft_edit_allowed(
            db,
            committee_assignment_id=access.assignment_id,
            reviewer_id=reviewer_id,
        )

        # 2. Lock the artifact before reading its version.
        # PostgreSQL holds this lock until commit/rollback.
        artifact = (
            db.query(AIArtifact)
            .filter(AIArtifact.id == artifact_id)
            .with_for_update()
            .one_or_none()
        )

        if artifact is None:
            raise EvaluationDraftNotFound()

        # 3. Validate saved artifact and its source
        # using the existing trusted retrieval service.
        saved = get_saved_evaluation_draft(
            db,
            artifact_id=artifact_id,
            access=access,
        )

        if artifact.status not in {
            "REVIEW_REQUIRED",
            "IN_REVIEW",
        }:
            raise ValueError(
                "Evaluation artifact is not editable"
            )

        # 4. Load previously committed S06 edit events.
        # Ordering is deterministic.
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

        # 5. Reconstruct current reviewed content.
        reviewed = reconstruct_reviewed_evaluation_draft(
            original_draft=saved.evaluation_draft,
            events=events,
            artifact_version=artifact.version,
        )

        # 6. Reject stale or invalid corrections.
        prepared = prepare_evaluation_criterion_edit(
            draft=reviewed.draft,
            request=request,
            current_version=reviewed.current_version,
        )

        # 7. Append a human-edit event.
        event = AIReviewEvent(
            artifact_id=artifact_id,
            reviewer_id=reviewer_id,
            action=EDIT_ACTION,
            comment=request.reason,
            before_json=prepared.before_json,
            after_json={
                "source": EDIT_SOURCE,
                "schema_version": 1,
                "criterion_id": prepared.criterion_id,
                "previous_version": (
                    prepared.previous_version
                ),
                "new_version": prepared.new_version,
                "criterion": prepared.after_json,
            },
        )

        db.add(event)

        # 8. Advance review version without modifying
        # the original AI-generated payload.
        artifact.version = prepared.new_version
        artifact.status = "IN_REVIEW"

        db.flush()

        result = SavedCriterionEdit(
            event_id=event.id,
            artifact_id=artifact_id,
            reviewer_id=reviewer_id,
            criterion_id=prepared.criterion_id,
            previous_version=prepared.previous_version,
            new_version=prepared.new_version,
        )

        # Commit the event and version update together.
        db.commit()

        return result

    except Exception:
        db.rollback()
        raise
