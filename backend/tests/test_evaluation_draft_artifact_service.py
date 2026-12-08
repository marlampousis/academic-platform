
import unittest

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.evaluation_draft_artifact_service import (
    EvaluationDraftArtifactError,
    build_evaluation_draft_artifact_payload,
)
from app.ai.services.evaluation_draft_validation_service import (
    EvaluationDraftContext,
    EvaluationDraftValidationError,
)


def make_draft():
    return AcademicEvaluationDraft.model_validate({
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 17,
                "criterion_code": "RESEARCH_EXPERIENCE",
                "criterion_name": "Research Experience",
                "assessment": "Research records are available.",
                "strengths": [],
                "weaknesses": [],
                "missing_information": [],
                "evidence_references": [
                    {
                        "collection": "research_projects",
                        "record_id": 3,
                    }
                ],
                "uncertainty": None,
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })


def make_context():
    return EvaluationDraftContext(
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


class TestEvaluationDraftArtifactService(unittest.TestCase):

    def build(self, draft=None, context=None, source_id=12):
        return build_evaluation_draft_artifact_payload(
            draft=draft or make_draft(),
            validation_context=context or make_context(),
            source_matching_artifact_id=source_id,
        )

    def test_builds_valid_payload(self):
        payload = self.build()

        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(
            payload["source_matching_artifact_id"], 12
        )
        self.assertEqual(
            payload["source_type"], "AI_ACADEMIC_MATCHING"
        )
        self.assertTrue(payload["requires_human_review"])

    def test_preserves_original_draft(self):
        draft = make_draft()
        original = draft.model_dump(mode="json")

        payload = self.build(draft=draft)

        self.assertEqual(
            payload["evaluation_draft"],
            original,
        )
        self.assertEqual(
            draft.model_dump(mode="json"),
            original,
        )

    def test_rejects_invalid_source_id(self):
        with self.assertRaises(
            EvaluationDraftArtifactError
        ):
            self.build(source_id=0)

    def test_rejects_wrong_committee(self):
        context = make_context()
        context = EvaluationDraftContext(
            application_id=10,
            committee_id=999,
            committee_assignment_id=6,
            active_criteria=context.active_criteria,
            allowed_evidence=context.allowed_evidence,
        )

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.build(context=context)

    def test_rejects_unauthorized_evidence(self):
        context = EvaluationDraftContext(
            application_id=10,
            committee_id=7,
            committee_assignment_id=6,
            active_criteria={
                17: (
                    "RESEARCH_EXPERIENCE",
                    "Research Experience",
                )
            },
            allowed_evidence=frozenset(),
        )

        with self.assertRaises(
            EvaluationDraftValidationError
        ):
            self.build(context=context)


if __name__ == "__main__":
    unittest.main()
