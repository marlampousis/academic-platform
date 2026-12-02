
import unittest
from unittest.mock import Mock
from app.main import app
from app.ai.models import AIReviewEvent
from app.ai.schemas.committee_review import (
    CommitteeReviewRequest,
)
from app.ai.services.committee_review_service import (
    create_committee_review_event,
)

class TestCommitteeReviewService(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

    def create_review(
        self,
        *,
        action="AGREE",
        comment=None,
        requirement_id=None,
    ):
        request = CommitteeReviewRequest(
            action=action,
            comment=comment,
            requirement_id=requirement_id,
        )

        event = create_committee_review_event(
            self.db,
            artifact_id=9,
            reviewer_id=8,
            request=request,
        )

        return event

    def test_full_report_review_creates_audit_event(self):
        event = self.create_review(
            action="AGREE",
            comment="The AI assessment is supported.",
        )

        self.assertIsInstance(event, AIReviewEvent)
        self.assertEqual(event.artifact_id, 9)
        self.assertEqual(event.reviewer_id, 8)
        self.assertEqual(event.action, "AGREE")

        self.assertEqual(
            event.comment,
            "The AI assessment is supported.",
        )

        self.assertEqual(
            event.after_json["review_scope"],
            "FULL_REPORT",
        )

        self.assertIsNone(
            event.after_json["requirement_id"]
        )

        self.db.add.assert_called_once_with(event)
        self.db.flush.assert_called_once()
        self.db.refresh.assert_called_once_with(event)

    def test_requirement_feedback_is_preserved(self):
        event = self.create_review(
            action="DISAGREE",
            comment="The publication evidence is insufficient.",
            requirement_id="REQ-002",
        )

        self.assertEqual(event.action, "DISAGREE")

        self.assertEqual(
            event.after_json["review_scope"],
            "REQUIREMENT",
        )

        self.assertEqual(
            event.after_json["requirement_id"],
            "REQ-002",
        )

        self.assertEqual(
            event.after_json["source"],
            "COMMITTEE_REVIEW",
        )

        self.assertEqual(
            event.after_json["schema_version"],
            1,
        )

    def test_clarification_request_preserves_comment(self):
        event = self.create_review(
            action="REQUEST_CLARIFICATION",
            comment="Please verify the teaching experience.",
            requirement_id="REQ-003",
        )

        self.assertEqual(
            event.action,
            "REQUEST_CLARIFICATION",
        )

        self.assertEqual(
            event.comment,
            "Please verify the teaching experience.",
        )

    def test_service_does_not_commit(self):
        self.create_review()

        self.db.commit.assert_not_called()
        self.db.rollback.assert_not_called()

    def test_service_does_not_update_artifact(self):
        event = self.create_review()

        self.assertEqual(event.before_json, None)

        # The service only stages a new audit event.
        self.db.add.assert_called_once()
        self.db.delete.assert_not_called()

        self.assertEqual(
            self.db.add.call_args.args[0],
            event,
        )


if __name__ == "__main__":
    unittest.main()
