
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.ai.services.evaluation_draft_context_service import (
    EvaluationDraftContextError,
    build_authorized_evaluation_draft_context,
)


MODULE = (
    "app.ai.services."
    "evaluation_draft_context_service"
)


def make_access():
    return SimpleNamespace(
        committee_id=7,
        application_id=10,
        reviewer_id=3,
        assignment_id=6,
        candidate_user_id=1,
    )


def make_application():
    return SimpleNamespace(
        application_id=10,
        user_id=1,
        candidate=SimpleNamespace(
            profile_id=2,
            user_id=1,
        ),
        position=SimpleNamespace(position_id=18),
    )


class TestEvaluationDraftContextService(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        self.enterContext(patch(MODULE + ".load_assessment_evidence", return_value={"summaries": []}))

        self.authorization = patch(
            MODULE + ".authorize_committee_matching_access",
            return_value=make_access(),
        )
        self.application_loader = patch(
            MODULE + ".get_application_matching_context",
            return_value=make_application(),
        )
        self.criteria_loader = patch(
            MODULE + ".load_active_evaluation_criteria",
            return_value={
                101: ("RESEARCH", "Research Experience"),
            },
        )
        self.evidence_loader = patch(
            MODULE + ".load_allowed_evidence_references",
            return_value=frozenset({
                ("research_projects", 2),
            }),
        )

        self.auth = self.authorization.start()
        self.app_loader = self.application_loader.start()
        self.criteria = self.criteria_loader.start()
        self.evidence = self.evidence_loader.start()

        self.addCleanup(self.authorization.stop)
        self.addCleanup(self.application_loader.stop)
        self.addCleanup(self.criteria_loader.stop)
        self.addCleanup(self.evidence_loader.stop)

    def build(self, application_id=10, reviewer_id=3):
        return build_authorized_evaluation_draft_context(
            self.db,
            application_id=application_id,
            reviewer_id=reviewer_id,
            reviewer_role="REVIEWER",
        )

    def test_builds_authorized_context(self):
        result = self.build()

        self.assertEqual(result.reviewer_id, 3)
        self.assertEqual(result.validation.application_id, 10)
        self.assertEqual(result.validation.committee_id, 7)
        self.assertEqual(
            result.validation.committee_assignment_id,
            6,
        )
        self.assertIn(
            101,
            result.validation.active_criteria,
        )
        self.assertIn(
            ("research_projects", 2),
            result.validation.allowed_evidence,
        )

    def test_authorization_happens_first(self):
        self.build()

        self.auth.assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
            require_write=True,
        )

    def test_denied_reviewer_cannot_load_candidate(self):
        self.auth.side_effect = PermissionError(
            "Not authorized"
        )

        with self.assertRaises(PermissionError):
            self.build()

        self.app_loader.assert_not_called()
        self.criteria.assert_not_called()
        self.evidence.assert_not_called()

    def test_candidate_user_mismatch_rejected(self):
        application = make_application()
        application.user_id = 999

        self.app_loader.return_value = application

        with self.assertRaises(
            EvaluationDraftContextError
        ):
            self.build()

    def test_candidate_context_mismatch_rejected(self):
        application = make_application()
        application.candidate.user_id = 999

        self.app_loader.return_value = application

        with self.assertRaises(
            EvaluationDraftContextError
        ):
            self.build()

    def test_invalid_application_id_rejected(self):
        with self.assertRaises(
            EvaluationDraftContextError
        ):
            self.build(application_id=0)

        self.auth.assert_not_called()

    def test_loaders_receive_correct_identifiers(self):
        self.build()

        self.app_loader.assert_called_once_with(
            self.db,
            application_id=10,
        )
        self.criteria.assert_called_once_with(
            self.db,
            committee_id=7,
        )
        self.evidence.assert_called_once_with(
            make_application().candidate,
            expected_user_id=1,
            expected_profile_id=2,
        )


if __name__ == "__main__":
    unittest.main()
