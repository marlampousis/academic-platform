"""Two real PostgreSQL sessions competing for official decisions."""
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import text

from db_setup import TestSessionLocal
from concurrency_helpers import run_contended_operations
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.evaluation_results import router
from app.evaluation_results.schemas import EvaluationDecisionUpdate
from app.evaluation_results.service import generate_committee_ranking, lock_ranking_position


class TestDecisionRaces(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.email = stack.enter_context(patch.object(router, "send_email"))
        self.first = self.fx["assignment_id"]
        self.second = self.fx["second_id"]
        self.cid = self.fx["committee_id"]

    def decide(self, db, aid, decision="SELECTED"):
        try:
            result = router.update_final_decision(
                self.cid, aid, EvaluationDecisionUpdate(
                    decision=decision, decision_reference="Minutes S07/2"
                ),
                db=db, current_admin=SimpleNamespace(id=self.fx["admin_id"]),
            )
            return result.decision
        except HTTPException as error:
            db.rollback()
            return error.status_code

    def race(self, contender):
        return run_contended_operations(
            acquire_first_lock=lambda db: lock_ranking_position(db, self.cid),
            first_operation=lambda db: self.decide(db, self.first),
            second_operation=contender,
        )

    def assert_state(self, selected):
        with TestSessionLocal() as db:
            rows = db.execute(text("""
                SELECT committee_application_id, decision, decided_by, decided_at,
                       deciding_committee_id, decision_reference
                FROM evaluation_results WHERE committee_application_id IN (:a, :b)
            """), {"a": self.first, "b": self.second}).all()
            self.assertEqual(len(rows), 2)
            for aid, decision, actor, when, committee, reference in rows:
                won = selected and aid == self.first
                self.assertEqual(decision, "SELECTED" if won else "PENDING")
                self.assertEqual(actor, self.fx["admin_id"] if won else None)
                self.assertEqual(when is not None, won)
                self.assertEqual(committee, self.cid if won else None)
                self.assertEqual(reference, "Minutes S07/2" if won else None)
            recipients = db.execute(text("""
                SELECT user_id FROM notifications WHERE user_id IN (:a, :b)
            """), {"a": self.fx["candidate_id"], "b": self.fx["other_id"]}).scalars().all()
            self.assertEqual(recipients, [self.fx["candidate_id"]] if selected else [])
        self.assertEqual(self.email.call_count, int(selected))

    def test_same_result_can_only_be_decided_once(self):
        outcomes = self.race(lambda db: self.decide(db, self.first, "RESERVE"))
        self.assertEqual(outcomes, ("SELECTED", 409))
        self.assert_state(True)

    def test_two_candidates_cannot_take_one_vacancy(self):
        outcomes = self.race(lambda db: self.decide(db, self.second))
        self.assertEqual(outcomes, ("SELECTED", 409))
        self.assert_state(True)

    def test_ranking_waits_for_decision_and_rejects_regeneration(self):
        def regenerate(db):
            try:
                generate_committee_ranking(db, self.cid)
            except HTTPException as error:
                db.rollback()
                return error.status_code
            return "regenerated"

        self.assertEqual(self.race(regenerate), ("SELECTED", 409))
        self.assert_state(True)

    def test_notification_failure_rolls_back_decision(self):
        with TestSessionLocal() as db, patch.object(
            router, "notify_final_decision", side_effect=RuntimeError("test notification")
        ):
            with self.assertRaisesRegex(RuntimeError, "test notification"):
                self.decide(db, self.first)
        self.assert_state(False)

    def test_pending_is_not_a_final_decision(self):
        with TestSessionLocal() as db:
            self.assertEqual(self.decide(db, self.first, "PENDING"), 422)
        self.assert_state(False)

    def prepare_reports(self):
        with TestSessionLocal() as db:
            db.execute(text("""
                UPDATE evaluation_reports SET status='SUBMITTED', submitted_at=now(),
                    weighted_score=80 WHERE id=:rid
            """), {"rid": self.fx["report_id"]})
            rid = db.execute(text("""
                INSERT INTO evaluation_reports (committee_application_id, reviewer_id,
                    weighted_score, status, submitted_at, created_at, updated_at)
                VALUES (:aid, :uid, 70, 'SUBMITTED', now(), now(), now()) RETURNING id
            """), {"aid": self.second, "uid": self.fx["reviewer_id"]}).scalar_one()
            db.commit()
        self.addCleanup(self.remove_report, rid)

    def remove_report(self, rid):
        with TestSessionLocal() as db:
            db.execute(text("DELETE FROM evaluation_reports WHERE id=:rid"), {"rid": rid})
            db.commit()

    def generate(self, db):
        admin = SimpleNamespace(id=self.fx["admin_id"], email="synthetic@example.test")
        rows = router.generate_ranking(self.cid, db=db, current_admin=admin)
        return [(r.final_score, r.rank_position) for r in rows]

    def assert_ranking_state(self, scores, count):
        with TestSessionLocal() as db:
            rows = db.execute(text("""
                SELECT final_score, rank_position FROM evaluation_results
                WHERE committee_application_id IN (:a,:b) ORDER BY rank_position
            """), {"a": self.first, "b": self.second}).all()
            self.assertEqual(rows, scores)
            keys = db.execute(text("""
                SELECT dedup_key FROM notifications WHERE user_id=:uid
            """), {"uid": self.fx["admin_id"]}).scalars().all()
            self.assertCountEqual(keys, [
                f"ranking-complete:{self.fx['admin_id']}:{aid}"
                for aid in (self.first, self.second)
            ] if count else [])
        self.assertEqual(self.email.call_count, count)

    def test_simultaneous_ranking_retries_notify_once_per_assignment(self):
        self.prepare_reports()
        outcomes = run_contended_operations(
            acquire_first_lock=lambda db: lock_ranking_position(db, self.cid),
            first_operation=self.generate,
            second_operation=self.generate,
        )
        expected = [(80, 1), (70, 2)]
        self.assertEqual(outcomes, (expected, expected))
        self.assert_ranking_state(expected, 2)

    def test_second_notification_failure_rolls_back_first_and_ranking(self):
        self.prepare_reports()
        original = router.notify_evaluation_completed
        def fail_second(**kwargs):
            if notify.call_count == 2:
                raise RuntimeError("second notice")
            row = original(**kwargs)
            kwargs["db"].flush()
            return row

        with TestSessionLocal() as db, patch.object(
            router, "notify_evaluation_completed", side_effect=fail_second
        ) as notify:
            with self.assertRaisesRegex(RuntimeError, "second notice"):
                self.generate(db)
        self.assert_ranking_state([(89, 1), (88, 2)], 0)
