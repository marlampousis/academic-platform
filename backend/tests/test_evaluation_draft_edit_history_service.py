
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.main import app  # noqa: F401

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.evaluation_draft_edit_history_service import (
    load_evaluation_draft_edit_history,
)
from app.ai.services.evaluation_draft_version_service import (
    EvaluationDraftHistoryError,
)


MODULE = (
    "app.ai.services."
    "evaluation_draft_edit_history_service"
)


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


def make_event(draft):
    before = draft.criterion_drafts[0].model_dump(
        mode="json"
    )

    after = dict(before)
    after["assessment"] = (
        "Interview evidence is unavailable "
        "in the provided records."
    )
    after["weaknesses"] = []

    return SimpleNamespace(
        id=48,
        artifact_id=13,
        reviewer_id=3,
        action="EDIT_CRITERION",
        comment="Corrected unsupported AI wording.",
        before_json=before,
        after_json={
            "source": "EVALUATION_DRAFT_EDIT",
            "schema_version": 1,
            "criterion_id": 21,
            "previous_version": 1,
            "new_version": 2,
            "criterion": after,
        },
        created_at=datetime(
            2026, 12, 8, 15, 0,
            tzinfo=timezone.utc,
        ),
    )


class TestEvaluationDraftEditHistoryService(
    unittest.TestCase
):

    def setUp(self):
        self.db = Mock()
        self.draft = make_draft()
        self.access = SimpleNamespace(
            application_id=10,
            committee_id=7,
            assignment_id=6,
        )
        self.saved = SimpleNamespace(
            version=1,
            evaluation_draft=self.draft,
        )

        retrieval = patch(
            MODULE + ".get_saved_evaluation_draft",
            return_value=self.saved,
        )
        self.retrieve = retrieval.start()
        self.addCleanup(retrieval.stop)

        self.query = Mock()
        self.query.filter.return_value = self.query
        self.query.order_by.return_value = self.query
        self.query.all.return_value = []
        self.db.query.return_value = self.query

    def load(self):
        return load_evaluation_draft_edit_history(
            self.db,
            artifact_id=13,
            access=self.access,
        )

    def test_empty_history_version_one(self):
        result = self.load()

        self.assertEqual(result.current_version, 1)
        self.assertEqual(result.total_edits, 0)
        self.assertEqual(result.events, [])

    def test_returns_human_edit_snapshots(self):
        self.saved.version = 2
        self.query.all.return_value = [
            make_event(self.draft)
        ]

        result = self.load()

        self.assertEqual(result.current_version, 2)
        self.assertEqual(result.total_edits, 1)
        self.assertEqual(len(result.events), 1)

        edit = result.events[0]

        self.assertEqual(edit["event_id"], 48)
        self.assertEqual(edit["reviewer_id"], 3)
        self.assertEqual(edit["criterion_id"], 21)
        self.assertEqual(edit["previous_version"], 1)
        self.assertEqual(edit["new_version"], 2)

        self.assertEqual(
            edit["after_json"]["weaknesses"],
            [],
        )
        self.assertEqual(
            edit["before_json"]["weaknesses"],
            ["No interview records have been conducted."],
        )

    def test_excludes_s05_committee_feedback(self):
        feedback = SimpleNamespace(
            action="AGREE",
            before_json=None,
            after_json={
                "source": "COMMITTEE_REVIEW",
                "schema_version": 1,
            },
        )

        self.query.all.return_value = [feedback]

        result = self.load()

        self.assertEqual(result.events, [])
        self.assertEqual(result.total_edits, 0)

    def test_rejects_missing_version_event(self):
        self.saved.version = 2

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.load()

    def test_original_draft_is_unchanged(self):
        snapshot = self.draft.model_dump(mode="json")

        self.saved.version = 2
        self.query.all.return_value = [
            make_event(self.draft)
        ]

        self.load()

        self.assertEqual(
            self.draft.model_dump(mode="json"),
            snapshot,
        )


if __name__ == "__main__":
    unittest.main()