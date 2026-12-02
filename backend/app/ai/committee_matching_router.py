
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccessDenied,
    authorize_committee_matching_access,
)
from app.ai.services.matching_list_service import (
    list_saved_matching_reports,
)
from app.auth.permissions import require_roles
from app.core.database import get_db
from app.users.models import User

from app.ai.services.matching_retrieval_service import (
    MatchingArtifactNotFound,
    MatchingArtifactInvalid,
    get_saved_matching_report,
)

from app.ai.services.matching_evidence_service import (
    get_matching_evidence_details,
)

from fastapi import status

from app.ai.schemas.committee_review import (
    CommitteeReviewRequest,
    CommitteeReviewResponse,
)

from app.ai.services.committee_review_service import (
    create_committee_review_event,
)

from app.ai.services.committee_review_validation_service import (
    InvalidCommitteeReviewRequirement,
    validate_committee_review_requirement,
)

from app.ai.services.committee_review_history_service import (
    list_committee_review_history,
)

import logging

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ai/committee",
    tags=["AI Committee Review"],
)

reviewer_access = require_roles("REVIEWER")


@router.get(
    "/applications/{application_id}/matching-reports"
)
def list_committee_matching_reports(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(reviewer_access),
):
    """
    Return saved academic matching report metadata
    for an authorized committee reviewer.

    Read-only: no Gemini calls or database writes.
    """

    if application_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application ID",
        )

    try:
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=current_user.id,
            reviewer_role=current_user.role.code,
        )
    except CommitteeMatchingAccessDenied as exc:
        # Use 404 to avoid exposing whether a candidate's
        # application exists to an unauthorized reviewer.
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    return list_saved_matching_reports(
        db,
        application_id=access.application_id,
        owner_user_id=access.candidate_user_id,
    )


@router.get(
    "/applications/{application_id}/matching-reports/{artifact_id}"
)
def read_committee_matching_report(
    application_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(reviewer_access),
):
    """
    Return a saved academic matching report to an authorized
    committee reviewer.

    Authorizes the application before reading the artifact.
    Read-only: never calls Gemini or modifies the database.
    """

    if application_id <= 0 or artifact_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    try:
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=current_user.id,
            reviewer_role=current_user.role.code,
        )
    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    try:
        report = get_saved_matching_report(
            db,
            artifact_id=artifact_id,
            owner_user_id=access.candidate_user_id,
        )
    except MatchingArtifactNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        ) from exc
    except MatchingArtifactInvalid as exc:
        raise HTTPException(
            status_code=409,
            detail="Saved matching report is invalid",
        ) from exc

    # A reviewer may be authorized for application A
    # without having access to application B.
    if report.matching_draft.application_id != access.application_id:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        )

    return {
        "artifact_id": report.artifact_id,
        "run_id": report.run_id,
        "status": report.status,
        "position_requirements": (
            report.requirements.model_dump(mode="json")
        ),
        "matching_draft": (
            report.matching_draft.model_dump(mode="json")
        ),
        "requires_human_review": True,
    }


@router.get(
    "/applications/{application_id}/"
    "matching-reports/{artifact_id}/evidence"
)
def read_committee_matching_evidence(
    application_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(reviewer_access),
):
    """
    Return current academic records cited by a saved AI report.

    Requires reviewer authorization for the application.
    Does not call Gemini or modify the database.
    """

    if application_id <= 0 or artifact_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    # Authorize application access before loading evidence.
    try:
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=current_user.id,
            reviewer_role=current_user.role.code,
        )
    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    # Retrieve only evidence belonging to the candidate
    # associated with the authorized application.
    try:
        evidence = get_matching_evidence_details(
            db,
            artifact_id=artifact_id,
            owner_user_id=access.candidate_user_id,
        )
    except MatchingArtifactNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        ) from exc
    except MatchingArtifactInvalid as exc:
        raise HTTPException(
            status_code=409,
            detail="Matching evidence is unavailable or inconsistent",
        ) from exc

    # Prevent access to another application belonging
    # to the same candidate.
    if (
        evidence.get("artifact_id") != artifact_id
        or evidence.get("application_id")
        != access.application_id
    ):
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        )

    return evidence


@router.post(
    "/applications/{application_id}/"
    "matching-reports/{artifact_id}/reviews",
    response_model=CommitteeReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_committee_matching_review(
    application_id: int,
    artifact_id: int,
    request: CommitteeReviewRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(reviewer_access),
):
    """
    Append a human review event to a saved AI assessment.

    The AI assessment remains unchanged.
    """

    if application_id <= 0 or artifact_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    try:
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=current_user.id,
            reviewer_role=current_user.role.code,
            require_write=True,
        )
    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    try:
        report = get_saved_matching_report(
            db,
            artifact_id=artifact_id,
            owner_user_id=access.candidate_user_id,
        )
    except MatchingArtifactNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        ) from exc
    except MatchingArtifactInvalid as exc:
        raise HTTPException(
            status_code=409,
            detail="Saved matching report is invalid",
        ) from exc

    if report.matching_draft.application_id != access.application_id:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        )

    if report.status not in {"REVIEW_REQUIRED", "IN_REVIEW"}:
        raise HTTPException(
            status_code=409,
            detail="Matching report is not open for review",
        )

    try:
        validate_committee_review_requirement(
            report=report,
            request=request,
        )
    except InvalidCommitteeReviewRequirement as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    try:
        event = create_committee_review_event(
            db,
            artifact_id=report.artifact_id,
            reviewer_id=current_user.id,
            request=request,
        )

        result = CommitteeReviewResponse(
            event_id=event.id,
            artifact_id=event.artifact_id,
            reviewer_id=event.reviewer_id,
            action=event.action,
            comment=event.comment,
            review_scope=request.review_scope,
            requirement_id=request.requirement_id,
            created_at=event.created_at.isoformat(),
        )

        db.commit()
        return result

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Committee review persistence failed: "
            "application_id=%s, artifact_id=%s, reviewer_id=%s",
            application_id,
            artifact_id,
            current_user.id,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not save committee review",
        ) from exc

@router.get(
    "/applications/{application_id}/"
    "matching-reports/{artifact_id}/reviews",
    response_model=list[CommitteeReviewResponse],
)
def read_committee_matching_review_history(
    application_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(reviewer_access),
):
    """
    Retrieve the human review audit history for an
    authorized committee application and AI artifact.

    This endpoint does not modify any database records.
    """

    if application_id <= 0 or artifact_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    try:
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=current_user.id,
            reviewer_role=current_user.role.code,
        )
    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    try:
        report = get_saved_matching_report(
            db,
            artifact_id=artifact_id,
            owner_user_id=access.candidate_user_id,
        )
    except MatchingArtifactNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        ) from exc
    except MatchingArtifactInvalid as exc:
        raise HTTPException(
            status_code=409,
            detail="Saved matching report is invalid",
        ) from exc

    if report.matching_draft.application_id != access.application_id:
        raise HTTPException(
            status_code=404,
            detail="Matching report not found",
        )

    try:
        return list_committee_review_history(
            db,
            artifact_id=report.artifact_id,
        )

    except Exception as exc:
        logger.exception(
            "Could not retrieve committee review history: "
            "artifact_id=%s, reviewer_id=%s",
            artifact_id,
            current_user.id,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not retrieve committee review history",
        ) from exc