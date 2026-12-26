"""Exercise real commits without leaving immutable snapshots in the test database."""
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from concurrency_helpers import run_contended_operations
from db_setup import TestSessionLocal, verify_test_database
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.application_documents.router import remove_document_from_application
from app.applications.router import submit_current_application
from app.applications.service import get_application_by_id


class TestSubmissionRaces(unittest.TestCase):
    def setUp(self):
        verify_test_database()
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture())
        self.aid = fx["application_id"]
        self.actor = SimpleNamespace(id=fx["candidate_id"], email="race@example.test")
        folder = Path(stack.enter_context(TemporaryDirectory()))
        proof = folder / "proof.pdf"
        proof.write_bytes(b"synthetic evidence")
        stack.enter_context(patch("app.applications.service.UPLOAD_DIR", str(folder)))
        self.email = stack.enter_context(patch("app.applications.router.send_email"))
        self.schema = "s07b_race_" + uuid4().hex

        # Use private copies for every write. Reference data comes from the
        # committed synthetic fixture. Public snapshot protections stay intact.
        with TestSessionLocal.begin() as db:
            db.execute(text(f"CREATE SCHEMA {self.schema}"))
            self.scope(db)
            for table in ("applications", "application_documents", "documents",
                          "document_types", "credential_documents", "notifications", "submission_snapshots"):
                db.execute(text(f"CREATE TABLE {self.schema}.{table} "
                                f"(LIKE public.{table} INCLUDING ALL)"))
            db.execute(text("""
                ALTER TABLE submission_snapshots ADD FOREIGN KEY (application_id)
                REFERENCES applications(id) ON DELETE RESTRICT
            """))
            db.execute(text("""
                CREATE TRIGGER protect_submission_snapshot
                BEFORE UPDATE OR DELETE OR TRUNCATE ON submission_snapshots
                FOR EACH STATEMENT EXECUTE FUNCTION public.protect_submission_snapshot()
            """))
            db.execute(text("""
                INSERT INTO applications (id, position_id, user_id, profile_id, status, created_at, updated_at)
                SELECT id, position_id, user_id, profile_id, 'DRAFT', now(), now()
                FROM public.applications WHERE id=:a
            """), {"a": self.aid})
            db.execute(text("""
                INSERT INTO document_types (id, code, name, is_active)
                VALUES (1, 'PROOF', 'Synthetic proof', true)
            """))
            db.execute(text("""
                INSERT INTO documents (id, user_id, file_name, file_path, file_type,
                                       document_type_id, upload_status, created_at)
                VALUES (1, :u, 'proof.pdf', :path, 'application/pdf', 1, 'UPLOADED', now())
            """), {"u": self.actor.id, "path": str(proof)})
            db.execute(text("""
                INSERT INTO application_documents (id, application_id, document_id, source, attached_at)
                VALUES (1, :a, 1, 'PROFILE', now())
            """), {"a": self.aid})
        stack.callback(self.cleanup_schema)

    def cleanup_schema(self):
        with TestSessionLocal.begin() as db:
            db.execute(text(f"DROP SCHEMA {self.schema} CASCADE"))

    def scope(self, db):
        # SET LOCAL expires at commit. Avoid implicit reloads from public.
        db.expire_on_commit = False
        db.execute(text(f"SET LOCAL search_path TO {self.schema}, public"))
        self.assertEqual(db.execute(text("SELECT current_schema()")).scalar_one(), self.schema)

    def lock(self, db):
        self.scope(db)
        row = get_application_by_id(db, self.aid, for_update=True)
        self.assertEqual(row.status, "DRAFT")

    def submit(self, db):
        return submit_current_application(self.aid, current_user=self.actor, db=db).status

    def remove(self, db):
        remove_document_from_application(self.aid, 1, current_user=self.actor, db=db)
        return "removed"

    def race(self, first, second):
        def waiting(db):
            self.scope(db)
            # Retain a stale ORM instance across the wait to test refresh.
            cached = get_application_by_id(db, self.aid)
            self.assertEqual(cached.status, "DRAFT")
            try:
                return second(db)
            except HTTPException as error:
                db.rollback()
                return error.status_code

        return run_contended_operations(
            acquire_first_lock=self.lock, first_operation=first, second_operation=waiting
        )

    def assert_committed(self, attached):
        with TestSessionLocal() as db:
            self.scope(db)
            status = db.execute(text("SELECT status FROM applications")).scalar_one()
            self.assertEqual(status, "SUBMITTED")
            evidence, files = db.execute(text(
                "SELECT evidence, file_contents FROM submission_snapshots"
            )).one()
            self.assertEqual(evidence["application_id"], self.aid)
            self.assertEqual([d["id"] for d in evidence["documents"]], [1] if attached else [])
            self.assertEqual([bytes(b) for b in files], [b"synthetic evidence"] if attached else [])
            count = db.execute(text("SELECT count(*) FROM application_documents")).scalar_one()
            self.assertEqual(count, int(attached))
            recipient = db.execute(text("""
                SELECT user_id FROM notifications WHERE type='APPLICATION_SUBMITTED'
            """)).scalar_one()
            self.assertEqual(recipient, self.actor.id)
        self.email.assert_called_once()

    def test_second_submission_rechecks_status(self):
        self.assertEqual(self.race(self.submit, self.submit), ("SUBMITTED", 400))
        self.assert_committed(True)

    def test_waiting_removal_cannot_change_submission(self):
        self.assertEqual(self.race(self.submit, self.remove), ("SUBMITTED", 400))
        self.assert_committed(True)

    def test_waiting_submission_captures_committed_removal(self):
        self.assertEqual(self.race(self.remove, self.submit), ("removed", "SUBMITTED"))
        self.assert_committed(False)
