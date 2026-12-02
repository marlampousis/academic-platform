
import unittest
from types import SimpleNamespace

from app.ai.schemas.committee_review import (
    CommitteeReviewRequest,
)
from app.ai.services.committee_review_validation_service import (
    InvalidCommitteeReviewRequirement,
    validate_committee_review_requirement,
)


def make_report(
    official_ids=("REQ-001", "REQ-002"),
    finding_ids=("REQ-001", "REQ-002"),
):
    return SimpleNamespace(
        requirements=SimpleNamespace(
            requirements=[
                SimpleNamespace(requirement_id=value)
                for value in official_ids
            ]
        ),
        matching_draft=SimpleNamespace(
            matches=[
                SimpleNamespace(requirement_id=value)
                for value in finding_ids
            ]
        ),
    )


class TestCommitteeReviewRequirementValidation(
    unittest.TestCase
):

    def validate(self, report, request):
        validate_committee_review_requirement(
            report=report,
            request=request,
        )

    def test_valid_requirement_is_accepted(self):
        request = CommitteeReviewRequest(
            action="DISAGREE",
            requirement_id="REQ-002",
            comment="The publication evidence is insufficient.",
        )

        self.validate(make_report(), request)

    def test_full_report_feedback_is_accepted(self):
        request = CommitteeReviewRequest(
            action="AGREE",
        )

        self.validate(make_report(), request)

    def test_unknown_requirement_is_rejected(self):
        request = CommitteeReviewRequest(
            action="AGREE",
            requirement_id="REQ-999",
        )

        with self.assertRaises(
            InvalidCommitteeReviewRequirement
        ):
            self.validate(make_report(), request)

    def test_missing_ai_finding_is_rejected(self):
        request = CommitteeReviewRequest(
            action="AGREE",
            requirement_id="REQ-002",
        )

        with self.assertRaises(
            InvalidCommitteeReviewRequirement
        ):
            self.validate(
                make_report(finding_ids=("REQ-001",)),
                request,
            )

    def test_duplicate_official_id_is_rejected(self):
        request = CommitteeReviewRequest(
            action="AGREE",
            requirement_id="REQ-002",
        )

        with self.assertRaises(
            InvalidCommitteeReviewRequirement
        ):
            self.validate(
                make_report(
                    official_ids=(
                        "REQ-001",
                        "REQ-002",
                        "REQ-002",
                    )
                ),
                request,
            )

    def test_duplicate_ai_finding_is_rejected(self):
        request = CommitteeReviewRequest(
            action="AGREE",
            requirement_id="REQ-002",
        )

        with self.assertRaises(
            InvalidCommitteeReviewRequirement
        ):
            self.validate(
                make_report(
                    finding_ids=(
                        "REQ-001",
                        "REQ-002",
                        "REQ-002",
                    )
                ),
                request,
            )


if __name__ == "__main__":
    unittest.main()
