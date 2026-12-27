"""S07.7: verify real submissions, ranking and stored results in PostgreSQL."""
import unittest
from contextlib import ExitStack
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.core.security import create_access_token
from app.evaluation_results.service import (
    generate_committee_ranking, get_committee_ranking, set_final_decision,
)


class TestS07Ranking(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.fx = stack.enter_context(evaluation_concurrency_fixture())
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.cid = self.fx["committee_id"]
        self.aid = self.fx["assignment_id"]
        self.url = f"/evaluation-committees/{self.cid}/applications/{self.aid}"
        self.chair = self.fx["reviewer_id"]

    def add_reviewer(self, role):
        uid = self.db.execute(text("""
            INSERT INTO users (first_name, last_name, email, hashed_password, role_id)
            SELECT 'S07', 'Reviewer', :email, 'disabled', id
            FROM roles WHERE code='REVIEWER' RETURNING id
        """), {"email": f"rank-{uuid4().hex}@example.org"}).scalar_one()
        self.db.execute(text("""
            INSERT INTO committee_members
                (committee_id, user_id, role_in_committee, is_active, joined_at)
            VALUES (:cid, :uid, :role, true, CURRENT_TIMESTAMP)
        """), {"cid": self.cid, "uid": uid, "role": role})
        return uid

    def submit(self, uid, score=None):
        headers = {"Authorization": "Bearer " + create_access_token(str(uid))}
        if uid == self.chair:
            # The fixture already created the chair's 8/10 score and draft.
            rid = self.fx["report_id"]
        else:
            response = self.client.post(
                self.url + "/scores", headers=headers,
                json={"criterion_id": self.fx["criterion_id"], "score": score,
                      "comment": "Synthetic ranking test"},
            )
            self.assertEqual(response.status_code, 201, response.text)
            response = self.client.post(
                self.url + "/reports", headers=headers,
                json={"final_comment": "Synthetic committee report"},
            )
            self.assertEqual(response.status_code, 201, response.text)
            rid = response.json()["id"]
        response = self.client.post(
            f"{self.url}/reports/{rid}/submit", headers=headers
        )
        self.assertEqual(response.status_code, 200, response.text)

    def ranking(self):
        return generate_committee_ranking(self.db, self.cid)

    def stored(self):
        return self.db.execute(text("""
            SELECT final_score, rank_position, decision, decided_by
            FROM evaluation_results WHERE committee_application_id=:aid
        """), {"aid": self.aid}).all()

    def assert_blocked(self):
        before = self.stored()
        with self.assertRaises(HTTPException) as error:
            self.ranking()
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(self.stored(), before)

    def test_secretary_required_and_counted_with_chair_and_member(self):
        member = self.add_reviewer("MEMBER")
        secretary = self.add_reviewer("SECRETARY")
        self.submit(self.chair)
        self.submit(member, 9)
        self.assert_blocked()
        self.submit(secretary, 4)
        self.ranking()
        # (80 + 90 + 40) / 3. Excluding the secretary would give 85.
        self.assertEqual(self.stored(), [(Decimal("70.00"), 1, "PENDING", None)])

    def test_old_submitted_score_excluded_after_deactivation(self):
        member = self.add_reviewer("MEMBER")
        self.submit(self.chair)
        self.submit(member, 2)
        self.ranking()
        self.assertEqual(self.stored()[0][0], Decimal("50.00"))
        self.db.execute(text("""
            UPDATE committee_members SET is_active=false
            WHERE committee_id=:cid AND user_id=:uid
        """), {"cid": self.cid, "uid": member})
        self.db.expire_all()
        self.ranking()
        self.assertEqual(self.stored()[0][0], Decimal("80.00"))

    def test_cancelled_assignment_hidden_without_erasing_history(self):
        self.submit(self.chair)
        self.ranking()
        self.assertEqual(len(get_committee_ranking(self.db, self.cid)), 1)
        self.db.execute(text("""
            UPDATE committee_applications SET status='CANCELLED' WHERE id=:aid
        """), {"aid": self.aid})
        self.db.expire_all()
        self.assertEqual(get_committee_ranking(self.db, self.cid), [])
        self.assert_blocked()
        self.assertEqual(len(self.stored()), 1)

    def test_duplicate_report_rejected_by_postgresql(self):
        with self.assertRaises(IntegrityError) as error:
            with self.db.begin_nested():
                self.db.execute(text("""
                    INSERT INTO evaluation_reports
                        (committee_application_id, reviewer_id, weighted_score,
                         status, created_at, updated_at)
                    VALUES (:aid, :uid, 10, 'DRAFT', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """), {"aid": self.aid, "uid": self.chair})
        self.assertEqual(error.exception.orig.pgcode, "23505")
        self.assertEqual(self.db.execute(text("""
            SELECT count(*) FROM evaluation_reports
            WHERE committee_application_id=:aid AND reviewer_id=:uid
        """), {"aid": self.aid, "uid": self.chair}).scalar_one(), 1)

    def test_finalized_result_blocks_regeneration(self):
        self.submit(self.chair)
        result = self.ranking()[0][1]
        admin = self.db.execute(text("""
            SELECT created_by FROM evaluation_committees WHERE id=:cid
        """), {"cid": self.cid}).scalar_one()
        set_final_decision(self.db, result, "SELECTED", "Test decision", admin,
                           decision_reference="Minutes S07/1")
        self.assert_blocked()
        self.assertEqual(self.stored(), [(Decimal("80.00"), 1, "SELECTED", admin)])
