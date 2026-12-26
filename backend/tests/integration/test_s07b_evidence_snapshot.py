"""Read-only draft evidence collection in the isolated PostgreSQL transaction."""
import unittest
from contextlib import ExitStack
from uuid import uuid4

from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.applications.evidence_snapshot import collect_draft_evidence


class TestDraftEvidence(unittest.TestCase):
    def execute(self, sql, **params):
        return self.db.execute(text(sql), params)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.owner, self.other = fx["candidate_id"], fx["other_id"]
        self.app = fx["application_id"]
        self.profile = self.execute("""
            UPDATE applications SET status='DRAFT', submitted_at=NULL
            WHERE id=:a RETURNING profile_id
        """, a=self.app).scalar_one()
        self.kind = self.execute("""
            INSERT INTO document_types (name, code, is_active)
            VALUES (:name, :code, true) RETURNING id
        """, name=uuid4().hex, code=uuid4().hex).scalar_one()
        self.degree = self.execute("""
            INSERT INTO degrees (profile_id, degree_type, title, institution_name)
            VALUES (:p, 'PhD', 'Οικονομικά', 'Example') RETURNING id
        """, p=self.profile).scalar_one()

    def document(self, owner, attach=True):
        doc = self.execute("""
            INSERT INTO documents (user_id, file_name, file_path, file_type, document_type_id,
                                   upload_status, created_at)
            VALUES (:uid, 'proof.pdf', :path, 'application/pdf', :kind, 'UPLOADED', now())
            RETURNING id
        """, uid=owner, path=uuid4().hex, kind=self.kind).scalar_one()
        if attach:
            self.execute("""
                INSERT INTO application_documents (application_id, document_id, source, attached_at)
                VALUES (:a, :d, 'PROFILE', now())
            """, a=self.app, d=doc)
        self.execute("INSERT INTO credential_documents (degree_id, document_id) VALUES (:g, :d)",
                     g=self.degree, d=doc)
        return doc

    def capture(self):
        return collect_draft_evidence(self.db, application_id=self.app, owner_id=self.owner)

    def test_only_attached_evidence(self):
        self.document(self.owner, attach=False)
        doc = self.document(self.owner)
        data = self.capture()
        self.assertEqual([d["id"] for d in data["documents"]], [doc])
        self.assertNotIn("file_path", data["documents"][0])
        self.assertEqual(data["degrees"][0]["document_ids"], [doc])
        self.assertEqual(data, self.capture())

    def test_foreign_attachment_blocks_capture(self):
        self.document(self.other)
        with self.assertRaises(ValueError):
            self.capture()

    def test_no_cross_owner_or_historical_capture(self):
        with self.assertRaises(ValueError):
            collect_draft_evidence(self.db, application_id=self.app, owner_id=self.other)
        self.execute("UPDATE applications SET status='SUBMITTED', submitted_at=now() WHERE id=:a",
                     a=self.app)
        with self.assertRaises(ValueError):
            self.capture()

    def test_detached_result_survives_edit_and_unlink(self):
        doc = self.document(self.owner)
        before = self.capture()
        self.execute("UPDATE degrees SET title='Edited' WHERE id=:g", g=self.degree)
        self.execute("DELETE FROM credential_documents WHERE document_id=:d", d=doc)
        after = self.capture()
        self.assertEqual(before["degrees"][0]["title"], "Οικονομικά")
        self.assertEqual(before["degrees"][0]["document_ids"], [doc])
        self.assertEqual(after["degrees"][0]["title"], "Edited")
        self.assertEqual(after["degrees"][0]["document_ids"], [])

    def test_other_academic_records(self):
        self.execute("INSERT INTO publications (profile_id, title, citation_count) VALUES (:p, 'Paper', 0)",
                     p=self.profile)
        self.execute("""INSERT INTO research_projects (profile_id, title, funding_amount, currency)
                        VALUES (:p, 'Project', 123.45, 'EUR')""", p=self.profile)
        self.execute("INSERT INTO teaching_experience (profile_id, course_title) VALUES (:p, 'Data')",
                     p=self.profile)
        data = self.capture()
        self.assertEqual(data["publications"][0]["title"], "Paper")
        self.assertEqual(data["research_projects"][0]["funding_amount"], "123.45")
        self.assertEqual(data["teaching_experience"][0]["course_title"], "Data")
        self.assertEqual(data["documents"], [])
