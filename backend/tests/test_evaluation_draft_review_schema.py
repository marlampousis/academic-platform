
import unittest

from pydantic import ValidationError

from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
    EvaluationCriterionEditResponse,
    EvaluationReviewVersionResponse,
)


def valid_request():
    return {
        "criterion_id": 21,
        "expected_version": 1,
        "assessment": (
            "No interview evidence is available "
            "in the provided records."
        ),
        "strengths": [],
        "weaknesses": [],
        "missing_information": [
            "Interview records are required."
        ],
        "uncertainty": (
            "Interview performance cannot be assessed."
        ),
        "reason": (
            "Corrected unsupported AI wording "
            "from the original draft."
        ),
    }


class TestEvaluationDraftReviewSchema(unittest.TestCase):

    def test_valid_edit_request(self):
        request = EvaluationCriterionEditRequest(
            **valid_request()
        )

        self.assertEqual(request.criterion_id, 21)
        self.assertEqual(request.expected_version, 1)
        self.assertEqual(request.weaknesses, [])

    def test_rejects_blank_reason(self):
        data = valid_request()
        data["reason"] = "   "

        with self.assertRaises(ValidationError):
            EvaluationCriterionEditRequest(**data)

    def test_rejects_blank_assessment(self):
        data = valid_request()
        data["assessment"] = "   "

        with self.assertRaises(ValidationError):
            EvaluationCriterionEditRequest(**data)

    def test_rejects_invalid_expected_version(self):
        data = valid_request()
        data["expected_version"] = 0

        with self.assertRaises(ValidationError):
            EvaluationCriterionEditRequest(**data)

    def test_rejects_unknown_fields(self):
        data = valid_request()
        data["recommended_score"] = 10

        with self.assertRaises(ValidationError):
            EvaluationCriterionEditRequest(**data)

    def test_rejects_blank_list_entry(self):
        data = valid_request()
        data["strengths"] = ["   "]

        with self.assertRaises(ValidationError):
            EvaluationCriterionEditRequest(**data)

    def test_trims_human_text(self):
        data = valid_request()
        data["reason"] = "  Corrected interview wording  "
        data["strengths"] = [
            "  Candidate-submitted evidence  "
        ]

        request = EvaluationCriterionEditRequest(**data)

        self.assertEqual(
            request.reason,
            "Corrected interview wording",
        )
        self.assertEqual(
            request.strengths,
            ["Candidate-submitted evidence"],
        )

    def test_valid_edit_response(self):
        response = EvaluationCriterionEditResponse(
            event_id=48,
            artifact_id=13,
            reviewer_id=3,
            criterion_id=21,
            previous_version=1,
            new_version=2,
            reason="Corrected AI wording",
            created_at="2026-12-08T15:00:00",
        )

        self.assertEqual(
            response.action,
            "EDIT_CRITERION",
        )
        self.assertEqual(response.new_version, 2)

    def test_valid_review_version_response(self):
        response = EvaluationReviewVersionResponse(
            artifact_id=13,
            current_version=2,
            total_edits=1,
        )

        self.assertEqual(response.original_version, 1)
        self.assertTrue(response.requires_human_review)


if __name__ == "__main__":
    unittest.main()
