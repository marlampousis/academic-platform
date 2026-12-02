
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.applications.models import Application
from app.committee_applications.service import (
    get_assignment_by_application,
)
from app.committee_members.service import (
    get_committee_member_by_user,
)
from app.evaluation_committees.models import (
    EvaluationCommittee,
)


class CommitteeMatchingAccessDenied(Exception):
    """Reviewer cannot access this application's AI assessment."""


@dataclass(frozen=True)
class CommitteeMatchingAccess:
    committee_id: int
    application_id: int
    reviewer_id: int
    assignment_id: int
    candidate_user_id: int
    assignment_status: str
    committee_status: str


def authorize_committee_matching_access(
    db: Session,
    *,
    application_id: int,
    reviewer_id: int,
    reviewer_role: str,
    require_write: bool = False,
) -> CommitteeMatchingAccess:
    """
    Authorize committee access to a saved AI assessment.

    READ:
        ACTIVE committee with ASSIGNED or IN_EVALUATION assignment.
        ACTIVE or COMPLETED committee with COMPLETED assignment.

    WRITE:
        ACTIVE committee with IN_EVALUATION assignment only.

    The function does not modify database records.
    """

    if application_id <= 0 or reviewer_id <= 0:
        raise CommitteeMatchingAccessDenied()

    if reviewer_role != "REVIEWER":
        raise CommitteeMatchingAccessDenied()

    assignment = get_assignment_by_application(
        db,
        application_id,
    )

    if assignment is None:
        raise CommitteeMatchingAccessDenied()

    committee = db.get(
        EvaluationCommittee,
        assignment.committee_id,
    )

    if committee is None:
        raise CommitteeMatchingAccessDenied()

    assignment_status = assignment.status
    committee_status = committee.status

    if require_write:
        if (
            assignment_status != "IN_EVALUATION"
            or committee_status != "ACTIVE"
        ):
            raise CommitteeMatchingAccessDenied()

    else:
        active_read = (
            committee_status == "ACTIVE"
            and assignment_status in {
                "ASSIGNED",
                "IN_EVALUATION",
            }
        )

        historical_read = (
            committee_status in {
                "ACTIVE",
                "COMPLETED",
            }
            and assignment_status == "COMPLETED"
        )

        if not (active_read or historical_read):
            raise CommitteeMatchingAccessDenied()

    membership = get_committee_member_by_user(
        db,
        committee_id=committee.id,
        user_id=reviewer_id,
    )

    if membership is None or not membership.is_active:
        raise CommitteeMatchingAccessDenied()

    if membership.role_in_committee not in {
        "CHAIR",
        "MEMBER",
    }:
        raise CommitteeMatchingAccessDenied()

    application = db.get(
        Application,
        application_id,
    )

    if application is None:
        raise CommitteeMatchingAccessDenied()

    if application.position_id != committee.position_id:
        raise CommitteeMatchingAccessDenied()

    return CommitteeMatchingAccess(
        committee_id=committee.id,
        application_id=application_id,
        reviewer_id=reviewer_id,
        assignment_id=assignment.id,
        candidate_user_id=application.user_id,
        assignment_status=assignment_status,
        committee_status=committee_status,
    )
