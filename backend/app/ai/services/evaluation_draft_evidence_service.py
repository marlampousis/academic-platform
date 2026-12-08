
from app.ai.schemas.candidate_context import (
    CandidateAcademicContext,
)


class EvaluationDraftEvidenceError(ValueError):
    """Candidate evidence context is invalid."""


def load_allowed_evidence_references(
    candidate: CandidateAcademicContext,
    *,
    expected_user_id: int,
    expected_profile_id: int,
) -> frozenset[tuple[str, int]]:
    """
    Build the set of academic records the AI may cite.

    The candidate context must already have been loaded
    from the database for the authorized application.
    """

    if expected_user_id <= 0 or expected_profile_id <= 0:
        raise EvaluationDraftEvidenceError(
            "Invalid candidate identity"
        )

    if (
        candidate.user_id != expected_user_id
        or candidate.profile_id != expected_profile_id
    ):
        raise EvaluationDraftEvidenceError(
            "Candidate context identity mismatch"
        )

    references: set[tuple[str, int]] = set()

    collections = {
        "degrees": candidate.degrees,
        "publications": candidate.publications,
        "research_projects": candidate.research_projects,
        "teaching_experience": candidate.teaching_experience,
    }

    for collection_name, records in collections.items():
        for record in records:
            if record.id <= 0:
                raise EvaluationDraftEvidenceError(
                    "Academic evidence ID must be positive"
                )

            key = (collection_name, record.id)

            if key in references:
                raise EvaluationDraftEvidenceError(
                    f"Duplicate academic evidence: {key}"
                )

            references.add(key)

    return frozenset(references)
