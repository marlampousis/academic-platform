
import unittest

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)

from app.ai.services.evaluation_draft_validation_service import (
    EvaluationDraftContext,
    EvaluationDraftValidationError,
    validate_evaluation_draft,
)


def make_payload():
    return {
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 101,
                "criterion_code": "RESEARCH",
                "criterion_name": "Research Experience",
                "assessment": "Documented research activity.",
                "strengths": ["Research project recorded"],
                "weaknesses": [],
                "missing_information": [],
                "evidence_references": [
                    {
                        "collection": "research_projects",
                        "record_id": 2,
                    }
                ],
                "uncertainty": None,
            }
        ],
        "overall_summary": "Human verification required.",
        "requires_human_review": True,
    }


def make_context():
    return EvaluationDraftContext(
        application_id=10,
        committee_id=7,
        committee_assignment_id=6,
        active_criteria={
            101: ("RESEARCH", "Research Experience")
        },
        allowed_evidence=frozenset({
            ("research_projects", 2),
        }),
    )


class TestEvaluationDraftValidation(unittest.TestCase):

    def validate(self, payload, context=None):
        draft = AcademicEvaluationDraft.model_validate(
            payload
        )
        validate_evaluation_draft(
            draft,
            context or make_context(),
        )

    def test_valid_draft(self):
        self.validate(make_payload())

    def test_wrong_application_rejected(self):
        payload = make_payload()
        payload["application_id"] = 99

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.validate(payload)

    def test_wrong_assignment_rejected(self):
        payload = make_payload()
        payload["committee_assignment_id"] = 999

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.validate(payload)

    def test_wrong_criterion_rejected(self):
        payload = make_payload()
        payload["criterion_drafts"][0][
            "criterion_id"
        ] = 999

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.validate(payload)

    def test_wrong_criterion_name_rejected(self):
        payload = make_payload()
        payload["criterion_drafts"][0][
            "criterion_name"
        ] = "Incorrect Criterion"

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.validate(payload)

    def test_unauthorized_evidence_rejected(self):
        payload = make_payload()
        payload["criterion_drafts"][0][
            "evidence_references"
        ][0]["record_id"] = 999

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.validate(payload)

    def test_missing_active_criterion_rejected(self):
        context = make_context()
        context = EvaluationDraftContext(
            application_id=context.application_id,
            committee_id=context.committee_id,
            committee_assignment_id=(
                context.committee_assignment_id
            ),
            active_criteria={
                101: ("RESEARCH", "Research Experience"),
                102: ("TEACHING", "Teaching Experience"),
            },
            allowed_evidence=context.allowed_evidence,
        )

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.validate(make_payload(), context)


if __name__ == "__main__":
    unittest.main()
