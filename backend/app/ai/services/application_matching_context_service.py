
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.profiles.models import AcademicProfile
from app.applications.models import Application, SubmissionSnapshot
from app.ai.services.submitted_candidate import submitted_candidate, SubmittedEvidenceUnavailable
from app.ai.schemas.candidate_context import CandidateAcademicContext
from app.ai.services.candidate_context_service import (
    get_candidate_academic_context,
)
from app.ai.services.position_context_service import (
    PositionContext,
    get_position_context,
)


class MatchingApplicationNotFound(Exception):
    """Application does not exist."""


class MatchingContextError(Exception):
    """Application has inconsistent relationships."""


@dataclass(frozen=True)
class ApplicationMatchingContext:
    application_id: int
    user_id: int
    application_status: str
    position: PositionContext
    candidate: CandidateAcademicContext
    submitted_on: date | None = None


def get_application_matching_context(
    db: Session,
    *,
    application_id: int,
    approved_position: PositionContext | None = None,
) -> ApplicationMatchingContext:

    if application_id <= 0:
        raise ValueError("Application ID must be positive")

    application = db.get(Application, application_id)

    if application is None:
        raise MatchingApplicationNotFound(
            "Application not found"
        )

    if application.status == "DRAFT" and getattr(application, "submitted_at", None) is None:
        candidate = get_candidate_academic_context(
            db, profile_id=application.profile_id, expected_user_id=application.user_id,
        )
    else:
        owner = db.query(AcademicProfile.user_id).filter(AcademicProfile.id == application.profile_id).scalar()
        if owner != application.user_id:
            raise SubmittedEvidenceUnavailable()
        snapshot = db.get(SubmissionSnapshot, application_id)
        if snapshot is None:
            raise SubmittedEvidenceUnavailable()
        candidate = submitted_candidate(application, snapshot.evidence)

    position = approved_position or get_position_context(
        db,
        position_id=application.position_id,
    )

    if (
        candidate.profile_id != application.profile_id
        or candidate.user_id != application.user_id
        or position.position_id != application.position_id
    ):
        raise MatchingContextError(
            "Application relationships are inconsistent"
        )

    submitted = getattr(application, 'submitted_at', None)
    return ApplicationMatchingContext(
        application_id=application.id,
        user_id=application.user_id,
        application_status=application.status,
        position=position,
        candidate=candidate,
        submitted_on=submitted.date() if isinstance(submitted, datetime) else None,
    )
