
import logging
from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, status
from langchain_google_genai import ChatGoogleGenerativeAI
from sqlalchemy.orm import Session

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccessDenied,
)
from app.ai.services.submitted_candidate import SubmittedEvidenceUnavailable
from app.ai.services.evaluation_draft_review_context_service import (
    EvaluationDraftReviewContextError,
    build_evaluation_draft_review_context,
)
from app.ai.services.evaluation_draft_service import (
    AcademicEvaluationDraftService,
    EvaluationDraftGenerationError,
)
from app.ai.services.evaluation_draft_persistence_service import (
    EvaluationDraftPersistenceError,
    start_evaluation_draft_run,
    complete_evaluation_draft_run,
    fail_evaluation_draft_run,
)
from app.auth.permissions import require_roles
from app.core.config import settings
from app.core.database import get_db
from app.users.models import User

from app.ai.services.committee_matching_access_service import (
    authorize_committee_matching_access,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftNotFound,
    EvaluationDraftInvalid,
    get_saved_evaluation_draft,
)

from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
)

from app.ai.services.evaluation_draft_edit_service import (
    save_evaluation_criterion_edit,
)

from app.ai.services.evaluation_draft_edit_validation_service import (
    EvaluationDraftEditError,
    EvaluationDraftVersionConflict,
)

from app.ai.services.evaluation_draft_version_service import (
    EvaluationDraftHistoryError,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftNotFound,
    EvaluationDraftInvalid,
)

from app.ai.services.evaluation_draft_reviewed_service import (
    load_reviewed_evaluation_draft,
)

from app.ai.services.evaluation_draft_edit_history_service import (
    load_evaluation_draft_edit_history,
)

from app.ai.services.evaluation_draft_edit_eligibility_service import (
    EvaluationDraftEditLockedError,
)

from typing import Literal
from threading import Lock

from fastapi import Query
from fastapi.responses import Response

from app.ai.services.evaluation_export_service import (
    build_evaluation_export_data,
)

from app.ai.services.evaluation_docx_service import (
    generate_evaluation_docx,
    evaluation_docx_filename,
    DOCX_MIME_TYPE,
)

from app.ai.services.evaluation_pdf_service import (
    generate_evaluation_pdf,
    evaluation_pdf_filename,
    PDF_MIME_TYPE,
)

logger = logging.getLogger(__name__)

_pdf_export_lock = Lock()

router = APIRouter(
    prefix="/ai/committee/applications",
    tags=["AI Evaluation Drafts"],
)

reviewer_access = require_roles("REVIEWER")


def create_evaluation_draft_service():
    """Create the configured LangChain/Gemini service."""

    if not settings.GEMINI_MODEL or not settings.GOOGLE_API_KEY:
        raise ValueError("Gemini is not configured")

    model = ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GOOGLE_API_KEY,
        timeout=60,
        max_retries=2,
    )

    structured_model = model.with_structured_output(
        AcademicEvaluationDraft,
        method="json_schema",
    )

    return AcademicEvaluationDraftService(
        runnable=structured_model,
    )


@router.post("/{application_id}/evaluation-drafts")
def generate_evaluation_draft(
    application_id: int,
    db: Session = Depends(get_db),
    current_reviewer: User = Depends(reviewer_access),
):
    """
    Generate and persist an advisory committee evaluation.

    This endpoint does not change official scores,
    evaluation reports or application decisions.
    """

    if application_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application ID",
        )

    # 1. Authorize before reading matching artifacts,
    # candidate academic records or starting an AI run.
    try:
        context = build_evaluation_draft_review_context(
            db,
            application_id=application_id,
            reviewer_id=current_reviewer.id,
            reviewer_role="REVIEWER",
        )

    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Application unavailable",
        ) from exc

    except SubmittedEvidenceUnavailable as exc:
        raise HTTPException(409, "Submitted evidence unavailable. Manual review required.") from exc

    except EvaluationDraftReviewContextError as exc:
        raise HTTPException(
            status_code=409,
            detail="Valid academic matching report required",
        ) from exc

    # 2. Verify Gemini configuration.
    if not settings.GEMINI_MODEL or not settings.GOOGLE_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="AI evaluation service is not configured",
        )

    # 3. Start the audit run before invoking Gemini.
    try:
        run_id = start_evaluation_draft_run(
            db,
            reviewer_id=current_reviewer.id,
            model_name=settings.GEMINI_MODEL,
        )

    except EvaluationDraftPersistenceError as exc:
        logger.error(
            "Could not start evaluation audit: application_id=%s",
            application_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Could not initialize evaluation audit",
        ) from exc

    started = perf_counter()

    try:
        # 4. Generate and validate the advisory draft.
        service = create_evaluation_draft_service()

        draft = service.generate(
            context=context,
        )

        # 5. Persist using trusted backend context
        # and the selected historical matching artifact.
        artifact_id = complete_evaluation_draft_run(
            db,
            review_context=context,
            run_id=run_id,
            reviewer_id=current_reviewer.id,
            application_id=application_id,
            committee_assignment_id=(
                context.authorized.validation
                .committee_assignment_id
            ),
            draft=draft,
            validation_context=(
                context.authorized.validation
            ),
            source_matching_artifact_id=(
                context.matching_report.artifact_id
            ),
            latency_ms=int(
                (perf_counter() - started) * 1000
            ),
        )

        return {
            "artifact_id": artifact_id,
            "run_id": run_id,
            "application_id": application_id,
            "committee_assignment_id": (
                context.authorized.validation
                .committee_assignment_id
            ),
            "source_matching_artifact_id": (
                context.matching_report.artifact_id
            ),
            "status": "REVIEW_REQUIRED",
            "evaluation_draft": draft.model_dump(
                mode="json"
            ),
        }

    except Exception as exc:
        latency_ms = int(
            (perf_counter() - started) * 1000
        )

        if isinstance(exc, EvaluationDraftGenerationError):
            error_code = "EVALUATION_GENERATION_ERROR"
        elif isinstance(exc, EvaluationDraftPersistenceError):
            error_code = "EVALUATION_PERSISTENCE_ERROR"
        elif isinstance(exc, ValueError):
            error_code = "EVALUATION_INPUT_ERROR"
        else:
            error_code = "EVALUATION_PROCESSING_ERROR"

        logger.warning(
            "AI evaluation failed: application_id=%s, "
            "error_type=%s",
            application_id,
            type(exc).__name__,
        )

        # 6. Record the failure without an artifact.
        try:
            fail_evaluation_draft_run(
                db,
                run_id=run_id,
                reviewer_id=current_reviewer.id,
                error_code=error_code,
                latency_ms=latency_ms,
            )

        except EvaluationDraftPersistenceError as audit_exc:
            logger.error(
                "Could not finalize evaluation audit run %s",
                run_id,
            )
            raise HTTPException(
                status_code=500,
                detail="Could not finalize evaluation audit",
            ) from audit_exc

        if isinstance(exc, EvaluationDraftPersistenceError):
            raise HTTPException(
                status_code=500,
                detail="Could not save evaluation draft",
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="AI evaluation generation failed",
        ) from exc


@router.get(
    "/{application_id}/evaluation-drafts/{artifact_id}"
)
def read_saved_evaluation_draft(
    application_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
    current_reviewer: User = Depends(reviewer_access),
):
    """
    Read a previously generated AI evaluation draft.

    Authorizes committee application access first.
    No Gemini calls and no database writes.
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
            reviewer_id=current_reviewer.id,
            reviewer_role=current_reviewer.role.code,
            require_write=False,
        )

    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    try:
        saved = get_saved_evaluation_draft(
            db,
            artifact_id=artifact_id,
            access=access,
        )

    except EvaluationDraftNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Evaluation draft not found",
        ) from exc

    except EvaluationDraftInvalid as exc:
        logger.warning(
            "Invalid stored evaluation draft: artifact_id=%s",
            artifact_id,
        )
        raise HTTPException(
            status_code=409,
            detail="Saved evaluation draft is invalid",
        ) from exc

    return {
        "artifact_id": saved.artifact_id,
        "run_id": saved.run_id,
        "application_id": saved.application_id,
        "committee_assignment_id": (
            saved.committee_assignment_id
        ),
        "source_matching_artifact_id": (
            saved.source_matching_artifact_id
        ),
        "status": saved.status,
        "version": saved.version,
        "provider": saved.provider,
        "model_name": saved.model_name,
        "evaluation_draft": (
            saved.evaluation_draft.model_dump(mode="json")
        ),
    }


@router.post(
    "/{application_id}/evaluation-drafts/"
    "{artifact_id}/edits",
    status_code=status.HTTP_201_CREATED,
)
def submit_evaluation_criterion_edit(
    application_id: int,
    artifact_id: int,
    request: EvaluationCriterionEditRequest,
    db: Session = Depends(get_db),
    current_reviewer: User = Depends(reviewer_access),
):
    """
    Save a human correction to one AI evaluation criterion.

    The original Gemini payload remains unchanged.
    The editing service owns the database transaction.
    """

    if application_id <= 0 or artifact_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    try:
        result = save_evaluation_criterion_edit(
            db,
            application_id=application_id,
            artifact_id=artifact_id,
            reviewer_id=current_reviewer.id,
            reviewer_role=current_reviewer.role.code,
            request=request,
        )

    except CommitteeMatchingAccessDenied as exc:
        # Do not expose application existence
        # to an unauthorized committee reviewer.
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    except EvaluationDraftNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Evaluation draft not found",
        ) from exc

    except EvaluationDraftVersionConflict as exc:
        raise HTTPException(
            status_code=409,
            detail=(
                "Evaluation draft version conflict. "
                "Reload the latest reviewed draft."
            ),
        ) from exc

    except EvaluationDraftEditLockedError as exc:
        raise HTTPException(
            status_code=409,
            detail=(
                "Official evaluation report has already "
                "been submitted. AI draft editing is locked."
            ),
        ) from exc
    except (
        EvaluationDraftEditError,
        EvaluationDraftHistoryError,
        EvaluationDraftInvalid,
    ) as exc:
        logger.warning(
            "Evaluation draft edit rejected: "
            "application_id=%s, artifact_id=%s, "
            "error_type=%s",
            application_id,
            artifact_id,
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=409,
            detail="Evaluation draft cannot be edited",
        ) from exc

    except Exception as exc:
        logger.exception(
            "Unexpected evaluation edit failure: "
            "application_id=%s, artifact_id=%s",
            application_id,
            artifact_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not save evaluation correction",
        ) from exc

    return {
        "event_id": result.event_id,
        "artifact_id": result.artifact_id,
        "reviewer_id": result.reviewer_id,
        "action": "EDIT_CRITERION",
        "criterion_id": result.criterion_id,
        "previous_version": result.previous_version,
        "new_version": result.new_version,
        "reason": request.reason,
        "status": "IN_REVIEW",
    }


@router.get(
    "/{application_id}/evaluation-drafts/"
    "{artifact_id}/reviewed"
)
def read_reviewed_evaluation_draft(
    application_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
    current_reviewer: User = Depends(reviewer_access),
):
    """
    Retrieve the latest human-reviewed evaluation.

    Read-only. Does not modify the original AI artifact.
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
            reviewer_id=current_reviewer.id,
            reviewer_role=current_reviewer.role.code,
            require_write=False,
        )

    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    try:
        result = load_reviewed_evaluation_draft(
            db,
            artifact_id=artifact_id,
            access=access,
        )

    except EvaluationDraftNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Evaluation draft not found",
        ) from exc

    except (
        EvaluationDraftInvalid,
        EvaluationDraftHistoryError,
    ) as exc:
        logger.warning(
            "Invalid evaluation review history: "
            "artifact_id=%s, error_type=%s",
            artifact_id,
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=409,
            detail="Reviewed evaluation history is inconsistent",
        ) from exc

    return {
        "artifact_id": result.original.artifact_id,
        "run_id": result.original.run_id,
        "application_id": result.original.application_id,
        "source_matching_artifact_id": (
            result.original.source_matching_artifact_id
        ),
        "status": result.original.status,
        "original_version": (
            result.reviewed.original_version
        ),
        "current_version": (
            result.reviewed.current_version
        ),
        "total_edits": result.reviewed.total_edits,
        "requires_human_review": True,
        "evaluation_draft": (
            result.reviewed.draft.model_dump(mode="json")
        ),
    }


@router.get(
    "/{application_id}/evaluation-drafts/"
    "{artifact_id}/history"
)
def read_evaluation_draft_edit_history(
    application_id: int,
    artifact_id: int,
    db: Session = Depends(get_db),
    current_reviewer: User = Depends(reviewer_access),
):
    """
    Return the validated audit history of human edits.

    The caller must have committee read access.
    The original AI artifact is never modified.
    """

    if application_id <= 0 or artifact_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    # Authorize before accessing the artifact or events.
    try:
        access = authorize_committee_matching_access(
            db,
            application_id=application_id,
            reviewer_id=current_reviewer.id,
            reviewer_role=current_reviewer.role.code,
            require_write=False,
        )

    except CommitteeMatchingAccessDenied as exc:
        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    try:
        result = load_evaluation_draft_edit_history(
            db,
            artifact_id=artifact_id,
            access=access,
        )

    except EvaluationDraftNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Evaluation draft not found",
        ) from exc

    except (
        EvaluationDraftInvalid,
        EvaluationDraftHistoryError,
    ) as exc:
        logger.warning(
            "Invalid evaluation draft history: "
            "application_id=%s, artifact_id=%s, "
            "error_type=%s",
            application_id,
            artifact_id,
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=409,
            detail="Evaluation draft history is inconsistent",
        ) from exc

    return {
        "artifact_id": result.artifact_id,
        "original_version": result.original_version,
        "current_version": result.current_version,
        "total_edits": result.total_edits,
        "events": result.events,
    }

@router.get(
    "/{application_id}/evaluation-drafts/"
    "{artifact_id}/export/{export_format}",
    response_class=Response,
)
def export_evaluation_draft(
    application_id: int,
    artifact_id: int,
    export_format: Literal["docx", "pdf"],
    expected_version: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_reviewer: User = Depends(reviewer_access),
):
    """
    Export a saved AI-assisted academic evaluation.

    The report includes the validated reviewed draft,
    academic metadata, evidence references, audit
    history and AI provenance.

    No AI model calls, permanent server files or
    database modifications are required.
    """

    if application_id <= 0 or artifact_id <= 0:

        raise HTTPException(
            status_code=422,
            detail="Invalid application or artifact ID",
        )

    # 1. Authorize and reconstruct the evaluation.

    try:

        data = build_evaluation_export_data(
            db,
            application_id=application_id,
            artifact_id=artifact_id,
            reviewer_id=current_reviewer.id,
            reviewer_role=current_reviewer.role.code,
            include_metadata=True,
        )

    except CommitteeMatchingAccessDenied as exc:

        raise HTTPException(
            status_code=404,
            detail="Committee application not found",
        ) from exc

    except EvaluationDraftNotFound as exc:

        raise HTTPException(
            status_code=404,
            detail="Evaluation draft not found",
        ) from exc

    except (
        EvaluationDraftInvalid,
        EvaluationDraftHistoryError,
    ) as exc:

        logger.warning(
            "Evaluation export rejected: "
            "application_id=%s, artifact_id=%s, "
            "error_type=%s",
            application_id,
            artifact_id,
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=409,
            detail=(
                "Evaluation data or audit history "
                "is inconsistent. Reload the evaluation."
            ),
        ) from exc

    except Exception as exc:

        logger.exception(
            "Could not prepare evaluation export: "
            "application_id=%s, artifact_id=%s",
            application_id,
            artifact_id,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not prepare evaluation export",
        ) from exc

    # 2. Require complete academic metadata.

    if data.metadata is None:

        raise HTTPException(
            status_code=409,
            detail="Academic export metadata is unavailable",
        )

    # 3. Prevent exporting an unexpected version.

    if data.current_version != expected_version:

        raise HTTPException(
            status_code=409,
            detail=(
                "Evaluation draft version conflict. "
                "Reload the latest reviewed draft "
                "before exporting."
            ),
        )

    # 4. Generate the requested document in memory.

    try:

        if export_format == "docx":

            content = generate_evaluation_docx(data)

            filename = evaluation_docx_filename(data)

            media_type = DOCX_MIME_TYPE

        else:

            with _pdf_export_lock:

                content = generate_evaluation_pdf(data)

            filename = evaluation_pdf_filename(data)

            media_type = PDF_MIME_TYPE

    except Exception as exc:

        logger.exception(
            "Evaluation document generation failed: "
            "application_id=%s, artifact_id=%s, format=%s",
            application_id,
            artifact_id,
            export_format,
        )

        raise HTTPException(
            status_code=500,
            detail="Could not generate evaluation document",
        ) from exc

    # 5. Return the confidential document.

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            ),
            "Cache-Control": "no-store, private",
            "X-Content-Type-Options": "nosniff",
            "X-Evaluation-Version": str(
                data.current_version
            ),
        },
    )