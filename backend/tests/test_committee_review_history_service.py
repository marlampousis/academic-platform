
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

# Initialize the SQLAlchemy model registry.
from app.main import app  # noqa: F401

from app.ai.models import AIReviewEvent
from app.ai.services.committee_review_history_service import (
    list_committee_review_history,
)


def make_event(
    event_id,
    *,
    action="AGREE",
    scope="FULL_REPORT",
    requirement_id=None,
    source="COMMITTEE_REVIEW",
    schema_version=1,
    metadata_override=None,
):
    metadata = {
        "source": source,
        "schema_version": schema_version,
        "review_scope": scope,
        "requirement_id": requirement_id,
    }

    if metadata_override is not None:
        metadata = metadata_override

    return SimpleNamespace(
        id=event_id,
        artifact_id=9,
        reviewer_id=8,
        action=action,
        comment="Human review comment",
        after_json=metadata,
        created_at=datetime(2026, 11, 29, 12, event_id),
    )


class TestCommitteeReviewHistoryService(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

        self.query = self.db.query.return_value
        self.filtered = self.query.filter.return_value
        self.ordered = self.filtered.order_by.return_value

    def load_history(self, events):
        self.ordered.all.return_value = events

        return list_committee_review_history(
            self.db,
            artifact_id=9,
        )

    def test_valid_committee_reviews_are_returned(self):
        events = [
            make_event(1),
            make_event(
                2,
                action="DISAGREE",
                scope="REQUIREMENT",
                requirement_id="REQ-002",
            ),
        ]

        history = self.load_history(events)

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["event_id"], 1)
        self.assertEqual(history[1]["event_id"], 2)

        self.assertEqual(
            history[1]["requirement_id"],
            "REQ-002",
        )

        self.db.query.assert_called_once_with(AIReviewEvent)

    def test_empty_history_returns_empty_list(self):
        history = self.load_history([])

        self.assertEqual(history, [])

    def test_unrelated_ai_events_are_excluded(self):
        events = [
            make_event(1, source="CV_EXTRACTION"),
            make_event(2),
        ]

        history = self.load_history(events)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["event_id"], 2)

    def test_invalid_audit_metadata_is_excluded(self):
        events = [
            make_event(1, metadata_override=None),
            make_event(2, schema_version=99),
            make_event(3, action="UNKNOWN_ACTION"),
            make_event(4),
        ]

        # Explicitly simulate a legacy event with no metadata.
        events[0].after_json = None

        history = self.load_history(events)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["event_id"], 4)

    def test_invalid_requirement_scope_is_excluded(self):
        events = [
            make_event(
                1,
                scope="REQUIREMENT",
                requirement_id=None,
            ),
            make_event(
                2,
                scope="FULL_REPORT",
                requirement_id="REQ-002",
            ),
            make_event(
                3,
                scope="REQUIREMENT",
                requirement_id="REQ-001",
            ),
        ]

        history = self.load_history(events)

        self.assertEqual(len(history), 1)
        self.assertEqual(
            history[0]["requirement_id"],
            "REQ-001",
        )

    def test_invalid_artifact_id_is_rejected(self):
        with self.assertRaises(ValueError):
            list_committee_review_history(
                self.db,
                artifact_id=0,
            )

        self.db.query.assert_not_called()

    def test_service_is_read_only(self):
        self.load_history([make_event(1)])

        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()
        self.db.delete.assert_not_called()
        self.db.flush.assert_not_called()

    def test_chronological_order_is_requested(self):
        self.load_history([make_event(1)])

        order_args = self.filtered.order_by.call_args.args

        self.assertEqual(len(order_args), 2)
        self.assertIn("created_at", str(order_args[0]))
        self.assertIn("id", str(order_args[1]))


if __name__ == "__main__":
    unittest.main()
