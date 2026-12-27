from app.ai.services.evaluation_provenance import build_trace

from sqlalchemy.orm import Session

from app.ai.models import AIRun, AIArtifact, utc_now
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.persistence_service import (
    create_ai_run,
)

from app.ai.services.evaluation_draft_artifact_service import (
    build_evaluation_draft_artifact_payload,
)
from app.ai.services.evaluation_draft_validation_service import (
    EvaluationDraftContext,
)

TASK_TYPE = "EVALUATION_DRAFT"


class EvaluationDraftPersistenceError(Exception):
    """AI evaluation draft audit persistence failed."""


def start_evaluation_draft_run(
    db: Session,
    *,
    reviewer_id: int,
    model_name: str,
) -> int:
    """Create a RUNNING AI audit record."""

    if reviewer_id <= 0 or not model_name.strip():
        raise ValueError("Invalid AI run metadata")

    try:
        
        run = create_ai_run(
            db,
            user_id=reviewer_id,
            task_type=TASK_TYPE,
            provider="gemini",
            model_name=model_name,
        )

        run.status = "RUNNING"
        run_id = run.id

        db.commit()

        return run_id

    except Exception as exc:
        db.rollback()
        raise EvaluationDraftPersistenceError(
            "Could not initialize evaluation draft run"
        ) from exc


def complete_evaluation_draft_run(
    db: Session,
    *,
    run_id: int,
    reviewer_id: int,
    application_id: int,
    committee_assignment_id: int,
    draft: AcademicEvaluationDraft,
    validation_context: EvaluationDraftContext,
    source_matching_artifact_id: int,
    latency_ms: int,
    review_context=None,
) -> int:
    """
    Atomically save the generated artifact
    and complete the successful AI run.

    The caller must have already validated the draft
    against a trusted, authorized evaluation context.
    """

    if (
        run_id <= 0
        or reviewer_id <= 0
        or application_id <= 0
        or committee_assignment_id <= 0
        or latency_ms < 0
    ):
        raise ValueError("Invalid evaluation audit metadata")

    if (
        draft.application_id != application_id
        or draft.committee_assignment_id
        != committee_assignment_id
        or not draft.requires_human_review
    ):
        raise ValueError("Evaluation draft identity mismatch")

    try:
        run = db.get(AIRun, run_id)

        if (
            run is None
            or run.user_id != reviewer_id
            or run.task_type != TASK_TYPE
            or run.status != "RUNNING"
        ):
            raise EvaluationDraftPersistenceError(
                "Evaluation draft run is not writable"
            )

        payload = build_evaluation_draft_artifact_payload(
                    draft=draft,
                    validation_context=validation_context,
                    source_matching_artifact_id=(
                        source_matching_artifact_id
                    ),
                )

        if review_context is not None:
            if (review_context.authorized.reviewer_id != reviewer_id
                    or review_context.authorized.validation != validation_context):
                raise ValueError("Assessment context mismatch")
            payload["evaluation_provenance"] = build_trace(
                run=run, report=review_context.matching_report, application_id=application_id,
                source_id=source_matching_artifact_id, history=review_context.review_history,
            ).model_dump(mode="json")

        artifact = AIArtifact(
            run_id=run_id,
            owner_user_id=reviewer_id,
            application_id=application_id,
            committee_assignment_id=committee_assignment_id,
            artifact_type=TASK_TYPE,
            status="REVIEW_REQUIRED",
            version=1,
            payload_json=payload
        )

        db.add(artifact)
        db.flush()

        artifact_id = artifact.id

        run.status = "SUCCEEDED"
        run.latency_ms = latency_ms
        run.error_code = None
        run.completed_at = utc_now()

        db.commit()

        return artifact_id

    except Exception as exc:
        db.rollback()

        if isinstance(
            exc,
            EvaluationDraftPersistenceError,
        ):
            raise

        raise EvaluationDraftPersistenceError(
            "Could not save evaluation draft artifact"
        ) from exc


def fail_evaluation_draft_run(
    db: Session,
    *,
    run_id: int,
    reviewer_id: int,
    error_code: str,
    latency_ms: int,
) -> None:
    """Mark a failed AI run without saving an artifact."""

    if (
        run_id <= 0
        or reviewer_id <= 0
        or not error_code
        or len(error_code) > 100
        or latency_ms < 0
    ):
        raise ValueError("Invalid AI failure metadata")

    try:
        run = db.get(AIRun, run_id)

        if (
            run is None
            or run.user_id != reviewer_id
            or run.task_type != TASK_TYPE
            or run.status != "RUNNING"
        ):
            raise EvaluationDraftPersistenceError(
                "Evaluation draft run cannot be marked failed"
            )

        run.status = "FAILED"
        run.error_code = error_code
        run.latency_ms = latency_ms
        run.completed_at = utc_now()

        db.commit()

    except Exception as exc:
        db.rollback()

        if isinstance(
            exc,
            EvaluationDraftPersistenceError,
        ):
            raise

        raise EvaluationDraftPersistenceError(
            "Could not record evaluation generation failure"
        ) from exc
