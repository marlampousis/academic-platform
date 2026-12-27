
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.ai.services.evaluation_draft_review_context_service import (
    EvaluationDraftReviewContextError,
    build_evaluation_draft_review_context,
)


MODULE = (
    "app.ai.services."
    "evaluation_draft_review_context_service"
)


def make_authorized():
    return SimpleNamespace(
        validation=SimpleNamespace(
            application_id=10,
        ),
        application=SimpleNamespace(
            user_id=1,
            candidate=SimpleNamespace(profile_id=2),
            position=SimpleNamespace(position_id=18),
        ),
    )


def make_report(
    artifact_id=12,
    application_id=10,
    profile_id=2,
    position_id=18,
):
    return SimpleNamespace(
        artifact_id=artifact_id,
        matching_draft=SimpleNamespace(
            application_id=application_id,
            profile_id=profile_id,
            position_id=position_id,
        ),
        requirements=SimpleNamespace(
            position_id=position_id,
        ),
    )


class TestEvaluationDraftReviewContext(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

        patches = {
            "build_authorized_evaluation_draft_context":
                make_authorized(),
            "list_saved_matching_reports": [
                {"artifact_id": 12, "application_id": 10}
            ],
            "get_saved_matching_report":
                make_report(),
            "list_committee_review_history": [
                {
                    "event_id": 46,
                    "artifact_id": 12,
                    "action": "AGREE",
                    "review_scope": "FULL_REPORT",
                    "requirement_id": None,
                },
                {
                    "event_id": 47,
                    "artifact_id": 12,
                    "action": "DISAGREE",
                    "review_scope": "REQUIREMENT",
                    "requirement_id": "REQ-002",
                },
            ],
        }

        self.mocks = {}

        for name, result in patches.items():
            patcher = patch(
                MODULE + "." + name,
                return_value=result,
            )
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)

    def build(self):
        return build_evaluation_draft_review_context(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
        )

    def test_preview_cannot_supply_committee_evidence(self):
        preview = make_report()
        preview.citations = SimpleNamespace(source="DRAFT_AT_MATCH")
        self.mocks["get_saved_matching_report"].return_value = preview
        with self.assertRaises(EvaluationDraftReviewContextError):
            self.build()
        self.mocks["list_committee_review_history"].assert_not_called()

    def test_builds_matching_context(self):
        result = self.build()

        self.assertEqual(
            result.matching_report.artifact_id,
            12,
        )
        self.assertEqual(len(result.review_history), 2)

    def test_authorizes_before_listing_reports(self):
        self.build()

        auth = self.mocks[
            "build_authorized_evaluation_draft_context"
        ]

        auth.assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
        )

    def test_denied_reviewer_cannot_read_matching(self):
        self.mocks[
            "build_authorized_evaluation_draft_context"
        ].side_effect = PermissionError("Denied")

        with self.assertRaises(PermissionError):
            self.build()

        self.mocks[
            "list_saved_matching_reports"
        ].assert_not_called()

    def test_rejects_matching_from_other_application(self):
        self.mocks[
            "get_saved_matching_report"
        ].return_value = make_report(application_id=99)

        with self.assertRaises(
            EvaluationDraftReviewContextError
        ):
            self.build()

    def test_rejects_wrong_candidate_profile(self):
        self.mocks[
            "get_saved_matching_report"
        ].return_value = make_report(profile_id=999)

        with self.assertRaises(
            EvaluationDraftReviewContextError
        ):
            self.build()

    def test_rejects_missing_matching_report(self):
        self.mocks[
            "list_saved_matching_reports"
        ].return_value = []

        with self.assertRaises(
            EvaluationDraftReviewContextError
        ):
            self.build()

    def test_preserves_requirement_disagreement(self):
        result = self.build()

        disagreements = [
            event
            for event in result.review_history
            if event["action"] == "DISAGREE"
        ]

        self.assertEqual(len(disagreements), 1)
        self.assertEqual(
            disagreements[0]["requirement_id"],
            "REQ-002",
        )

    def test_review_history_uses_selected_artifact(self):
        self.build()

        self.mocks[
            "list_committee_review_history"
        ].assert_called_once_with(
            self.db,
            artifact_id=12,
        )

    def test_skips_invalid_newest_report(self):
        from app.ai.services.matching_retrieval_service import (
            MatchingArtifactInvalid,
        )

        self.mocks[
            "list_saved_matching_reports"
        ].return_value = [
            {"artifact_id": 13, "application_id": 10},
            {"artifact_id": 12, "application_id": 10},
        ]

        def retrieve(db, *, artifact_id, owner_user_id):
            if artifact_id == 13:
                raise MatchingArtifactInvalid(
                    "Corrupted artifact"
                )
            return make_report(artifact_id=12)

        self.mocks[
            "get_saved_matching_report"
        ].side_effect = retrieve

        result = self.build()

        self.assertEqual(
            result.matching_report.artifact_id,
            12,
        )


if __name__ == "__main__":
    unittest.main()
