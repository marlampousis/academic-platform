
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

# Register SQLAlchemy models.
from app.main import app  # noqa: F401

from app.ai.models import AIArtifact, AIRun
from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftInvalid,
    EvaluationDraftNotFound,
    get_saved_evaluation_draft,
)


def make_access():
    return SimpleNamespace(
        application_id=10,
        committee_id=7,
        assignment_id=6,
        candidate_user_id=1,
    )


def make_draft():
    return {
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 17,
                "criterion_code": "RESEARCH_EXPERIENCE",
                "criterion_name": "Research Experience",
                "assessment": "Research evidence exists.",
                "strengths": [],
                "weaknesses": [],
                "missing_information": [],
                "evidence_references": [],
                "uncertainty": None,
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    }


def make_artifact():
    return SimpleNamespace(
        id=99,
        run_id=42,
        owner_user_id=3,
        application_id=10,
        committee_assignment_id=6,
        artifact_type="EVALUATION_DRAFT",
        status="REVIEW_REQUIRED",
        version=1,
        payload_json={
            "schema_version": 1,
            "source_matching_artifact_id": 12,
            "source_type": "AI_ACADEMIC_MATCHING",
            "requires_human_review": True,
            "evaluation_draft": make_draft(),
        },
    )


def make_run():
    return SimpleNamespace(
        id=42,
        user_id=3,
        task_type="EVALUATION_DRAFT",
        status="SUCCEEDED",
        provider="gemini",
        model_name="test-gemini",
    )


class TestEvaluationDraftRetrieval(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        self.artifact = make_artifact()
        self.run = make_run()

        def db_get(model, object_id):
            if model is AIArtifact:
                return self.artifact
            if model is AIRun:
                return self.run
            return None

        self.db.get.side_effect = db_get
        self.matching_report = SimpleNamespace(
            artifact_id=12,
            matching_draft=SimpleNamespace(
                application_id=10,
            ),
        )

        patcher = patch(
            "app.ai.services."
            "evaluation_draft_retrieval_service."
            "get_saved_matching_report",
            return_value=self.matching_report,
        )

        self.get_matching_report = patcher.start()
        self.addCleanup(patcher.stop)

    def retrieve(self, access=None):
        return get_saved_evaluation_draft(
            self.db,
            artifact_id=99,
            access=access or make_access(),
        )

    def test_reads_valid_saved_draft(self):
        result = self.retrieve()

        self.assertEqual(result.artifact_id, 99)
        self.assertEqual(result.run_id, 42)
        self.assertEqual(
            result.source_matching_artifact_id, 12
        )
        self.assertEqual(
            result.evaluation_draft.committee_id, 7
        )

    def test_rejects_foreign_application(self):
        access = make_access()
        access.application_id = 999

        with self.assertRaises(
            EvaluationDraftNotFound
        ):
            self.retrieve(access)

    def test_rejects_foreign_assignment(self):
        access = make_access()
        access.assignment_id = 999

        with self.assertRaises(
            EvaluationDraftNotFound
        ):
            self.retrieve(access)

    def test_rejects_incomplete_ai_run(self):
        self.run.status = "RUNNING"

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.retrieve()

    def test_rejects_missing_provenance(self):
        self.artifact.payload_json.pop(
            "source_matching_artifact_id"
        )

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.retrieve()

    def test_rejects_wrong_committee_in_payload(self):
        self.artifact.payload_json[
            "evaluation_draft"
        ]["committee_id"] = 999

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.retrieve()


    def test_verifies_matching_source_ownership(self):
        result = self.retrieve()

        self.assertEqual(
            result.source_matching_artifact_id,
            12,
        )

        self.get_matching_report.assert_called_once_with(
            self.db,
            artifact_id=12,
            owner_user_id=1,
        )

    def test_rejects_source_from_another_application(self):
        self.matching_report.matching_draft.application_id = 99

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.retrieve()

    def test_rejects_wrong_source_artifact_id(self):
        self.matching_report.artifact_id = 999

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.retrieve()

    def test_rejects_missing_matching_source(self):
        from app.ai.services.matching_retrieval_service import (
            MatchingArtifactNotFound,
        )

        self.get_matching_report.side_effect = (
            MatchingArtifactNotFound()
        )

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.retrieve()

if __name__ == "__main__":
    unittest.main()
