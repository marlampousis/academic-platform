
from sqlalchemy.orm import Session

from app.evaluation_reports.models import EvaluationReport


class EvaluationDraftEditLockedError(ValueError):
    """Human editing is locked after official submission."""


def ensure_evaluation_draft_edit_allowed(
    db: Session,
    *,
    committee_assignment_id: int,
    reviewer_id: int,
) -> None:
    """
    Reject edits after this reviewer has submitted
    their official evaluation report.

    This function does not commit or change records.

    IMPORTANT:
    The caller must hold the shared assignment lock
    used by the report-submission workflow.
    """

    if committee_assignment_id <= 0:
        raise ValueError("Invalid committee assignment ID")

    if reviewer_id <= 0:
        raise ValueError("Invalid reviewer ID")

    submitted_report = (
        db.query(EvaluationReport.id)
        .filter(
            EvaluationReport.committee_application_id
            == committee_assignment_id,
            EvaluationReport.reviewer_id == reviewer_id,
            EvaluationReport.status == "SUBMITTED",
        )
        .first()
    )

    if submitted_report is not None:
        raise EvaluationDraftEditLockedError(
            "Official evaluation report has already "
            "been submitted. AI draft editing is locked."
        )
