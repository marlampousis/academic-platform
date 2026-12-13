
import unittest

from copy import deepcopy
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)

from app.ai.services.evaluation_export_service import (
    EXPORT_DISCLAIMER,
    SUMMARY_DISCLAIMER,
    EvaluationExportData,
    build_evaluation_export_data,
)

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccessDenied,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftNotFound,
)

from app.ai.services.evaluation_draft_version_service import (
    EvaluationDraftHistoryError,
)


SERVICE = "app.ai.services.evaluation_export_service"


def make_original_draft():

    return AcademicEvaluationDraft.model_validate({
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "overall_summary": (
            "Original AI summary. Human review required."
        ),
        "requires_human_review": True,
        "criterion_drafts": [
            {
                "criterion_id": 21,
                "criterion_code": "RESEARCH",
                "criterion_name": "Research Experience",
                "assessment": "Original AI assessment.",
                "strengths": [
                    "Academic research experience."
                ],
                "weaknesses": [],
                "missing_information": [
                    "Independent verification."
                ],
                "evidence_references": [
                    {
                        "collection": "publications",
                        "record_id": 31,
                    }
                ],
                "uncertainty": (
                    "Research evidence requires verification."
                ),
            }
        ],
    })


def make_saved_evaluation(version=1):

    return SimpleNamespace(
        artifact_id=13,
        run_id=15,
        application_id=10,
        committee_assignment_id=6,
        source_matching_artifact_id=12,
        provider="gemini",
        model_name="synthetic-test-model",
        status=(
            "IN_REVIEW"
            if version > 1
            else "REVIEW_REQUIRED"
        ),
        version=version,
        evaluation_draft=make_original_draft(),
    )


def make_edit_event(
    saved,
    previous_version=1,
    new_version=2,
):

    before = (
        saved.evaluation_draft.criterion_drafts[0]
        .model_dump(mode="json")
    )

    after = deepcopy(before)

    after["assessment"] = (
        "Human-reviewed research assessment."
    )

    after["strengths"] = [
        "Documented research experience."
    ]

    return SimpleNamespace(
        id=48,
        artifact_id=13,
        reviewer_id=3,
        action="EDIT_CRITERION",
        comment="Clarified academic research evidence.",
        before_json=before,
        after_json={
            "source": "EVALUATION_DRAFT_EDIT",
            "schema_version": 1,
            "criterion_id": 21,
            "previous_version": previous_version,
            "new_version": new_version,
            "criterion": after,
        },
        created_at=datetime(
            2026, 12, 13, 12, 0,
            tzinfo=timezone.utc,
        ),
    )


class TestEvaluationExportService(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.access = MagicMock()

        self.saved = make_saved_evaluation()

        self.events = []

        self.auth_patcher = patch(
            f"{SERVICE}."
            "authorize_committee_matching_access",
            return_value=self.access,
        )

        self.saved_patcher = patch(
            f"{SERVICE}.get_saved_evaluation_draft",
            return_value=self.saved,
        )

        self.authorize = self.auth_patcher.start()
        self.get_saved = self.saved_patcher.start()

        self.addCleanup(self.auth_patcher.stop)
        self.addCleanup(self.saved_patcher.stop)

        self.configure_events([])

    def configure_events(self, events):

        self.events = events

        (
            self.db.query.return_value
            .filter.return_value
            .order_by.return_value
            .all.return_value
        ) = events

    def configure_edited_evaluation(self):

        self.saved = make_saved_evaluation(version=2)

        self.get_saved.return_value = self.saved

        event = make_edit_event(self.saved)

        self.configure_events([event])

        return event

    def build(self, **overrides):

        arguments = {
            "application_id": 10,
            "artifact_id": 13,
            "reviewer_id": 3,
            "reviewer_role": "REVIEWER",
        }

        arguments.update(overrides)

        return build_evaluation_export_data(
            self.db,
            **arguments,
        )

    # ------------------------------------------
    # EXP-01: Authorized reviewer.
    # ------------------------------------------

    def test_authorized_reviewer_can_export(self):

        result = self.build()

        self.assertIsInstance(
            result,
            EvaluationExportData,
        )

        self.authorize.assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
            require_write=False,
        )

        self.get_saved.assert_called_once_with(
            self.db,
            artifact_id=13,
            access=self.access,
        )

        self.assertEqual(result.artifact_id, 13)
        self.assertEqual(result.application_id, 10)
        self.assertEqual(result.committee_id, 7)

        self.assertEqual(
            result.committee_assignment_id,
            6,
        )

        self.assertEqual(
            result.source_matching_artifact_id,
            12,
        )

        self.assertEqual(result.exported_by, 3)

    # ------------------------------------------
    # EXP-02: Unauthorized reviewer.
    # ------------------------------------------

    def test_unauthorized_reviewer_cannot_export(self):

        self.authorize.side_effect = (
            CommitteeMatchingAccessDenied(
                "Access denied"
            )
        )

        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.build()

        self.get_saved.assert_not_called()
        self.db.query.assert_not_called()

    # ------------------------------------------
    # EXP-03: Evaluation without corrections.
    # ------------------------------------------

    def test_original_version_without_edits(self):

        result = self.build()

        self.assertEqual(result.original_version, 1)
        self.assertEqual(result.current_version, 1)
        self.assertEqual(result.total_edits, 0)
        self.assertEqual(result.audit_history, [])

        self.assertEqual(
            result.reviewed_draft
            .criterion_drafts[0].assessment,
            "Original AI assessment.",
        )

    # ------------------------------------------
    # EXP-04: Evaluation with human corrections.
    # ------------------------------------------

    def test_latest_reviewed_content_is_exported(self):

        self.configure_edited_evaluation()

        result = self.build()

        self.assertEqual(result.current_version, 2)
        self.assertEqual(result.total_edits, 1)

        self.assertEqual(
            result.reviewed_draft
            .criterion_drafts[0].assessment,
            "Human-reviewed research assessment.",
        )

        self.assertEqual(
            result.artifact_status,
            "IN_REVIEW",
        )

    # ------------------------------------------
    # EXP-05: Invalid artifact.
    # ------------------------------------------

    def test_missing_artifact_is_rejected(self):

        self.get_saved.side_effect = (
            EvaluationDraftNotFound(
                "Evaluation draft not found"
            )
        )

        with self.assertRaises(
            EvaluationDraftNotFound
        ):
            self.build()

        self.db.query.assert_not_called()

    # ------------------------------------------
    # EXP-06: Inconsistent history.
    # ------------------------------------------

    def test_inconsistent_version_is_rejected(self):

        self.saved = make_saved_evaluation(
            version=2
        )

        self.get_saved.return_value = self.saved

        self.configure_events([])

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.build()

    # ------------------------------------------
    # EXP-07: Original summary preservation.
    # ------------------------------------------

    def test_original_summary_remains_unchanged(self):

        self.configure_edited_evaluation()

        before = (
            self.saved.evaluation_draft
            .model_dump(mode="json")
        )

        result = self.build()

        self.assertEqual(
            result.original_summary,
            before["overall_summary"],
        )

        self.assertEqual(
            result.summary_disclaimer,
            SUMMARY_DISCLAIMER,
        )

        self.assertEqual(
            self.saved.evaluation_draft
            .model_dump(mode="json"),
            before,
        )

    # ------------------------------------------
    # EXP-08: Evidence preservation.
    # ------------------------------------------

    def test_evidence_references_are_preserved(self):

        self.configure_edited_evaluation()

        result = self.build()

        original = (
            self.saved.evaluation_draft
            .criterion_drafts[0]
            .evidence_references
        )

        reviewed = (
            result.reviewed_draft
            .criterion_drafts[0]
            .evidence_references
        )

        self.assertEqual(original, reviewed)

        self.assertEqual(
            reviewed[0].collection,
            "publications",
        )

        self.assertEqual(
            reviewed[0].record_id,
            31,
        )

    # ------------------------------------------
    # EXP-09: Audit history.
    # ------------------------------------------

    def test_audit_history_contains_edit_metadata(self):

        event = self.configure_edited_evaluation()

        result = self.build()

        self.assertEqual(
            len(result.audit_history),
            1,
        )

        history = result.audit_history[0]

        self.assertEqual(history["event_id"], 48)
        self.assertEqual(history["artifact_id"], 13)
        self.assertEqual(history["reviewer_id"], 3)
        self.assertEqual(history["criterion_id"], 21)

        self.assertEqual(
            history["previous_version"],
            1,
        )

        self.assertEqual(
            history["new_version"],
            2,
        )

        self.assertEqual(
            history["reason"],
            event.comment,
        )

        self.assertEqual(
            history["before_json"],
            event.before_json,
        )

        self.assertEqual(
            history["after_json"],
            event.after_json["criterion"],
        )

        self.assertEqual(
            history["created_at"],
            event.created_at.isoformat(),
        )

    # ------------------------------------------
    # EXP-10: Read-only service.
    # ------------------------------------------

    def test_export_does_not_write_to_database(self):

        self.configure_edited_evaluation()

        self.build()

        self.db.add.assert_not_called()
        self.db.add_all.assert_not_called()
        self.db.delete.assert_not_called()
        self.db.flush.assert_not_called()
        self.db.commit.assert_not_called()

        self.db.query.assert_called_once()

    # ------------------------------------------
    # EXP-11: Advisory disclaimer.
    # ------------------------------------------

    def test_export_contains_advisory_disclaimer(self):

        result = self.build()

        self.assertTrue(
            result.requires_human_review
        )

        self.assertEqual(
            result.disclaimer,
            EXPORT_DISCLAIMER,
        )

        self.assertIn(
            "official committee evaluation",
            result.disclaimer,
        )

    # ------------------------------------------
    # EXP-12: Ignore unrelated feedback.
    # ------------------------------------------

    def test_unrelated_feedback_is_excluded(self):

        edit = self.configure_edited_evaluation()

        feedback = SimpleNamespace(
            id=47,
            artifact_id=13,
            reviewer_id=3,
            action="COMMENT",
            comment="Unrelated committee feedback.",
            before_json=None,
            after_json={
                "source": "MATCHING_FEEDBACK"
            },
            created_at=datetime(
                2026, 12, 13, 11, 0,
                tzinfo=timezone.utc,
            ),
        )

        self.configure_events([
            feedback,
            edit,
        ])

        result = self.build()

        self.assertEqual(result.total_edits, 1)

        self.assertEqual(
            len(result.audit_history),
            1,
        )

        self.assertEqual(
            result.audit_history[0]["event_id"],
            48,
        )

    # ------------------------------------------
    # EXP-13: Reject invalid identifiers.
    # ------------------------------------------

    def test_invalid_identifiers_are_rejected(self):

        for field in (
            "application_id",
            "artifact_id",
            "reviewer_id",
        ):

            with self.subTest(field=field):

                with self.assertRaises(ValueError):

                    self.build(**{field: 0})

        self.authorize.assert_not_called()
        self.get_saved.assert_not_called()

    # ------------------------------------------
    # EXP-14: Protected evidence cannot change.
    # ------------------------------------------

    def test_modified_evidence_history_is_rejected(self):

        event = self.configure_edited_evaluation()

        event.after_json["criterion"][
            "evidence_references"
        ][0]["record_id"] = 999

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.build()

    # ------------------------------------------
    # EXP-15: Export snapshot independence.
    # ------------------------------------------

    def test_export_snapshot_does_not_mutate_source(self):

        event = self.configure_edited_evaluation()

        result = self.build()

        result.reviewed_draft.criterion_drafts[
            0
        ].assessment = "Changed export object."

        result.audit_history[0]["after_json"][
            "assessment"
        ] = "Changed exported history."

        self.assertEqual(
            self.saved.evaluation_draft
            .criterion_drafts[0].assessment,
            "Original AI assessment.",
        )

        self.assertEqual(
            event.after_json["criterion"][
                "assessment"
            ],
            "Human-reviewed research assessment.",
        )

    # ------------------------------------------
    # EXP-16: Export timestamp and provenance.
    # ------------------------------------------

    def test_export_timestamp_and_model_provenance(self):

        result = self.build()

        timestamp = datetime.fromisoformat(
            result.exported_at
        )

        self.assertIsNotNone(
            timestamp.tzinfo
        )

        self.assertEqual(result.run_id, 15)
        self.assertEqual(result.provider, "gemini")

        self.assertEqual(
            result.model_name,
            "synthetic-test-model",
        )


if __name__ == "__main__":
    unittest.main()
