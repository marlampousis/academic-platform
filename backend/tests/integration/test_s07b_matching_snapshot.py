"""Use submitted data for matching without invoking a provider."""
import unittest
from uuid import uuid4

import test_s07b_verification_target as targets
from app.ai.services.application_matching_context_service import get_application_matching_context
from app.ai.services.submitted_candidate import SubmittedEvidenceUnavailable
from app.ai.services.review_summary_service import link_summary
from app.core.security import create_access_token


class TestMatchingSnapshot(unittest.TestCase):
    execute = targets.TestVerificationTarget.execute
    document = targets.TestVerificationTarget.document
    attach = targets.TestVerificationTarget.attach
    freeze = targets.TestVerificationTarget.freeze

    def setUp(self):
        targets.TestVerificationTarget.setUp(self)
        self.url = f"/documents/reviews/{self.assignment}/{self.app}/degree/{self.degree}/{self.two}"

    def candidate(self):
        return get_application_matching_context(self.db, application_id=self.app).candidate

    def summary(self):
        return link_summary(self.db, reviewer_id=self.reviewer, assignment_id=self.assignment,
                            application_id=self.app, kind="degree", credential_id=self.degree,
                            document_id=self.two)

    def decide(self, uid, version, status):
        payload = {"status": status}
        if status == "REJECTED":
            payload["rejection_reason"] = "Private reason"
        response = self.client.post(self.url, params={"expected_version": version}, json=payload,
                                    headers={"Authorization": "Bearer " + create_access_token(str(uid))})
        self.assertEqual(response.status_code, 201, response.text)

    def test_draft_changes_until_submission_only(self):
        self.assertEqual(self.candidate().degrees[0].title, "Οικονομικά")
        self.execute("UPDATE degrees SET title='Submitted' WHERE id=:g", g=self.degree)
        self.assertEqual(self.candidate().degrees[0].title, "Submitted")
        self.freeze()
        self.execute("UPDATE degrees SET title='Later' WHERE id=:g", g=self.degree)
        self.db.expire_all()
        self.assertEqual(self.candidate().degrees[0].title, "Submitted")

    def test_legacy_application_requires_review(self):
        self.freeze(legacy=True)
        with self.assertRaises(SubmittedEvidenceUnavailable):
            self.candidate()

    def test_latest_findings_and_inactive_members(self):
        self.freeze()
        self.assertEqual(self.summary()["status"], "PENDING")
        uid = self.execute("""
            INSERT INTO users (first_name,last_name,email,hashed_password,role_id)
            SELECT 'Test','Second',:email,'disabled',role_id FROM users WHERE id=:u RETURNING id
        """, email=f"summary-{uuid4().hex}@example.org", u=self.reviewer).scalar_one()
        self.execute("""
            INSERT INTO committee_members (committee_id,user_id,role_in_committee,is_active,joined_at)
            SELECT committee_id,:u,'SECRETARY',true,now() FROM committee_applications WHERE id=:a
        """, u=uid, a=self.assignment)
        self.db.commit()
        self.decide(self.reviewer, 0, "VERIFIED")
        self.assertEqual(self.summary()["status"], "PARTIALLY_REVIEWED")
        self.decide(uid, 0, "REJECTED")
        self.assertEqual(self.summary()["status"], "CONFLICTING")
        self.decide(uid, 1, "VERIFIED")
        self.assertEqual(self.summary()["status"], "VERIFIED")
        self.decide(uid, 2, "REJECTED")
        self.execute("UPDATE committee_members SET is_active=false WHERE user_id=:u", u=uid)
        self.assertEqual(self.summary(), dict(kind="degree", credential_id=self.degree,
                                              document_id=self.two, status="VERIFIED"))

    def test_cancelled_assignment_returns_no_summary(self):
        self.freeze()
        self.execute("UPDATE committee_applications SET status='CANCELLED' WHERE id=:a", a=self.assignment)
        self.assertIsNone(self.summary())
