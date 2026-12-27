 
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.services.evaluation_draft_context_service import (
    AuthorizedEvaluationDraftContext,
    build_authorized_evaluation_draft_context,
)
from app.ai.services.matching_list_service import (
    list_saved_matching_reports,
)
from app.ai.services.matching_retrieval_service import (
    MatchingArtifactInvalid,
    MatchingArtifactNotFound,
    SavedMatchingReport,
    get_saved_matching_report,
)
from app.ai.services.committee_review_history_service import (
    list_committee_review_history,
)


class EvaluationDraftReviewContextError(ValueError):
    """Matching assessment is missing or inconsistent."""


@dataclass(frozen=True)
class EvaluationDraftReviewContext:
    authorized: AuthorizedEvaluationDraftContext
    matching_report: SavedMatchingReport
    review_history: tuple[dict, ...]


def build_evaluation_draft_review_context(
    db: Session,
    *,
    application_id: int,
    reviewer_id: int,
    reviewer_role: str,
) -> EvaluationDraftReviewContext:
    """
    Build the authorized matching-and-feedback context.

    Security:
    - Authorize the reviewer before reading AI artifacts.
    - Retrieve matching artifacts using the candidate owner.
    - Reject mismatched application, profile or position IDs.
    - Keep historical AI findings separate from human reviews.

    This operation is read-only.
    """

    # Step 1: Full reviewer and candidate authorization.
    authorized = build_authorized_evaluation_draft_context(
        db,
        application_id=application_id,
        reviewer_id=reviewer_id,
        reviewer_role=reviewer_role,
    )

    actual_application_id = (
        authorized.validation.application_id
    )
    candidate_user_id = authorized.application.user_id

    # Step 2: List only the candidate's matching artifacts.
    saved_reports = list_saved_matching_reports(
        db,
        application_id=actual_application_id,
        owner_user_id=candidate_user_id,
    )

    # Step 3: Choose the newest valid matching report.
    selected_report = None

    for item in saved_reports:
        if item.get("application_id") != actual_application_id:
            continue

        try:
            report = get_saved_matching_report(
                db,
                artifact_id=item["artifact_id"],
                owner_user_id=candidate_user_id,
            )
        except (
            MatchingArtifactInvalid,
            MatchingArtifactNotFound,
        ):
            continue

        citations = getattr(report, "citations", None)
        if citations is not None and citations.source == "DRAFT_AT_MATCH":
            continue

        draft = report.matching_draft

        if (
            draft.application_id != actual_application_id
            or draft.profile_id
            != authorized.application.candidate.profile_id
            or draft.position_id
            != authorized.application.position.position_id
            or report.requirements.position_id
            != authorized.application.position.position_id
        ):
            continue

        selected_report = report
        break

    if selected_report is None:
        raise EvaluationDraftReviewContextError(
            "No valid saved matching report for this application"
        )

    # Step 4: Load feedback only for the selected artifact.
    history = list_committee_review_history(
        db,
        artifact_id=selected_report.artifact_id,
    )

    return EvaluationDraftReviewContext(
        authorized=authorized,
        matching_report=selected_report,
        review_history=tuple(history),
    )
