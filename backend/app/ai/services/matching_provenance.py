"""Internal provenance for matching reports. Never infer metadata for legacy runs."""
from datetime import timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.academic_positions.requirement_versions import PositionRequirementLock
from app.ai.services.approved_requirements import ApprovalUnavailable, load_approved_requirements
from app.applications.models import SubmissionSnapshot


# Register a new identifier when changing the matching prompt. Keep historical IDs.
MATCHING_PROMPT = "academic-matching-v1"
KNOWN_PROMPTS = frozenset({MATCHING_PROMPT})


class ApprovalRef(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    id: int = Field(gt=0)
    version: int = Field(gt=0)
    position_id: int = Field(gt=0)


class MatchingProvenance(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    schema_version: Literal[1]
    run_id: int = Field(gt=0)
    provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    prompt_version: str
    evidence_source: Literal["DRAFT_AT_MATCH", "SUBMISSION_SNAPSHOT"]
    snapshot_application_id: int | None
    snapshot_captured_at: str | None
    approval: ApprovalRef


def matching_provenance(db, *, run, draft, requirements, reference, source,
                        prompt_version=MATCHING_PROMPT):
    """Build the expected trace from server records, independent of the current advert."""
    ref = ApprovalRef.model_validate(reference)
    if ref.position_id != draft.position_id or prompt_version not in KNOWN_PROMPTS:
        raise ValueError("Invalid position or prompt")
    try:
        approved = load_approved_requirements(db, position_id=ref.position_id, version=ref.version)
    except ApprovalUnavailable as exc:
        raise ValueError("Approval unavailable") from exc
    if approved.approval_id != ref.id or approved.requirements != requirements:
        raise ValueError("Approval and report disagree")

    application_id = captured_at = None
    if source == "SUBMISSION_SNAPSHOT":
        lock = db.get(PositionRequirementLock, ref.position_id)
        if lock is None or lock.version != ref.version:
            raise ValueError("Approval differs from the frozen version")
        application_id = draft.application_id
        # The application ID is the primary key. Never load attachment bytes.
        stamp = db.scalar(select(SubmissionSnapshot.captured_at).where(
            SubmissionSnapshot.application_id == application_id))
        if stamp is None or stamp.tzinfo is None:
            raise ValueError("Missing or undated submission")
        captured_at = stamp.astimezone(timezone.utc).isoformat()

    return MatchingProvenance(
        schema_version=1, run_id=run.id, provider=run.provider, model_name=run.model_name,
        prompt_version=prompt_version, evidence_source=source, approval=ref,
        snapshot_application_id=application_id, snapshot_captured_at=captured_at,
    )
