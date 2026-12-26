"""Credential evidence authorization and PostgreSQL invariants."""
import unittest
from contextlib import ExitStack
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.core.security import create_access_token


class TestEvidenceLinks(unittest.TestCase):
    def scalar(self, sql, **values):
        return self.db.execute(text(sql), values).scalar_one()

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, self.db = stack.enter_context(isolated_api_client())
        owner, other = fx["candidate_id"], fx["other_id"]
        self.owner, self.other = [
            {"Authorization": "Bearer " + create_access_token(str(uid))}
            for uid in (owner, other)
        ]
        p = self.scalar("SELECT id FROM academic_profiles WHERE user_id=:uid", uid=owner)
        self.records = {
            "degree": self.scalar("""INSERT INTO degrees
                (profile_id, degree_type, title, institution_name)
                VALUES (:p, 'PhD', 'Proof test', 'Example') RETURNING id""", p=p),
            "publication": self.scalar("""INSERT INTO publications (profile_id, title, citation_count)
                VALUES (:p, 'Proof test', 0) RETURNING id""", p=p),
            "research_project": self.scalar("""INSERT INTO research_projects (profile_id, title)
                VALUES (:p, 'Proof test') RETURNING id""", p=p),
            "teaching_experience": self.scalar("""INSERT INTO teaching_experience (profile_id, course_title)
                VALUES (:p, 'Proof test') RETURNING id""", p=p),
        }
        kind = self.scalar("""INSERT INTO document_types (name, code, is_active)
            VALUES (:name, :code, true) RETURNING id""", name=uuid4().hex, code=uuid4().hex)
        self.doc, self.foreign = [
            self.scalar("""INSERT INTO documents
                (user_id, profile_id, file_name, file_path, file_type, document_type_id, upload_status, created_at)
                VALUES (:uid, :profile, 'proof.pdf', :path, 'application/pdf', :kind, 'UPLOADED', now())
                RETURNING id""", uid=uid, profile=profile, path=uuid4().hex, kind=kind)
            for uid, profile in ((owner, p), (other, None))
        ]
        self.db.commit()
        self.base = f"/documents/evidence/degree/{self.records['degree']}"

    def test_all_targets_and_idempotence(self):
        for kind, key in self.records.items():
            base = f"/documents/evidence/{kind}/{key}"
            for _ in range(2):
                response = self.client.put(f"{base}/{self.doc}", headers=self.owner)
                self.assertEqual(response.status_code, 204, response.text)
            self.assertEqual(self.client.get(base, headers=self.owner).json(), [self.doc])
        self.assertEqual(self.scalar(
            "SELECT count(*) FROM credential_documents WHERE document_id=:d", d=self.doc), 4)

    def test_guest_other_user_and_foreign_document(self):
        url = f"{self.base}/{self.doc}"
        self.assertIn(self.client.put(url).status_code, (401, 403))
        self.assertEqual(self.client.put(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.put(f"{self.base}/{self.foreign}", headers=self.owner).status_code, 404)
        self.assertEqual(self.scalar(
            "SELECT count(*) FROM credential_documents WHERE degree_id=:d", d=self.records["degree"]), 0)

    def test_unlink_preserves_document(self):
        url = f"{self.base}/{self.doc}"
        self.assertEqual(self.client.put(url, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.get(self.base, headers=self.other).status_code, 404)
        self.assertEqual(self.client.delete(url, headers=self.other).status_code, 404)
        self.assertEqual(self.client.get(self.base, headers=self.owner).json(), [self.doc])
        self.assertEqual(self.client.delete(url, headers=self.owner).status_code, 204)
        self.assertEqual(self.client.get(self.base, headers=self.owner).json(), [])
        self.assertEqual(self.scalar("SELECT id FROM documents WHERE id=:d", d=self.doc), self.doc)

    def test_database_requires_exactly_one_target(self):
        for degree, paper in ((None, None), (self.records["degree"], self.records["publication"])):
            with self.assertRaises(IntegrityError), self.db.begin_nested():
                self.db.execute(text("""INSERT INTO credential_documents
                    (document_id, degree_id, publication_id) VALUES (:d, :degree, :paper)"""),
                    dict(d=self.doc, degree=degree, paper=paper))
