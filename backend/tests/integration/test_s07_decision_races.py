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
                self.cid, aid, EvaluationDecisionUpdate(decision=decision),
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
                SELECT committee_application_id, decision, decided_by, decided_at
                FROM evaluation_results WHERE committee_application_id IN (:a, :b)
            """), {"a": self.first, "b": self.second}).all()
            self.assertEqual(len(rows), 2)
            for aid, decision, actor, when in rows:
                won = selected and aid == self.first
                self.assertEqual(decision, "SELECTED" if won else "PENDING")
                self.assertEqual(actor, self.fx["admin_id"] if won else None)
                self.assertEqual(when is not None, won)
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
