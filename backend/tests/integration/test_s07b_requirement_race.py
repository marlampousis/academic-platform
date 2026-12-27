"""Exercise two real approval transactions without persisting public approvals."""
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from app.academic_positions.requirement_router import Review, approve
from app.ai.services.position_context_service import get_position_context
from concurrency_helpers import run_contended_operations
from db_setup import TestSessionLocal, verify_test_database
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestApprovalRace(unittest.TestCase):
    def setUp(self):
        verify_test_database()
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.aid = fx["application_id"]
        self.owner = fx["candidate_id"]
        self.actor = SimpleNamespace(id=fx["admin_id"])
        self.schema = "s07b_approval_" + uuid4().hex
        with TestSessionLocal.begin() as db:
            self.pid = db.scalar(text("SELECT position_id FROM applications WHERE id=:a"),
                                 {"a": fx["application_id"]})
            source = get_position_context(db, position_id=self.pid)
            self.review = Review(
                expected_version=0, source=source,
                position_requirements=dict(
                    position_id=self.pid, position_title=source.title, requirements=[
                        dict(requirement_id="REQ-001", priority="REQUIRED", category="RESEARCH",
                             description="Research experience", source_excerpt=source.description)
                    ]),
            )
            db.execute(text(f"CREATE SCHEMA {self.schema}"))
            db.execute(text(f"""CREATE TABLE {self.schema}.position_requirement_versions
                (LIKE public.position_requirement_versions INCLUDING ALL)"""))
            db.execute(text(f"""CREATE TRIGGER authorize_requirement_versions BEFORE INSERT
                ON {self.schema}.position_requirement_versions FOR EACH ROW
                EXECUTE FUNCTION public.guard_requirement_versions()"""))
            db.execute(text(f"""CREATE TABLE {self.schema}.position_requirement_locks
                (LIKE public.position_requirement_locks INCLUDING ALL)"""))
            for table in ("position_requirement_versions", "position_requirement_locks"):
                db.execute(text(f"""CREATE TRIGGER check_position_lock BEFORE INSERT
                    ON {self.schema}.{table} FOR EACH ROW
                    EXECUTE FUNCTION public.guard_requirement_lock()"""))
        stack.callback(self.cleanup_schema)

    def cleanup_schema(self):
        with TestSessionLocal.begin() as db:
            db.execute(text(f"DROP SCHEMA {self.schema} CASCADE"))

    def lock(self, db):
        self.assertEqual(db.scalar(text(
            "SELECT id FROM public.academic_positions WHERE id=:id FOR UPDATE"
        ), {"id": self.pid}), self.pid)

    def write(self, db):
        db.execute(text(f"SET LOCAL search_path TO {self.schema}, public"))
        self.assertEqual(db.scalar(text("SELECT current_schema()")), self.schema)
        try:
            return approve(self.pid, self.review, self.actor, db).version
        except HTTPException as error:
            return error.status_code, error.detail

    def test_only_first_reviewer_of_version_zero_can_approve(self):
        first, second = run_contended_operations(
            acquire_first_lock=self.lock, first_operation=self.write, second_operation=self.write,
        )
        self.assertEqual(first, 1)
        self.assertEqual(second, (409, "Position or approval changed. Review again."))
        with TestSessionLocal() as db:
            rows = db.execute(text(f"SELECT position_id, version, approved_by "
                                   f"FROM {self.schema}.position_requirement_versions")).all()
            self.assertEqual(rows, [(self.pid, 1, self.actor.id)])

    def match(self, db):
        from app.ai.services.approved_requirements import select_matching_requirements

        db.execute(text(f"SET LOCAL search_path TO {self.schema}, public"))
        self.assertEqual(db.scalar(text("SELECT current_schema()")), self.schema)
        result = select_matching_requirements(
            db, position_id=self.pid, application_id=self.aid, owner_id=self.owner,
        )
        db.commit()
        return result.version

    def seed(self):
        with TestSessionLocal() as db:
            self.assertEqual(self.write(db), 1)
        self.review.expected_version = 1

    def test_match_first_blocks_late_approval(self):
        self.seed()
        version, denied = run_contended_operations(
            acquire_first_lock=self.lock, first_operation=self.match, second_operation=self.write,
        )
        self.assertEqual(version, 1)
        self.assertEqual(denied[0], 409)
        with TestSessionLocal() as db:
            self.assertEqual(self.match(db), 1)

    def test_approval_first_changes_version_seen_by_match(self):
        self.seed()
        results = run_contended_operations(
            acquire_first_lock=self.lock, first_operation=self.write, second_operation=self.match,
        )
        self.assertEqual(results, (2, 2))
