
import unittest

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.evaluation_draft_quality_service import (
    EvaluationDraftQualityError,
    validate_evaluation_draft_quality,
)


def make_draft():
    return AcademicEvaluationDraft.model_validate({
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 21,
                "criterion_code": "INTERVIEW",
                "criterion_name": "Interview",
                "assessment": (
                    "Interview evidence was not provided."
                ),
                "strengths": [],
                "weaknesses": [],
                "missing_information": [
                    "Interview records are unavailable."
                ],
                "evidence_references": [],
                "uncertainty": (
                    "Interview performance cannot be assessed."
                ),
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })


class TestEvaluationDraftQuality(unittest.TestCase):

    def test_valid_missing_interview_evidence(self):
        validate_evaluation_draft_quality(
            make_draft()
        )

    def test_rejects_interview_weakness(self):
        draft = make_draft()
        draft.criterion_drafts[0].weaknesses = [
            "Candidate lacks interview experience."
        ]

        with self.assertRaises(
            EvaluationDraftQualityError
        ):
            validate_evaluation_draft_quality(draft)

    def test_rejects_unsupported_interview_strength(self):
        draft = make_draft()
        draft.criterion_drafts[0].strengths = [
            "Excellent interview performance."
        ]

        with self.assertRaises(
            EvaluationDraftQualityError
        ):
            validate_evaluation_draft_quality(draft)

    def test_requires_missing_information(self):
        draft = make_draft()
        draft.criterion_drafts[0].missing_information = []

        with self.assertRaises(
            EvaluationDraftQualityError
        ):
            validate_evaluation_draft_quality(draft)

    def test_rejects_live_artifact_13_interview_weakness(self):
        draft = make_draft()

        # Wording observed in the original Gemini
        # integration artifact #13.
        draft.criterion_drafts[0].weaknesses = [
            "No interview records have been conducted or submitted."
        ]

        with self.assertRaises(
            EvaluationDraftQualityError
        ):
            validate_evaluation_draft_quality(draft)
if __name__ == "__main__":
    unittest.main()
