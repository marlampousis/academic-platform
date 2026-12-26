"""Submission transaction, file boundaries and contention on the draft row."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

import test_s07b_evidence_snapshot as drafts
from db_setup import TestSessionLocal
from app.core.security import create_access_token
from app.applications.models import SubmissionSnapshot
from app.applications.router import submit_current_application
from app.application_documents.router import remove_document_from_application


class TestSubmitSnapshot(unittest.TestCase):
    execute = drafts.TestDraftEvidence.execute
    document = drafts.TestDraftEvidence.document

    def setUp(self):
        drafts.TestDraftEvidence.setUp(self)
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.applications.service.UPLOAD_DIR", str(self.root)))
        self.email = self.enterContext(patch("app.applications.router.send_email"))
        self.headers = {"Authorization": "Bearer " + create_access_token(str(self.owner))}
        self.url = f"/applications/{self.app}"
        self.db.commit()

    def attach(self, content):
        doc = self.document(self.owner)
        path = self.root / f"{doc}.pdf"
        path.write_bytes(content)
        self.execute("UPDATE documents SET file_path=:path WHERE id=:d", path=str(path), d=doc)
        self.db.commit()
        return doc

    def submit(self):
        return self.client.post(self.url + "/submit", headers=self.headers)

    def state(self):
        return tuple(self.execute("""
            SELECT status, (SELECT count(*) FROM submission_snapshots WHERE application_id=:a),
                   (SELECT count(*) FROM notifications WHERE user_id=:u AND title='Application submitted')
            FROM applications WHERE id=:a
        """, a=self.app, u=self.owner).one())

    def test_submit_once_and_freeze(self):
        doc = self.attach(b"original")
        response = self.submit()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.state(), ("SUBMITTED", 1, 1))
        self.assertEqual(self.submit().status_code, 400)
        saved = self.db.get(SubmissionSnapshot, self.app)
        attachment = saved.evidence["documents"][0]["attachment_id"]
        denied = self.client.delete(f"{self.url}/documents/{attachment}", headers=self.headers)
        self.assertEqual(denied.status_code, 400, denied.text)
        (self.root / f"{doc}.pdf").write_bytes(b"edited")
        self.assertEqual(saved.file_contents, [b"original"])
        self.assertEqual(self.state(), ("SUBMITTED", 1, 1))
        self.email.assert_called_once()

    def test_missing_file_keeps_draft(self):
        self.document(self.owner)
        self.db.commit()
        response = self.submit()
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.state(), ("DRAFT", 0, 0))
        self.email.assert_not_called()

    def test_total_limit_keeps_draft(self):
        self.attach(b"abc")
        self.attach(b"def")
        with patch("app.applications.snapshot_storage.MAX_SNAPSHOT_BYTES", 5):
            response = self.submit()
        self.assertEqual(response.status_code, 413, response.text)
        self.assertEqual(self.state(), ("DRAFT", 0, 0))
        self.email.assert_not_called()

    def test_notification_failure_rolls_back_snapshot(self):
        with patch("app.applications.service.notify_application_submitted",
                   side_effect=RuntimeError("simulated failure")):
            with self.assertRaises(RuntimeError):
                submit_current_application(self.app, SimpleNamespace(id=self.owner), self.db)
        self.assertEqual(self.state(), ("DRAFT", 0, 0))
        self.email.assert_not_called()

    def test_competing_requests_wait_for_draft_lock(self):
        # The isolated outer transaction holds the draft row. An independent
        # session must wait before checking its status or accessing attachments.
        self.execute("SELECT id FROM applications WHERE id=:a FOR UPDATE", a=self.app)
        actor = SimpleNamespace(id=self.owner)
        for handler, args in ((submit_current_application, (self.app,)),
                              (remove_document_from_application, (self.app, 1))):
            with self.subTest(handler=handler.__name__), TestSessionLocal() as other:
                other.execute(text("SET LOCAL lock_timeout = '300ms'"))
                with self.assertRaises(OperationalError) as error:
                    handler(*args, current_user=actor, db=other)
                cause = error.exception.orig
                self.assertEqual(getattr(cause, "pgcode", None) or cause.sqlstate, "55P03")
        self.assertEqual(self.state(), ("DRAFT", 0, 0))
