"""Exercise upload storage in a temporary directory and isolated PostgreSQL session."""
import unittest
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from docx import Document
from fastapi import HTTPException
from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.core.security import create_access_token


class TestDocumentUploads(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.folder = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch("app.documents.router.UPLOAD_DIR", str(self.folder)))
        self.owner, self.other = [
            {"Authorization": "Bearer " + create_access_token(str(fx[key]))}
            for key in ("candidate_id", "other_id")
        ]
        self.proof = self.kind(uuid4().hex)
        self.db.commit()
        self.initial = self.count()

    def kind(self, code, active=True):
        return self.db.execute(text("""
            INSERT INTO document_types (name, code, is_active)
            VALUES (:name, :code, :active)
            ON CONFLICT (code) DO UPDATE SET is_active = EXCLUDED.is_active
            RETURNING id
        """), dict(name=uuid4().hex, code=code, active=active)).scalar_one()

    def count(self):
        return self.db.execute(text("SELECT count(*) FROM documents")).scalar_one()

    def upload(self, kind=None, content=b"%PDF-1.4", headers=None):
        return self.client.post(
            "/documents/upload", headers=self.owner if headers is None else headers,
            files={"file": ("proof.pdf", content, "application/pdf")},
            data={} if kind is None else {"document_type_id": str(kind)},
        )

    def unchanged(self):
        self.assertEqual(self.count(), self.initial)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_cv_default(self):
        cv = self.kind("CV")
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["document_type_id"], cv)

    def test_explicit_type_and_private_access(self):
        result = self.upload(self.proof)
        self.assertEqual(result.status_code, 201, result.text)
        row = result.json()
        self.assertEqual(row["document_type_id"], self.proof)
        self.assertEqual(row["upload_status"], "UPLOADED")
        self.assertEqual(self.count(), self.initial + 1)
        self.assertEqual(next(self.folder.iterdir()).read_bytes(), b"%PDF-1.4")
        other = self.client.get("/documents/me", headers=self.other)
        self.assertEqual(other.status_code, 200, other.text)
        self.assertNotIn(row["id"], [item["id"] for item in other.json()])
        denied = self.client.post(f"/documents/{row['id']}/extract-text", headers=self.other)
        self.assertEqual(denied.status_code, 403, denied.text)
        self.assertEqual(self.db.execute(text(
            "SELECT upload_status FROM documents WHERE id=:id"
        ), {"id": row["id"]}).scalar_one(), "UPLOADED")

    def test_invalid_or_inactive_type(self):
        inactive = self.kind(uuid4().hex, False)
        for value in (0, inactive, 2147483647):
            with self.subTest(value=value):
                self.assertEqual(self.upload(value).status_code, 422)
                self.unchanged()

    def test_guest_and_empty_file(self):
        self.assertIn(self.upload(self.proof, headers={}).status_code, (401, 403))
        self.unchanged()
        self.assertEqual(self.upload(self.proof, b"").status_code, 422)
        self.unchanged()

    def test_failed_commit_removes_file_and_row(self):
        with patch.object(self.db, "commit", side_effect=HTTPException(409, "Simulated")):
            response = self.upload(self.proof)
        self.assertEqual(response.status_code, 409, response.text)
        self.unchanged()

    def test_docx_round_trip_and_extraction(self):
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        doc = Document()
        doc.add_paragraph("Synthetic evidence")
        stream = BytesIO()
        doc.save(stream)
        result = self.client.post(
            "/documents/upload", headers=self.owner,
            files={"file": ("proof.docx", stream.getvalue(), mime)},
            data={"document_type_id": str(self.proof)},
        )
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["file_type"], mime)
        self.db.expire_all()
        response = self.client.post(
            f"/documents/{result.json()['id']}/extract-text", headers=self.owner
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["extracted_text"], "Synthetic evidence")
