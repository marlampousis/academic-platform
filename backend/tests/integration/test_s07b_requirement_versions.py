"""Exercise approval storage inside the isolated test transaction."""
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from db_setup import isolated_test_session
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.academic_positions.requirement_versions import PositionRequirementVersion
from app.ai.services.approved_requirements import ApprovalUnavailable, load_approved_requirements
from app.ai.services.position_context_service import get_position_context
from app.ai.services.requirement_version import prepare_requirement_version


class TestRequirementVersions(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.db = stack.enter_context(isolated_test_session())
        self.aid = fx["application_id"]
        self.other = fx["other_id"]
        self.admin = fx["admin_id"]
        self.candidate = fx["candidate_id"]
        self.pid = self.db.execute(text(
            "SELECT position_id FROM applications WHERE id=:aid"
        ), {"aid": fx["application_id"]}).scalar_one()
        source = get_position_context(self.db, position_id=self.pid)
        self.payload = prepare_requirement_version(
            source=source, current=source,
            draft=dict(position_id=self.pid, position_title=source.title, requirements=[
                dict(requirement_id="REQ-001", priority="REQUIRED", category="RESEARCH",
                     description="Research experience", source_excerpt=source.description)
            ]),
        )

    def insert(self, **changes):
        values = dict(position_id=self.pid, approved_by=self.admin, version=1,
                      payload=self.payload)
        row = PositionRequirementVersion(**{**values, **changes})
        self.db.add(row)
        self.db.flush()
        self.db.refresh(row)
        return row

    def reject(self, **changes):
        with self.assertRaises(IntegrityError), self.db.begin_nested():
            self.insert(**changes)

    def test_server_time_and_history(self):
        old = datetime(2000, 1, 1, tzinfo=timezone.utc)
        first = self.insert(approved_at=old)
        self.assertGreater(first.approved_at, old)
        self.assertEqual(first.approved_by, self.admin)
        self.insert(version=2)
        self.assertEqual(self.db.query(PositionRequirementVersion).filter_by(
            position_id=self.pid).count(), 2)

    def test_candidate_cannot_approve(self):
        self.reject(approved_by=self.candidate)

    def test_inactive_admin_cannot_approve(self):
        self.db.execute(text("UPDATE users SET is_active=false WHERE id=:uid"), {"uid": self.admin})
        self.reject()

    def test_positive_unique_version_per_position(self):
        self.reject(version=0)
        self.insert()
        self.reject()

    def test_mismatched_position(self):
        self.payload["source"]["position_id"] += 1
        self.reject()

    def test_missing_or_empty_requirements(self):
        self.reject(payload={})
        self.payload["position_requirements"]["requirements"] = []
        self.reject()

    def test_immutable_after_approval(self):
        row = self.insert()
        for statement in ("UPDATE position_requirement_versions SET version=3 WHERE id=:id",
                          "DELETE FROM position_requirement_versions WHERE id=:id"):
            with self.subTest(statement=statement), self.assertRaises(IntegrityError), self.db.begin_nested():
                self.db.execute(text(statement), {"id": row.id})
        self.db.refresh(row)
        self.assertEqual(row.version, 1)
        self.assertEqual(row.payload, self.payload)

    def test_selected_version_survives_later_approval_and_advert_change(self):
        first = self.insert()
        self.payload["position_requirements"]["requirements"][0]["priority"] = "DESIRABLE"
        self.insert(version=2)
        self.db.execute(text("UPDATE academic_positions SET description='Edited' WHERE id=:pid"),
                        {"pid": self.pid})
        self.db.expire_all()
        saved = load_approved_requirements(self.db, position_id=self.pid, version=1)
        self.assertEqual(saved.approval_id, first.id)
        self.assertEqual(saved.position.description, self.payload["source"]["description"])
        self.assertEqual(saved.requirements.requirements[0].priority, "REQUIRED")
        newer = load_approved_requirements(self.db, position_id=self.pid, version=2)
        self.assertEqual(newer.requirements.requirements[0].priority, "DESIRABLE")

    def test_missing_approval_does_not_fall_back(self):
        self.insert()
        with self.assertRaises(ApprovalUnavailable):
            load_approved_requirements(self.db, position_id=self.pid, version=2)

    def test_invalid_stored_quote_stops_matching_input(self):
        self.payload["position_requirements"]["requirements"][0]["source_excerpt"] = "Invented"
        self.insert()
        with self.assertRaises(ApprovalUnavailable):
            load_approved_requirements(self.db, position_id=self.pid, version=1)

    def select_version(self, owner=None):
        from app.ai.services.approved_requirements import select_matching_requirements

        uid = owner or self.candidate
        aid = self.db.scalar(text("SELECT id FROM applications WHERE position_id=:p AND user_id=:u"),
                             {"p": self.pid, "u": uid})
        return select_matching_requirements(self.db, application_id=aid, position_id=self.pid,
                                            owner_id=uid).version

    def test_preview_can_change_until_first_submitted_match(self):
        self.insert()
        self.db.execute(text("UPDATE applications SET status='DRAFT', submitted_at=NULL WHERE id=:a"),
                        {"a": self.aid})
        self.assertEqual(self.select_version(), 1)
        self.insert(version=2)
        self.assertEqual(self.select_version(), 2)
        self.assertEqual(self.select_version(self.other), 2)
        self.reject(version=3)
        self.assertEqual(self.select_version(), 2)

    def test_both_submitted_candidates_keep_locked_version_after_advert_edit(self):
        self.insert()
        self.assertEqual(self.select_version(), 1)
        self.db.execute(text("UPDATE academic_positions SET description='Edited' WHERE id=:id"),
                        {"id": self.pid})
        self.assertEqual(self.select_version(self.other), 1)
        self.reject(version=2)

    def test_missing_or_stale_approval_does_not_lock(self):
        with self.assertRaises(ApprovalUnavailable):
            self.select_version()
        self.insert()
        self.db.execute(text("UPDATE academic_positions SET description='Edited' WHERE id=:id"),
                        {"id": self.pid})
        with self.assertRaises(ApprovalUnavailable):
            self.select_version()
        self.assertEqual(self.db.scalar(text(
            "SELECT count(*) FROM position_requirement_locks WHERE position_id=:p"
        ), {"p": self.pid}), 0)

    def test_database_denies_draft_lock(self):
        self.insert()
        self.db.execute(text("UPDATE applications SET status='DRAFT', submitted_at=NULL WHERE id=:a"),
                        {"a": self.aid})
        with self.assertRaises(IntegrityError), self.db.begin_nested():
            self.db.execute(text("INSERT INTO position_requirement_locks "
                                 "(position_id,version,application_id) VALUES (:p,1,:a)"),
                            {"p": self.pid, "a": self.aid})

    def test_lock_cannot_be_replaced_or_deleted(self):
        self.insert()
        self.select_version()
        for sql in ("UPDATE position_requirement_locks SET version=2 WHERE position_id=:p",
                    "DELETE FROM position_requirement_locks WHERE position_id=:p"):
            with self.assertRaises(IntegrityError), self.db.begin_nested():
                self.db.execute(text(sql), {"p": self.pid})
