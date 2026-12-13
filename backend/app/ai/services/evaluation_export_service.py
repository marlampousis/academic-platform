
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.ai.models import AIReviewEvent

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)

from app.ai.services.committee_matching_access_service import (
    authorize_committee_matching_access,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    get_saved_evaluation_draft,
)

from app.ai.services.evaluation_draft_version_service import (
    EDIT_ACTION,
    EDIT_SOURCE,
    reconstruct_reviewed_evaluation_draft,
)
from app.ai.services.evaluation_export_metadata_service import (
    EvaluationExportMetadata,
    load_evaluation_export_metadata,
)

EXPORT_DISCLAIMER = (
    "This document contains an AI-assisted advisory "
    "academic assessment. It does not constitute an "
    "official committee evaluation, recruitment decision "
    "or independent verification of academic credentials. "
    "Human reviewers remain responsible for all decisions."
)

SUMMARY_DISCLAIMER = (
    "The overall summary is the original AI-generated "
    "summary. Subsequent human corrections apply to "
    "individual evaluation criteria."
)


@dataclass(frozen=True)
class EvaluationExportData:

    artifact_id: int
    run_id: int
    application_id: int

    committee_id: int
    committee_assignment_id: int

    source_matching_artifact_id: int

    provider: str
    model_name: str
    artifact_status: str

    original_version: int
    current_version: int
    total_edits: int

    exported_by: int
    exported_at: str

    original_summary: str
    reviewed_draft: AcademicEvaluationDraft

    audit_history: list[dict]

    metadata: EvaluationExportMetadata | None = None

    disclaimer: str = EXPORT_DISCLAIMER
    summary_disclaimer: str = SUMMARY_DISCLAIMER

    requires_human_review: bool = True


def build_evaluation_export_data(
    db: Session,
    *,
    application_id: int,
    artifact_id: int,
    reviewer_id: int,
    reviewer_role: str,
    include_metadata: bool = False,
) -> EvaluationExportData:
    """
    Build a validated, read-only evaluation export.

    Authorization is performed before reading the
    evaluation artifact or its audit history.

    Both DOCX and PDF generators must use this snapshot.

    No AI model calls, database writes or commits.
    """

    if (
        application_id <= 0
        or artifact_id <= 0
        or reviewer_id <= 0
    ):
        raise ValueError(
            "Invalid evaluation export identifiers"
        )

    # 1. Authorize committee read access.

    access = authorize_committee_matching_access(
        db,
        application_id=application_id,
        reviewer_id=reviewer_id,
        reviewer_role=reviewer_role,
        require_write=False,
    )

    # 2. Load the validated original artifact.

    saved = get_saved_evaluation_draft(
        db,
        artifact_id=artifact_id,
        access=access,
    )

    # 3. Retrieve the chronological audit history once.

    events = (
        db.query(AIReviewEvent)
        .filter(
            AIReviewEvent.artifact_id == artifact_id
        )
        .order_by(
            AIReviewEvent.created_at.asc(),
            AIReviewEvent.id.asc(),
        )
        .all()
    )

    # 4. Reconstruct the latest validated revision.
    # An inconsistent version or history is rejected.

    reviewed = reconstruct_reviewed_evaluation_draft(
        original_draft=saved.evaluation_draft,
        events=events,
        artifact_version=saved.version,
    )

    # 5. Prepare the human correction history.

    history = []

    for event in events:

        metadata = event.after_json

        if (
            event.action != EDIT_ACTION
            or not isinstance(metadata, dict)
            or metadata.get("source") != EDIT_SOURCE
        ):
            continue

        history.append({
            "event_id": event.id,
            "artifact_id": event.artifact_id,
            "reviewer_id": event.reviewer_id,
            "action": event.action,
            "criterion_id": metadata["criterion_id"],
            "previous_version": metadata[
                "previous_version"
            ],
            "new_version": metadata["new_version"],
            "reason": event.comment,
            "before_json": deepcopy(
                event.before_json
            ),
            "after_json": deepcopy(
                metadata["criterion"]
            ),
            "created_at": (
                event.created_at.isoformat()
            ),
        })

    # 6. Return the shared export data.
    metadata = None

    if include_metadata:

        metadata = load_evaluation_export_metadata(
            db,
            access=access,
        )

    return EvaluationExportData(
        artifact_id=saved.artifact_id,
        run_id=saved.run_id,
        application_id=saved.application_id,

        committee_id=reviewed.draft.committee_id,

        committee_assignment_id=(
            saved.committee_assignment_id
        ),

        source_matching_artifact_id=(
            saved.source_matching_artifact_id
        ),

        provider=saved.provider,
        model_name=saved.model_name,
        artifact_status=saved.status,

        original_version=reviewed.original_version,
        current_version=reviewed.current_version,
        total_edits=reviewed.total_edits,

        exported_by=reviewer_id,

        exported_at=datetime.now(
            timezone.utc
        ).isoformat(),

        original_summary=(
            saved.evaluation_draft.overall_summary
        ),

        reviewed_draft=(
            reviewed.draft.model_copy(deep=True)
        ),
        metadata=metadata,
        audit_history=history,
    )
