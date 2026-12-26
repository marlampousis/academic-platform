import unittest
from contextlib import ExitStack

from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.documents.verification_access import eligible_membership


class TestEvidenceAccess(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        _, self.db = stack.enter_context(isolated_api_client())

    def check(self, **overrides):
        args = dict(reviewer_id=self.fx["reviewer_id"], assignment_id=self.fx["assignment_id"],
                    application_id=self.fx["application_id"], allowed_roles=frozenset({"CHAIR"}))
        return eligible_membership(self.db, **{**args, **overrides})

    def test_explicit_role_policy(self):
        self.assertEqual(self.check()["role_in_committee"], "CHAIR")
        self.assertIsNone(self.check(allowed_roles=frozenset()))
        self.assertIsNone(self.check(allowed_roles=frozenset({"MEMBER"})))
        self.db.execute(text("""UPDATE committee_members SET role_in_committee='SECRETARY'
            WHERE committee_id=:committee_id AND user_id=:reviewer_id"""), self.fx)
        self.assertIsNone(self.check())
        self.assertEqual(self.check(allowed_roles=frozenset({"SECRETARY"}))["role_in_committee"],
                         "SECRETARY")

    def test_wrong_assignment_or_actor(self):
        self.assertIsNone(self.check(assignment_id=self.fx["second_id"]))
        for key in ("candidate_id", "other_id", "admin_id"):
            self.assertIsNone(self.check(reviewer_id=self.fx[key]))

    def test_cancellation_revokes_eligibility(self):
        self.assertIsNotNone(self.check())
        self.db.execute(text("UPDATE committee_applications SET status='CANCELLED' WHERE id=:assignment_id"),
                        self.fx)
        self.assertIsNone(self.check())

    def test_inactive_member(self):
        self.db.execute(text("""UPDATE committee_members SET is_active=false
            WHERE committee_id=:committee_id AND user_id=:reviewer_id"""), self.fx)
        self.assertIsNone(self.check())
