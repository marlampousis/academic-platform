from app.ai.services.evaluation_provenance import EvaluationProvenance, verify_trace
from app.ai.services.committee_review_history_service import list_committee_review_history

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai.models import AIArtifact, AIRun
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccess,
)

from app.ai.services.matching_retrieval_service import (
    MatchingArtifactNotFound,
    MatchingArtifactInvalid,
    get_saved_matching_report,
)

class EvaluationDraftNotFound(Exception):
    """Saved evaluation draft not found or inaccessible."""


class EvaluationDraftInvalid(Exception):
    """Saved evaluation draft failed integrity checks."""


@dataclass(frozen=True)
class SavedEvaluationDraft:
    artifact_id: int
    run_id: int
    application_id: int
    committee_assignment_id: int
    source_matching_artifact_id: int
    status: str
    version: int
    provider: str
    model_name: str
    evaluation_draft: AcademicEvaluationDraft
    provenance: EvaluationProvenance | None = None


def get_saved_evaluation_draft(
    db: Session,
    *,
    artifact_id: int,
    access: CommitteeMatchingAccess,
) -> SavedEvaluationDraft:
    """
    Retrieve a saved AI evaluation draft using previously
    verified committee read authorization.

    This service does not call Gemini or modify records.
    """

    if artifact_id <= 0:
        raise EvaluationDraftNotFound()

    artifact = db.get(AIArtifact, artifact_id)

    if (
        artifact is None
        or artifact.artifact_type != "EVALUATION_DRAFT"
        or artifact.application_id != access.application_id
        or artifact.committee_assignment_id
        != access.assignment_id
    ):
        raise EvaluationDraftNotFound()

    run = db.get(AIRun, artifact.run_id)

    if (
        run is None
        or run.status != "SUCCEEDED"
        or run.task_type != "EVALUATION_DRAFT"
        or run.user_id != artifact.owner_user_id
    ):
        raise EvaluationDraftInvalid(
            "AI evaluation audit is inconsistent"
        )

    if artifact.status not in {
        "REVIEW_REQUIRED",
        "IN_REVIEW",
        "APPROVED",
        "REJECTED",
    }:
        raise EvaluationDraftInvalid(
            "Invalid evaluation artifact status"
        )

    payload = artifact.payload_json

    if not isinstance(payload, dict):
        raise EvaluationDraftInvalid(
            "Invalid evaluation payload"
        )

    if payload.get("schema_version") != 1:
        raise EvaluationDraftInvalid(
            "Unsupported evaluation schema version"
        )

    source_id = payload.get(
        "source_matching_artifact_id"
    )

    if (
        type(source_id) is not int
        or source_id <= 0
        or payload.get("source_type")
        != "AI_ACADEMIC_MATCHING"
        or payload.get("requires_human_review")
        is not True
    ):
        raise EvaluationDraftInvalid(
            "Invalid evaluation provenance"
        )

    try:
        draft = AcademicEvaluationDraft.model_validate(
            payload["evaluation_draft"]
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise EvaluationDraftInvalid(
            "Stored evaluation draft is invalid"
        ) from exc

    if (
        draft.application_id != access.application_id
        or draft.committee_id != access.committee_id
        or draft.committee_assignment_id
        != access.assignment_id
        or not draft.requires_human_review
    ):
        raise EvaluationDraftInvalid(
            "Stored evaluation identity mismatch"
        )

    # Verify that the historical S04 matching artifact
    # actually belongs to the same candidate/application.
    try:
        matching_report = get_saved_matching_report(
            db,
            artifact_id=source_id,
            owner_user_id=access.candidate_user_id,
        )

    except (
        MatchingArtifactNotFound,
        MatchingArtifactInvalid,
    ) as exc:
        raise EvaluationDraftInvalid(
            "Source academic matching artifact is unavailable"
        ) from exc

    if (
        matching_report.artifact_id != source_id
        or matching_report.matching_draft.application_id
        != access.application_id
    ):
        raise EvaluationDraftInvalid(
            "Source matching artifact identity mismatch"
        )

    provenance = None
    if "evaluation_provenance" in payload:
        try:
            provenance = verify_trace(
                payload["evaluation_provenance"], run=run, report=matching_report,
                application_id=access.application_id, source_id=source_id,
                history=list_committee_review_history(db, artifact_id=source_id),
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise EvaluationDraftInvalid("Invalid assessment provenance") from exc

    return SavedEvaluationDraft(
        artifact_id=artifact.id,
        run_id=run.id,
        application_id=artifact.application_id,
        committee_assignment_id=(
            artifact.committee_assignment_id
        ),
        source_matching_artifact_id=source_id,
        status=artifact.status,
        version=artifact.version,
        provider=run.provider,
        model_name=run.model_name,
        evaluation_draft=draft,
        provenance=provenance,
    )
