
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from langchain_core.runnables import RunnableLambda

from app.ai.services.evaluation_draft_service import (
    AcademicEvaluationDraftService,
    EvaluationDraftGenerationError,
)

from app.ai.services.evaluation_draft_quality_service import (
    EvaluationDraftQualityError,
)

MODULE = "app.ai.services.evaluation_draft_service"


def make_payload():
    return {
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 17,
                "criterion_code": "RESEARCH_EXPERIENCE",
                "criterion_name": "Research Experience",
                "assessment": (
                    "Relevant research records are available."
                ),
                "strengths": ["Research project recorded"],
                "weaknesses": [],
                "missing_information": [
                    "Independent verification pending"
                ],
                "evidence_references": [
                    {
                        "collection": "research_projects",
                        "record_id": 3,
                    }
                ],
                "uncertainty": (
                    "Research claims are not independently verified."
                ),
            }
        ],
        "overall_summary": (
            "Human committee assessment is required."
        ),
        "requires_human_review": True,
    }


def make_context():
    validation = SimpleNamespace(
        application_id=10,
        committee_id=7,
        committee_assignment_id=6,
        active_criteria={
            17: (
                "RESEARCH_EXPERIENCE",
                "Research Experience",
            ),
        },
        allowed_evidence=frozenset({
            ("research_projects", 3),
        }),
    )

    return SimpleNamespace(
        authorized=SimpleNamespace(
            validation=validation
        )
    )


class TestAcademicEvaluationDraftService(unittest.TestCase):

    def generate(self, response):
        runnable = RunnableLambda(
            lambda prompt: response
        )

        service = AcademicEvaluationDraftService(
            runnable
        )

        with patch(
            MODULE + ".build_evaluation_draft_input",
            return_value={
                "application_id": 10,
                "committee_id": 7,
                "committee_assignment_id": 6,
                "evaluation_criteria": [],
                "candidate_academic_records": {},
                "historical_ai_matching": {},
                "human_review_feedback": [],
                "requires_human_review": True,
            },
        ):
            return service.generate(
                context=make_context()
            )

    def test_valid_json_draft(self):
        result = self.generate(
            json.dumps(make_payload())
        )

        self.assertEqual(result.application_id, 10)
        self.assertEqual(
            result.criterion_drafts[0].criterion_id,
            17,
        )

    def test_valid_dict_draft(self):
        result = self.generate(make_payload())

        self.assertTrue(result.requires_human_review)

    def test_invalid_json_rejected(self):
        with self.assertRaises(
            EvaluationDraftGenerationError
        ):
            self.generate("{invalid json}")

    def test_wrong_application_rejected(self):
        payload = make_payload()
        payload["application_id"] = 999

        with self.assertRaises(
            EvaluationDraftGenerationError
        ):
            self.generate(payload)

    def test_unauthorized_evidence_rejected(self):
        payload = make_payload()
        payload["criterion_drafts"][0][
            "evidence_references"
        ][0]["record_id"] = 999

        with self.assertRaises(
            EvaluationDraftGenerationError
        ):
            self.generate(payload)

    def test_missing_criterion_rejected(self):
        payload = make_payload()
        payload["criterion_drafts"] = []

        with self.assertRaises(
            EvaluationDraftGenerationError
        ):
            self.generate(payload)

    def test_ai_score_rejected(self):
        payload = make_payload()
        payload["criterion_drafts"][0][
            "recommended_score"
        ] = 10

        with self.assertRaises(
            EvaluationDraftGenerationError
        ):
            self.generate(payload)

    def test_model_failure_rejected(self):
        def fail(prompt):
            raise RuntimeError("Simulated provider failure")

        service = AcademicEvaluationDraftService(
            RunnableLambda(fail)
        )

        with patch(
            MODULE + ".build_evaluation_draft_input",
            return_value={"application_id": 10},
        ):
            with self.assertRaises(
                EvaluationDraftGenerationError
            ):
                service.generate(
                    context=make_context()
                )

    def test_quality_failure_rejects_generation(self):
        with patch(
            MODULE + ".validate_evaluation_draft_quality",
            side_effect=EvaluationDraftQualityError(
                "Invalid interview assessment"
            ),
        ) as quality_check:
            with self.assertRaises(
                EvaluationDraftGenerationError
            ):
                self.generate(make_payload())

        quality_check.assert_called_once()

if __name__ == "__main__":
    unittest.main()
