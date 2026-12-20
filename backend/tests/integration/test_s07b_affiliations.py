import unittest
from contextlib import ExitStack
from uuid import uuid4

from sqlalchemy import text

from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestAffiliations(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, db = stack.enter_context(isolated_api_client())
        self.headers = {
            actor: {"Authorization": "Bearer " + create_access_token(str(fx[actor]))}
            for actor in ("candidate_id", "reviewer_id", "admin_id")
        }
        position = db.execute(text("""
            SELECT p.id, p.institution_id, p.department_id
            FROM academic_positions p JOIN evaluation_committees c ON c.position_id=p.id
            WHERE c.id=:cid
        """), {"cid": fx["committee_id"]}).one()
        self.url = f"/positions/{position.id}"
        self.original = dict(institution_id=position.institution_id, department_id=position.department_id)
        suffix = uuid4().hex[:12]
        inst = db.execute(text("""
            INSERT INTO institutions (name_el, institution_type, country, is_active)
            VALUES (:name, 'UNIVERSITY', 'Greece', true) RETURNING id
        """), {"name": f"S07B University {suffix}"}).scalar_one()
        dept = db.execute(text("""
            INSERT INTO departments (name_el, institution_id, department_type, is_active)
            VALUES (:name, :inst, 'ACADEMIC', true) RETURNING id
        """), {"name": f"S07B Department {suffix}", "inst": inst}).scalar_one()
        self.other = dict(institution_id=inst, department_id=dept)

    def request(self, method, url, expected, data=None, actor="candidate_id"):
        response = self.client.request(method, url, headers=self.headers[actor], json=data)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def test_create_rejects_mismatch_then_infers_omitted_institution(self):
        dept = self.other["department_id"]
        self.request("POST", "/profiles/", 400, {**self.original, "department_id": dept}, "reviewer_id")
        self.request("GET", "/profiles/me", 404, actor="reviewer_id")
        created = self.request("POST", "/profiles/", 201, {"department_id": dept}, "reviewer_id")
        self.assertEqual(created["institution_id"], self.other["institution_id"])

    def test_profile_partial_edits_and_clearing(self):
        url = "/profiles/me"
        old = self.request("PUT", url, 200, self.original)
        for key, value in self.other.items():
            self.request("PUT", url, 400, {key: value, "biography": "Must not persist"})
        self.request("PUT", url, 400, {"institution_id": None})
        self.assertEqual(self.request("GET", url, 200), old)
        cleared = self.request("PUT", url, 200, {"institution_id": None, "department_id": None})
        self.assertIsNone(cleared["department_id"])
        self.assertIsNone(cleared["institution_id"])
        updated = self.request("PUT", url, 200, {"department_id": self.other["department_id"]})
        self.assertEqual(updated["institution_id"], self.other["institution_id"])

    def test_missing_references_do_not_change_profile(self):
        url = "/profiles/me"
        old = self.request("GET", url, 200)
        for key in self.original:
            self.request("PUT", url, 404, {key: -1})
        self.assertEqual(self.request("GET", url, 200), old)

    def test_position_requires_consistent_pair(self):
        old = self.request("GET", self.url, 200)
        for key, value in self.other.items():
            self.request("PUT", self.url, 400, {key: value, "title": "Must not persist"}, "admin_id")
            self.request("PUT", self.url, 404, {key: -1}, "admin_id")
        self.assertEqual(self.request("GET", self.url, 200), old)
        updated = self.request("PUT", self.url, 200, self.other, "admin_id")
        for key, value in self.other.items():
            self.assertEqual(updated[key], value)
