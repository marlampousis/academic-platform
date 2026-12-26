"""A report's cited academic fields, captured from the matching input."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.ai.schemas.candidate_context import CandidateAcademicContext


COLLECTIONS = ("degrees", "publications", "research_projects", "teaching_experience")


class MatchingCitations(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1]
    source: Literal["DRAFT_AT_MATCH", "SUBMISSION_SNAPSHOT"]
    application_id: int
    position_id: int
    candidate: CandidateAcademicContext


def _references(draft):
    return {(ref.collection.value, ref.record_id)
            for match in draft.matches for ref in match.evidence}


def validate_citations(payload, draft, owner_id):
    saved = MatchingCitations.model_validate(payload)
    candidate = saved.candidate
    if (saved.application_id != draft.application_id or saved.position_id != draft.position_id
            or candidate.profile_id != draft.profile_id or candidate.user_id != owner_id):
        raise ValueError("Evidence ownership or report identity mismatch")
    keys = [(name, row.id) for name in COLLECTIONS for row in getattr(candidate, name)]
    if len(keys) != len(set(keys)) or set(keys) != _references(draft):
        raise ValueError("Saved evidence does not match the cited records")
    return saved


def capture_citations(context, draft, owner_id):
    if (context.application_id != draft.application_id or context.user_id != owner_id
            or context.position.position_id != draft.position_id):
        raise ValueError("Matching input identity mismatch")
    candidate = context.candidate
    refs = _references(draft)
    # Copy only cited records. Omit profile prose, file bytes and human reviews.
    rows = {
        name: [item.model_dump(mode="json") for item in getattr(candidate, name)
               if (name, item.id) in refs]
        for name in COLLECTIONS
    }
    payload = {
        "version": 1,
        "source": "DRAFT_AT_MATCH" if context.application_status == "DRAFT" else "SUBMISSION_SNAPSHOT",
        "application_id": context.application_id,
        "position_id": context.position.position_id,
        "candidate": {"profile_id": candidate.profile_id, "user_id": candidate.user_id, **rows},
    }
    validate_citations(payload, draft, owner_id)
    return payload
