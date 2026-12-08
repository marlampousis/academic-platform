
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

# Register all SQLAlchemy models before constructing AIReviewEvent.
from app.main import app  # noqa: F401

from app.ai.models import AIArtifact, AIReviewEvent
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
)
from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccessDenied,
)
from app.ai.services.evaluation_draft_edit_service import (
    save_evaluation_criterion_edit,
)
from app.ai.services.evaluation_draft_edit_validation_service import (
    EvaluationDraftVersionConflict,
)
from app.ai.services.evaluation_draft_version_service import (
    ReviewedEvaluationDraft,
)


MODULE = "app.ai.services.evaluation_draft_edit_service"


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
                "assessment": "No interview records submitted.",
                "strengths": [],
                "weaknesses": [
                    "No interview records have been conducted."
                ],
                "missing_information": [
                    "Interview documentation."
                ],
                "evidence_references": [],
                "uncertainty": "Interview result unknown.",
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })


def make_request():
    return EvaluationCriterionEditRequest(
        criterion_id=21,
        expected_version=1,
        assessment=(
            "The available records contain no interview "
            "evaluation evidence."
        ),
        strengths=[],
        weaknesses=[],
        missing_information=[
            "Interview assessment documentation."
        ],
        uncertainty=(
            "Interview performance cannot be assessed "
            "from the available records."
        ),
        reason="Corrected unsupported AI wording.",
    )


class TestEvaluationDraftEditService(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

        self.artifact = SimpleNamespace(
            id=13,
            version=1,
            status="REVIEW_REQUIRED",
            payload_json={"original": "unchanged"},
        )

        self.original_payload = dict(
            self.artifact.payload_json
        )

        self.access = SimpleNamespace(
            application_id=10,
            committee_id=7,
            assignment_id=6,
            candidate_user_id=1,
        )

        # Simulate SELECT ... FOR UPDATE.
        locked_query = Mock()
        locked_query.filter.return_value = locked_query
        locked_query.with_for_update.return_value = (
            locked_query
        )
        locked_query.one_or_none.return_value = (
            self.artifact
        )

        # Simulate an empty edit history.
        history_query = Mock()
        history_query.filter.return_value = history_query
        history_query.order_by.return_value = (
            history_query
        )
        history_query.all.return_value = []

        self.locked_query = locked_query
        self.history_query = history_query

        def query(model):
            if model is AIArtifact:
                return locked_query

            if model is AIReviewEvent:
                return history_query

            raise AssertionError(
                "Unexpected model query"
            )

        self.db.query.side_effect = query

        # Simulate PostgreSQL assigning an ID
        # to a newly inserted review event.
        def set_event_id(event):
            event.id = 48

        self.db.add.side_effect = set_event_id

        authorization = patch(
            MODULE + ".authorize_committee_matching_access",
            return_value=self.access,
        )
        self.authorize = authorization.start()
        self.addCleanup(authorization.stop)

        retrieval = patch(
            MODULE + ".get_saved_evaluation_draft",
            return_value=SimpleNamespace(
                evaluation_draft=make_draft()
            ),
        )
        self.retrieve = retrieval.start()
        self.addCleanup(retrieval.stop)

    def save(self):
        return save_evaluation_criterion_edit(
            self.db,
            application_id=10,
            artifact_id=13,
            reviewer_id=3,
            reviewer_role="REVIEWER",
            request=make_request(),
        )

    def test_saves_valid_human_correction(self):
        result = self.save()

        self.assertEqual(result.event_id, 48)
        self.assertEqual(result.artifact_id, 13)
        self.assertEqual(result.reviewer_id, 3)
        self.assertEqual(result.criterion_id, 21)
        self.assertEqual(result.previous_version, 1)
        self.assertEqual(result.new_version, 2)

        self.assertEqual(self.artifact.version, 2)
        self.assertEqual(
            self.artifact.status,
            "IN_REVIEW",
        )

        self.db.commit.assert_called_once()
        self.db.rollback.assert_not_called()

    def test_preserves_original_ai_payload(self):
        self.save()

        self.assertEqual(
            self.artifact.payload_json,
            self.original_payload,
        )

    def test_appends_correct_audit_event(self):
        self.save()

        event = self.db.add.call_args.args[0]

        self.assertIsInstance(event, AIReviewEvent)
        self.assertEqual(event.artifact_id, 13)
        self.assertEqual(event.reviewer_id, 3)

        self.assertEqual(
            event.action,
            "EDIT_CRITERION",
        )

        self.assertEqual(
            event.after_json["source"],
            "EVALUATION_DRAFT_EDIT",
        )

        self.assertEqual(
            event.after_json["schema_version"],
            1,
        )

        self.assertEqual(
            event.after_json["criterion_id"],
            21,
        )

        self.assertEqual(
            event.after_json["previous_version"],
            1,
        )

        self.assertEqual(
            event.after_json["new_version"],
            2,
        )

        self.assertEqual(
            event.after_json["criterion"]["weaknesses"],
            [],
        )

        self.assertEqual(
            event.comment,
            "Corrected unsupported AI wording.",
        )

        self.assertIsNotNone(event.before_json)

        self.assertEqual(
            event.before_json["criterion_id"],
            21,
        )

        self.assertEqual(
            event.before_json["weaknesses"],
            [
                "No interview records have been conducted."
            ],
        )

    def test_locks_before_loading_edit_history(self):
        self.save()

        self.locked_query.with_for_update.assert_called_once()
        self.history_query.all.assert_called_once()
        self.authorize.assert_called_once()

    def test_rejects_stale_version(self):
        # Another reviewer has already saved version 2.
        self.artifact.version = 2

        # Reconstruction is tested separately.
        # Return a valid reconstructed version 2 so
        # this test isolates optimistic concurrency.
        reconstructed = ReviewedEvaluationDraft(
            draft=make_draft(),
            original_version=1,
            current_version=2,
            total_edits=1,
        )

        with patch(
            MODULE + ".reconstruct_reviewed_evaluation_draft",
            return_value=reconstructed,
        ) as reconstruct:
            with self.assertRaises(
                EvaluationDraftVersionConflict
            ):
                self.save()

        reconstruct.assert_called_once()

        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_unauthorized_reviewer_cannot_edit(self):
        self.authorize.side_effect = (
            CommitteeMatchingAccessDenied()
        )

        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.save()

        self.db.query.assert_not_called()
        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_database_failure_rolls_back(self):
        self.db.flush.side_effect = RuntimeError(
            "Simulated database error"
        )

        with self.assertRaises(RuntimeError):
            self.save()

        self.db.rollback.assert_called_once()
        self.db.commit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
