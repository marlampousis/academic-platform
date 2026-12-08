
import unittest

from pydantic import ValidationError

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)


def valid_payload():
    return {
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 1,
                "criterion_code": "RESEARCH",
                "criterion_name": "Research Experience",
                "assessment": (
                    "The profile contains documented "
                    "research experience."
                ),
                "strengths": [
                    "Research project participation"
                ],
                "weaknesses": [],
                "missing_information": [
                    "Independent verification is pending"
                ],
                "evidence_references": [
                    {
                        "collection": "research_projects",
                        "record_id": 2,
                    }
                ],
                "uncertainty": (
                    "The source has not been "
                    "independently verified."
                ),
            }
        ],
        "overall_summary": (
            "The available evidence requires "
            "independent committee review."
        ),
        "requires_human_review": True,
    }


class TestEvaluationDraftSchema(unittest.TestCase):

    def test_valid_draft(self):
        draft = AcademicEvaluationDraft.model_validate(
            valid_payload()
        )

        self.assertEqual(draft.application_id, 10)
        self.assertEqual(
            len(draft.criterion_drafts), 1
        )
        self.assertTrue(draft.requires_human_review)

    def test_duplicate_criteria_rejected(self):
        payload = valid_payload()
        payload["criterion_drafts"].append(
            payload["criterion_drafts"][0].copy()
        )

        with self.assertRaises(ValidationError):
            AcademicEvaluationDraft.model_validate(
                payload
            )

    def test_invalid_evidence_record_rejected(self):
        payload = valid_payload()
        payload["criterion_drafts"][0][
            "evidence_references"
        ][0]["record_id"] = -1

        with self.assertRaises(ValidationError):
            AcademicEvaluationDraft.model_validate(
                payload
            )

    def test_duplicate_evidence_rejected(self):
        payload = valid_payload()
        refs = payload["criterion_drafts"][0][
            "evidence_references"
        ]
        refs.append(refs[0].copy())

        with self.assertRaises(ValidationError):
            AcademicEvaluationDraft.model_validate(
                payload
            )

    def test_empty_criteria_rejected(self):
        payload = valid_payload()
        payload["criterion_drafts"] = []

        with self.assertRaises(ValidationError):
            AcademicEvaluationDraft.model_validate(
                payload
            )

    def test_human_review_is_mandatory(self):
        payload = valid_payload()
        payload["requires_human_review"] = False

        with self.assertRaises(ValidationError):
            AcademicEvaluationDraft.model_validate(
                payload
            )


if __name__ == "__main__":
    unittest.main()
