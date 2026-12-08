
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.main import app  

from app.ai.models import AIRun, AIArtifact
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.evaluation_draft_persistence_service import (
    EvaluationDraftPersistenceError,
    start_evaluation_draft_run,
    complete_evaluation_draft_run,
    fail_evaluation_draft_run,
)

from app.ai.services.evaluation_draft_validation_service import (
    EvaluationDraftContext,
)

MODULE = (
    "app.ai.services."
    "evaluation_draft_persistence_service"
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
                "assessment": "Research is documented.",
                "strengths": [],
                "weaknesses": [],
                "missing_information": [],
                "evidence_references": [],
                "uncertainty": None,
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })

def make_validation_context():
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
        allowed_evidence=frozenset(),
    )

def make_run():
    return SimpleNamespace(
        id=42,
        user_id=3,
        task_type="EVALUATION_DRAFT",
        status="RUNNING",
        error_code=None,
        latency_ms=None,
        completed_at=None,
    )


class TestEvaluationDraftPersistence(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        self.db.get.return_value = make_run()

    def test_start_creates_running_audit(self):
        run = make_run()

        with patch(
            MODULE + ".create_ai_run",
            return_value=run,
        ) as create:
            result = start_evaluation_draft_run(
                self.db,
                reviewer_id=3,
                model_name="test-gemini",
            )

        self.assertEqual(result, 42)
        self.assertEqual(run.status, "RUNNING")
        self.db.commit.assert_called()

        create.assert_called_once_with(
            self.db,
            user_id=3,
            task_type="EVALUATION_DRAFT",
            provider="gemini",
            model_name="test-gemini",
        )

    def test_success_saves_artifact(self):
        self.db.flush.side_effect = lambda: None

        def add_artifact(artifact):
            artifact.id = 99

        self.db.add.side_effect = add_artifact

        result = complete_evaluation_draft_run(
            self.db,
            run_id=42,
            reviewer_id=3,
            application_id=10,
            committee_assignment_id=6,
            draft=make_draft(),
            validation_context=make_validation_context(),
            source_matching_artifact_id=12,
            latency_ms=150,
        )

        self.assertEqual(result, 99)

        artifact = self.db.add.call_args.args[0]

        self.assertIsInstance(artifact, AIArtifact)
        self.assertEqual(
            artifact.artifact_type,
            "EVALUATION_DRAFT",
        )
        self.assertEqual(artifact.status, "REVIEW_REQUIRED")
        self.assertEqual(artifact.owner_user_id, 3)
        self.assertEqual(artifact.application_id, 10)
        self.assertEqual(artifact.committee_assignment_id, 6)

        self.assertEqual(
            artifact.payload_json["source_matching_artifact_id"],
            12,
        )

        self.assertEqual(
            artifact.payload_json["schema_version"],
            1,
        )

        self.assertEqual(
            artifact.payload_json["evaluation_draft"]["committee_id"],
            7,
        )

        run = self.db.get.return_value
        self.assertEqual(run.status, "SUCCEEDED")

        self.db.commit.assert_called_once()

    def test_wrong_application_does_not_save(self):
        with self.assertRaises(ValueError):
            complete_evaluation_draft_run(
                self.db,
                run_id=42,
                reviewer_id=3,
                application_id=999,
                committee_assignment_id=6,
                draft=make_draft(),
                validation_context=make_validation_context(),
                source_matching_artifact_id=12,
                latency_ms=100,
            )

        self.db.add.assert_not_called()

    def test_wrong_assignment_does_not_save(self):
        with self.assertRaises(ValueError):
            complete_evaluation_draft_run(
                self.db,
                run_id=42,
                reviewer_id=3,
                application_id=10,
                committee_assignment_id=999,
                draft=make_draft(),
                validation_context=make_validation_context(),
                source_matching_artifact_id=12,
                latency_ms=100,
            )

        self.db.add.assert_not_called()

    def test_foreign_reviewer_run_rejected(self):
        run = make_run()
        run.user_id = 999
        self.db.get.return_value = run

        with self.assertRaises(
            EvaluationDraftPersistenceError
        ):
            complete_evaluation_draft_run(
                self.db,
                run_id=42,
                reviewer_id=3,
                application_id=10,
                committee_assignment_id=6,
                draft=make_draft(),
                validation_context=make_validation_context(),
                source_matching_artifact_id=12,
                latency_ms=100,
            )

        self.db.add.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_failed_run_records_failure(self):
        run = make_run()
        self.db.get.return_value = run

        fail_evaluation_draft_run(
            self.db,
            run_id=42,
            reviewer_id=3,
            error_code="MODEL_ERROR",
            latency_ms=100,
        )

        self.assertEqual(run.status, "FAILED")
        self.assertEqual(run.error_code, "MODEL_ERROR")
        self.db.commit.assert_called_once()
        self.db.add.assert_not_called()

    def test_database_failure_rolls_back(self):
        self.db.add.side_effect = RuntimeError(
            "Database unavailable"
        )

        with self.assertRaises(
            EvaluationDraftPersistenceError
        ):
            complete_evaluation_draft_run(
                self.db,
                run_id=42,
                reviewer_id=3,
                application_id=10,
                committee_assignment_id=6,
                draft=make_draft(),
                validation_context=make_validation_context(),
                source_matching_artifact_id=12,
                latency_ms=100,
            )

        self.db.rollback.assert_called_once()

    
    def test_invalid_source_artifact_does_not_save(self):
        with self.assertRaises(
            EvaluationDraftPersistenceError
        ):
            complete_evaluation_draft_run(
                self.db,
                run_id=42,
                reviewer_id=3,
                application_id=10,
                committee_assignment_id=6,
                draft=make_draft(),
                validation_context=make_validation_context(),
                source_matching_artifact_id=0,
                latency_ms=100,
            )

        self.db.add.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_invalid_committee_context_does_not_save(self):
        invalid_context = EvaluationDraftContext(
            application_id=10,
            committee_id=999,
            committee_assignment_id=6,
            active_criteria={
                17: (
                    "RESEARCH_EXPERIENCE",
                    "Research Experience",
                ),
            },
            allowed_evidence=frozenset(),
        )

        with self.assertRaises(
            EvaluationDraftPersistenceError
        ):
            complete_evaluation_draft_run(
                self.db,
                run_id=42,
                reviewer_id=3,
                application_id=10,
                committee_assignment_id=6,
                draft=make_draft(),
                validation_context=invalid_context,
                source_matching_artifact_id=12,
                latency_ms=100,
            )

        self.db.add.assert_not_called()
        self.db.rollback.assert_called_once()

if __name__ == "__main__":
    unittest.main()
