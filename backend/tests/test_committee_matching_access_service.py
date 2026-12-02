
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.applications.models import Application
from app.evaluation_committees.models import (
    EvaluationCommittee,
)
from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccessDenied,
    authorize_committee_matching_access,
)


MODULE = (
    "app.ai.services.committee_matching_access_service"
)


class TestCommitteeMatchingAccess(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

        self.assignment = SimpleNamespace(
            id=25,
            committee_id=10,
            application_id=11,
            status="IN_EVALUATION",
        )

        self.committee = SimpleNamespace(
            id=10,
            position_id=18,
            status="ACTIVE",
        )

        self.membership = SimpleNamespace(
            user_id=8,
            is_active=True,
            role_in_committee="MEMBER",
        )

        self.application = SimpleNamespace(
            id=11,
            position_id=18,
            user_id=5,
            status="ELIGIBLE",
        )

        def database_get(model, object_id):
            if model is EvaluationCommittee:
                return self.committee
            if model is Application:
                return self.application
            return None

        self.db.get.side_effect = database_get

        self.assignment_patch = patch(
            MODULE + ".get_assignment_by_application",
            return_value=self.assignment,
        )
        self.membership_patch = patch(
            MODULE + ".get_committee_member_by_user",
            return_value=self.membership,
        )

        self.mock_assignment = self.assignment_patch.start()
        self.mock_membership = self.membership_patch.start()

        self.addCleanup(self.assignment_patch.stop)
        self.addCleanup(self.membership_patch.stop)

    def authorize(self, role="REVIEWER", require_write=False):
        return authorize_committee_matching_access(
            self.db,
            application_id=11,
            reviewer_id=8,
            reviewer_role=role,
            require_write=require_write,
        )

    def assert_denied(self):
        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.authorize()

    def test_active_assigned_reviewer_allowed(self):
        result = self.authorize()

        self.assertEqual(result.committee_id, 10)
        self.assertEqual(result.application_id, 11)
        self.assertEqual(result.reviewer_id, 8)
        self.assertEqual(result.assignment_id, 25)
        self.assertEqual(result.candidate_user_id, 5)

        self.mock_membership.assert_called_once_with(
            self.db,
            committee_id=10,
            user_id=8,
        )

        self.db.commit.assert_not_called()

    def test_candidate_denied(self):
        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.authorize(role="CANDIDATE")

        self.mock_assignment.assert_not_called()

    def test_unassigned_application_denied(self):
        self.mock_assignment.return_value = None
        self.assert_denied()

    def test_inactive_reviewer_denied(self):
        self.membership.is_active = False
        self.assert_denied()

    def test_other_committee_reviewer_denied(self):
        self.mock_membership.return_value = None
        self.assert_denied()

    def test_inactive_committee_denied(self):
        self.committee.status = "CANCELLED"
        self.assert_denied()

    def test_cancelled_assignment_denied(self):
        self.assignment.status = "CANCELLED"
        self.assert_denied()

    def test_position_mismatch_denied(self):
        self.application.position_id = 999
        self.assert_denied()

    def test_secretary_role_denied(self):
        self.membership.role_in_committee = "SECRETARY"
        self.assert_denied()

    def test_no_database_writes(self):
        self.authorize()

        self.db.add.assert_not_called()
        self.db.delete.assert_not_called()
        self.db.commit.assert_not_called()


    def test_completed_assignment_can_be_read(self):
        self.assignment.status = "COMPLETED"

        access = self.authorize()

        self.assertEqual(
            access.assignment_status,
            "COMPLETED",
        )

    def test_completed_committee_history_can_be_read(self):
        self.assignment.status = "COMPLETED"
        self.committee.status = "COMPLETED"

        access = self.authorize()

        self.assertEqual(
            access.committee_status,
            "COMPLETED",
        )

    def test_completed_assignment_cannot_be_modified(self):
        self.assignment.status = "COMPLETED"

        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.authorize(require_write=True)

    def test_completed_committee_cannot_submit_feedback(self):
        self.assignment.status = "COMPLETED"
        self.committee.status = "COMPLETED"

        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.authorize(require_write=True)

    def test_assigned_application_cannot_submit_feedback(self):
        self.assignment.status = "ASSIGNED"

        with self.assertRaises(
            CommitteeMatchingAccessDenied
        ):
            self.authorize(require_write=True)

    def test_active_evaluation_can_submit_feedback(self):
        access = self.authorize(require_write=True)

        self.assertEqual(
            access.assignment_status,
            "IN_EVALUATION",
        )
        self.assertEqual(
            access.committee_status,
            "ACTIVE",
        )

if __name__ == "__main__":
    unittest.main()
