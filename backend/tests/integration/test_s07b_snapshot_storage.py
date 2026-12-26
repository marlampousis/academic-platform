"""PostgreSQL storage checks using the isolated draft fixture."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy.exc import IntegrityError

import test_s07b_evidence_snapshot as drafts
from app.applications.models import SubmissionSnapshot
from app.applications.snapshot_storage import stage_snapshot


class TestSnapshotStorage(unittest.TestCase):
    # Reuse setup helpers without inheriting or rediscovering the draft tests.
    execute = drafts.TestDraftEvidence.execute
    document = drafts.TestDraftEvidence.document

    def setUp(self):
        drafts.TestDraftEvidence.setUp(self)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def stage(self):
        return stage_snapshot(self.db, application_id=self.app, owner_id=self.owner,
                              upload_dir=self.root)

    def test_persisted_bytes_and_credentials_survive_source_changes(self):
        doc = self.document(self.owner)
        path = self.root / "proof.pdf"
        path.write_bytes(b"synthetic evidence")
        self.execute("UPDATE documents SET file_path=:path WHERE id=:d", path=str(path), d=doc)
        self.stage()
        self.execute("UPDATE applications SET status='SUBMITTED', submitted_at=now() WHERE id=:a",
                     a=self.app)
        self.db.commit()
        path.unlink()
        self.execute("DELETE FROM credential_documents WHERE document_id=:d", d=doc)
        self.execute("UPDATE degrees SET title='Edited' WHERE id=:g", g=self.degree)
        self.db.expunge_all()
        saved = self.db.get(SubmissionSnapshot, self.app)
        self.assertEqual(saved.file_contents, [b"synthetic evidence"])
        self.assertEqual(saved.evidence["degrees"][0]["title"], "Οικονομικά")
        self.assertEqual(saved.evidence["degrees"][0]["document_ids"], [doc])
        self.assertNotIn("file_path", saved.evidence["documents"][0])

    def test_rollback_discards_snapshot(self):
        with self.db.begin_nested() as transaction:
            self.stage()
            transaction.rollback()
        self.assertIsNone(self.db.get(SubmissionSnapshot, self.app))

    def test_missing_file_leaves_no_snapshot(self):
        self.document(self.owner)
        with self.assertRaises(ValueError):
            self.stage()
        self.assertIsNone(self.db.get(SubmissionSnapshot, self.app))

    def test_immutable_and_unique(self):
        self.stage()
        for statement in (
            "UPDATE submission_snapshots SET captured_at=now() WHERE application_id=:a",
            "DELETE FROM submission_snapshots WHERE application_id=:a",
            "INSERT INTO submission_snapshots SELECT * FROM submission_snapshots WHERE application_id=:a",
        ):
            with self.subTest(statement=statement), self.assertRaises(IntegrityError), self.db.begin_nested():
                self.execute(statement, a=self.app)
        self.assertIsNotNone(self.db.get(SubmissionSnapshot, self.app))

    def test_foreign_owner_cannot_stage(self):
        with self.assertRaises(ValueError):
            stage_snapshot(self.db, application_id=self.app, owner_id=self.other, upload_dir=self.root)
        self.assertIsNone(self.db.get(SubmissionSnapshot, self.app))
