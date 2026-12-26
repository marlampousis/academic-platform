
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.services.assessment_evidence_loader import load_assessment_evidence

from app.ai.services.application_matching_context_service import (
    ApplicationMatchingContext,
    get_application_matching_context,
)
from app.ai.services.committee_matching_access_service import (
    authorize_committee_matching_access,
)
from app.ai.services.evaluation_draft_criteria_service import (
    load_active_evaluation_criteria,
)
from app.ai.services.evaluation_draft_evidence_service import (
    load_allowed_evidence_references,
)
from app.ai.services.evaluation_draft_validation_service import (
    EvaluationDraftContext,
)


class EvaluationDraftContextError(ValueError):
    """The authorized evaluation context is inconsistent."""


@dataclass(frozen=True)
class AuthorizedEvaluationDraftContext:
    reviewer_id: int
    application: ApplicationMatchingContext
    validation: EvaluationDraftContext


def build_authorized_evaluation_draft_context(
    db: Session,
    *,
    application_id: int,
    reviewer_id: int,
    reviewer_role: str,
) -> AuthorizedEvaluationDraftContext:
    """
    Build trusted context for AI evaluation drafting.

    The caller must pass the reviewer ID and role obtained
    from authenticated FastAPI dependencies, never from
    user-submitted request data.

    This operation is read-only.
    """

    if application_id <= 0 or reviewer_id <= 0:
        raise EvaluationDraftContextError(
            "Invalid application or reviewer ID"
        )

    # 1. Authorization must happen before loading
    #    candidate academic records.
    access = authorize_committee_matching_access(
        db,
        application_id=application_id,
        reviewer_id=reviewer_id,
        reviewer_role=reviewer_role,
        require_write=True,
    )

    # 2. Load the application, candidate and position.
    application_context = get_application_matching_context(
        db,
        application_id=application_id,
    )

    if (
        application_context.application_id != access.application_id
        or application_context.user_id != access.candidate_user_id
        or application_context.candidate.user_id
        != access.candidate_user_id
    ):
        raise EvaluationDraftContextError(
            "Candidate or application identity mismatch"
        )

    # 3. Load official active evaluation criteria.
    criteria = load_active_evaluation_criteria(
        db,
        committee_id=access.committee_id,
    )

    # 4. Build the authorized evidence reference set.
    evidence = load_allowed_evidence_references(
        application_context.candidate,
        expected_user_id=access.candidate_user_id,
        expected_profile_id=(
            application_context.candidate.profile_id
        ),
    )

    # 5. Construct the exact validation context.
    validation_context = EvaluationDraftContext(
        application_id=access.application_id,
        committee_id=access.committee_id,
        committee_assignment_id=access.assignment_id,
        active_criteria=criteria,
        allowed_evidence=evidence,
        verification=load_assessment_evidence(db, access=access, allowed=evidence),
    )

    return AuthorizedEvaluationDraftContext(
        reviewer_id=access.reviewer_id,
        application=application_context,
        validation=validation_context,
    )
