
from sqlalchemy.orm import Session

from app.committee_applications.models import (
    CommitteeApplication,
)


class EvaluationAssignmentLockError(ValueError):
    """The evaluation assignment could not be locked."""


def lock_evaluation_assignment(
    db: Session,
    *,
    assignment_id: int,
) -> CommitteeApplication:
    """
    Acquire an exclusive PostgreSQL row lock.

    AI draft editing and official report submission
    must use this same lock before validating the
    report-submission state.

    The caller owns the transaction and must commit
    or roll back to release the lock.
    """

    if type(assignment_id) is not int or assignment_id <= 0:
        raise EvaluationAssignmentLockError(
            "Invalid committee assignment ID"
        )

    assignment = (
        db.query(CommitteeApplication)
        .filter(
            CommitteeApplication.id == assignment_id
        )
        .with_for_update()
        .one_or_none()
    )

    if assignment is None:
        raise EvaluationAssignmentLockError(
            "Committee assignment not found"
        )

    return assignment
