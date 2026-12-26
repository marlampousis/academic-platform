"""No live-profile fallback when resolving a submitted evidence link."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import test_s07b_evidence_snapshot as drafts
from app.applications.snapshot_storage import stage_snapshot
from app.documents.verification_access import verification_target


class TestVerificationTarget(unittest.TestCase):
    execute = drafts.TestDraftEvidence.execute
    document = drafts.TestDraftEvidence.document

    def setUp(self):
        drafts.TestDraftEvidence.setUp(self)
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.assignment, self.reviewer = self.execute("""
            SELECT ca.id, m.user_id FROM committee_applications ca
            JOIN committee_members m ON m.committee_id = ca.committee_id
            WHERE ca.application_id=:a AND m.role_in_committee='CHAIR'
        """, a=self.app).one()
        self.one = self.attach(b"first")
        self.two = self.attach(b"second proof")

    def attach(self, data):
        doc = self.document(self.owner)
        path = self.root / str(doc)
        path.write_bytes(data)
        self.execute("UPDATE documents SET file_path=:path WHERE id=:d", path=str(path), d=doc)
        return doc

    def freeze(self, *, legacy=False):
        if not legacy:
            stage_snapshot(self.db, application_id=self.app, owner_id=self.owner, upload_dir=self.root)
        self.execute("UPDATE applications SET status='ELIGIBLE', submitted_at=now() WHERE id=:a",
                     a=self.app)
        self.db.commit()

    def read(self, **overrides):
        # A local test policy only. The API has not enabled verification.
        params = dict(reviewer_id=self.reviewer, assignment_id=self.assignment,
                      application_id=self.app, allowed_roles=frozenset({"CHAIR"}),
                      kind="degree", credential_id=self.degree, document_id=self.two)
        return verification_target(self.db, **{**params, **overrides})

    def test_exact_frozen_record_after_live_changes(self):
        self.freeze()
        (self.root / str(self.two)).unlink()
        self.execute("DELETE FROM credential_documents WHERE degree_id=:g", g=self.degree)
        self.execute("UPDATE degrees SET title='Edited' WHERE id=:g", g=self.degree)
        result = self.read()
        self.assertEqual(result["credential"]["title"], "Οικονομικά")
        self.assertEqual(result["document"]["id"], self.two)
        self.assertEqual(result["content"], b"second proof")
        self.assertEqual(self.read(document_id=self.one)["content"], b"first")
        self.assertNotIn("file_path", result["document"])

    def test_attached_but_unlinked_at_submission(self):
        self.execute("DELETE FROM credential_documents WHERE document_id=:d", d=self.two)
        self.freeze()
        self.execute("INSERT INTO credential_documents (degree_id, document_id) VALUES (:g, :d)",
                     g=self.degree, d=self.two)
        self.assertIsNone(self.read())

    def test_legacy_has_no_live_fallback(self):
        self.freeze(legacy=True)
        self.assertIsNone(self.read())

    def test_denied_actor_policy_and_cancellation(self):
        self.freeze()
        self.assertIsNone(self.read(reviewer_id=self.other))
        self.assertIsNone(self.read(allowed_roles=frozenset()))
        self.assertIsNotNone(self.read())
        self.execute("UPDATE committee_applications SET status='CANCELLED' WHERE id=:a",
                     a=self.assignment)
        self.assertIsNone(self.read())
