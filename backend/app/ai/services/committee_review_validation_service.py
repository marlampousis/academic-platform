
from app.ai.schemas.committee_review import (
    CommitteeReviewRequest,
)
from app.ai.services.matching_retrieval_service import (
    SavedMatchingReport,
)


class InvalidCommitteeReviewRequirement(Exception):
    """The requested academic requirement is invalid."""


def validate_committee_review_requirement(
    *,
    report: SavedMatchingReport,
    request: CommitteeReviewRequest,
) -> None:
    """
    Validate requirement-level feedback against a saved
    matching report.

    FULL_REPORT feedback requires no requirement ID.

    REQUIREMENT feedback must reference exactly one
    official requirement and exactly one AI finding.

    No database changes are made.
    """

    if request.review_scope == "FULL_REPORT":
        return

    requirement_id = request.requirement_id

    official_requirements = [
        requirement.requirement_id
        for requirement in report.requirements.requirements
    ]

    matching_findings = [
        match.requirement_id
        for match in report.matching_draft.matches
    ]

    official_count = official_requirements.count(
        requirement_id
    )

    finding_count = matching_findings.count(
        requirement_id
    )

    if official_count != 1 or finding_count != 1:
        raise InvalidCommitteeReviewRequirement(
            "requirement_id must identify exactly one "
            "official requirement and one AI finding "
            "in this saved matching report"
        )
