"""HTTP verification of immutable evidence against isolated PostgreSQL records."""
import unittest
from uuid import uuid4
from sqlalchemy.exc import IntegrityError

import test_s07b_verification_target as targets
from app.core.security import create_access_token


class TestEvidenceReviews(unittest.TestCase):
    execute = targets.TestVerificationTarget.execute
    document = targets.TestVerificationTarget.document
    attach = targets.TestVerificationTarget.attach
    freeze = targets.TestVerificationTarget.freeze

    def setUp(self):
        targets.TestVerificationTarget.setUp(self)
        self.freeze()
        self.url = f"/documents/reviews/{self.assignment}/{self.app}/degree/{self.degree}/{self.two}"
        self.headers = self.auth(self.reviewer)

    def auth(self, uid):
        return {"Authorization": "Bearer " + create_access_token(str(uid))}

    def post(self, version=0, **values):
        return self.client.post(self.url, headers=self.headers, params={"expected_version": version},
                                json={"status": "VERIFIED", **values})

    def count(self):
        return self.execute("SELECT count(*) FROM evidence_reviews WHERE application_id=:a",
                            a=self.app).scalar_one()

    def test_chair_history_and_stale_version(self):
        initial = self.client.get(self.url, headers=self.headers)
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertEqual(initial.json()["status"], "PENDING")
        reason = "Το έγγραφο δεν αντιστοιχεί στον τίτλο."
        first = self.post(status="REJECTED", rejection_reason=reason)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["reviewer_id"], self.reviewer)
        self.assertTrue(first.json()["recorded_at"])
        self.assertEqual(self.post().status_code, 409)
        self.assertEqual(self.post(1).status_code, 201)
        rows = self.client.get(self.url, headers=self.headers).json()["history"]
        self.assertEqual([r["version"] for r in rows], [2, 1])
        self.assertEqual(rows[1]["rejection_reason"], reason)

    def test_member_and_secretary_authority(self):
        for version, role in enumerate(("MEMBER", "SECRETARY")):
            self.execute("""UPDATE committee_members SET role_in_committee=:role
                WHERE user_id=:u AND committee_id=(SELECT committee_id FROM committee_applications
                WHERE id=:a)""", role=role, u=self.reviewer, a=self.assignment)
            self.db.commit()
            response = self.post(version)
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(response.json()["role_in_committee"], role)

    def test_denied_actors_and_forged_metadata(self):
        for headers in ({}, self.auth(self.owner), self.auth(self.other)):
            self.assertIn(self.client.get(self.url + "/file", headers=headers).status_code, (401, 403))
            response = self.client.post(self.url + "?expected_version=0", headers=headers,
                                        json={"status": "VERIFIED"})
            self.assertIn(response.status_code, (401, 403))
        self.assertEqual(self.post(reviewer_id=self.owner).status_code, 422)
        self.assertEqual(self.post(status="REJECTED").status_code, 422)
        self.assertEqual(self.count(), 0)

    def test_cancelled_assignment_preserves_history_and_revokes_access(self):
        self.assertEqual(self.post().status_code, 201)
        self.execute("UPDATE committee_applications SET status='CANCELLED' WHERE id=:a", a=self.assignment)
        self.db.commit()
        self.assertEqual(self.client.get(self.url, headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get(self.url + "/file", headers=self.headers).status_code, 404)
        self.assertEqual(self.post(1).status_code, 404)
        self.assertEqual(self.count(), 1)

    def test_submitted_file_after_live_removal(self):
        (self.root / str(self.two)).unlink()
        response = self.client.get(self.url + "/file", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"second proof")
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_no_update_or_delete(self):
        self.assertEqual(self.post().status_code, 201)
        for sql in ("UPDATE evidence_reviews SET version=10", "DELETE FROM evidence_reviews"):
            with self.assertRaises(IntegrityError), self.db.begin_nested():
                self.execute(sql + " WHERE application_id=:a", a=self.app)
        self.assertEqual(self.count(), 1)

    def test_independent_reviews_and_unassigned_denial(self):
        uid = self.execute("""
            INSERT INTO users (first_name, last_name, email, hashed_password, role_id)
            SELECT 'Test', 'Reviewer', :email, 'disabled', role_id FROM users WHERE id=:u
            RETURNING id
        """, email=f"review-{uuid4().hex}@example.org", u=self.reviewer).scalar_one()
        self.db.commit()
        self.assertEqual(self.post().status_code, 201)
        chair = self.headers
        self.headers = self.auth(uid)
        self.assertEqual(self.post().status_code, 404)
        self.assertEqual(self.count(), 1)
        self.execute("""
            INSERT INTO committee_members (committee_id, user_id, role_in_committee, is_active, joined_at)
            SELECT committee_id, :u, 'SECRETARY', TRUE, now() FROM committee_applications WHERE id=:a
        """, u=uid, a=self.assignment)
        self.db.commit()
        self.assertEqual(self.post(status="REJECTED", rejection_reason="Wrong degree").status_code, 201)
        for headers, status in ((chair, "VERIFIED"), (self.headers, "REJECTED")):
            result = self.client.get(self.url, headers=headers).json()
            self.assertEqual(result["status"], status)
            self.assertEqual(len(result["history"]), 1)
        self.assertEqual(self.count(), 2)
