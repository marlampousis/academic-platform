
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.ai.models import AIReviewEvent
from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.services.evaluation_draft_reviewed_service import (
    load_reviewed_evaluation_draft,
)
from app.ai.services.evaluation_draft_version_service import (
    EvaluationDraftHistoryError,
)


MODULE = "app.ai.services.evaluation_draft_reviewed_service"


def make_original_draft():
    return AcademicEvaluationDraft.model_validate({
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 21,
                "criterion_code": "INTERVIEW",
                "criterion_name": "Interview",
                "assessment": (
                    "No interview records submitted."
                ),
                "strengths": [],
                "weaknesses": [
                    "No interview records have been conducted."
                ],
                "missing_information": [
                    "Interview documentation."
                ],
                "evidence_references": [],
                "uncertainty": (
                    "Interview result unknown."
                ),
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })


def make_edit_event(original):
    before = (
        original.criterion_drafts[0]
        .model_dump(mode="json")
    )

    after = dict(before)
    after["assessment"] = (
        "The available records contain no interview "
        "evaluation evidence."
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
    )


class TestReviewedEvaluationService(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        self.original = make_original_draft()

        self.access = SimpleNamespace(
            application_id=10,
            committee_id=7,
            assignment_id=6,
            candidate_user_id=1,
        )

        self.saved = SimpleNamespace(
            artifact_id=13,
            version=1,
            evaluation_draft=self.original,
        )

        patcher = patch(
            MODULE + ".get_saved_evaluation_draft",
            return_value=self.saved,
        )
        self.retrieve = patcher.start()
        self.addCleanup(patcher.stop)

        self.query = Mock()
        self.query.filter.return_value = self.query
        self.query.order_by.return_value = self.query
        self.query.all.return_value = []

        self.db.query.return_value = self.query

    def load(self):
        return load_reviewed_evaluation_draft(
            self.db,
            artifact_id=13,
            access=self.access,
        )

    def test_reads_original_version_without_edits(self):
        result = self.load()

        self.assertEqual(
            result.reviewed.current_version, 1
        )
        self.assertEqual(
            result.reviewed.total_edits, 0
        )

        self.assertEqual(
            result.reviewed.draft.model_dump(mode="json"),
            self.original.model_dump(mode="json"),
        )

        self.retrieve.assert_called_once_with(
            self.db,
            artifact_id=13,
            access=self.access,
        )

    def test_reconstructs_human_reviewed_version(self):
        self.saved.version = 2
        self.query.all.return_value = [
            make_edit_event(self.original)
        ]

        result = self.load()

        self.assertEqual(
            result.reviewed.current_version, 2
        )
        self.assertEqual(
            result.reviewed.total_edits, 1
        )
        self.assertEqual(
            result.reviewed.draft
            .criterion_drafts[0].weaknesses,
            [],
        )

    def test_original_ai_draft_remains_unchanged(self):
        snapshot = self.original.model_dump(
            mode="json"
        )

        self.saved.version = 2
        self.query.all.return_value = [
            make_edit_event(self.original)
        ]

        self.load()

        self.assertEqual(
            self.original.model_dump(mode="json"),
            snapshot,
        )

    def test_rejects_missing_edit_history(self):
        self.saved.version = 2
        self.query.all.return_value = []

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.load()


if __name__ == "__main__":
    unittest.main()
