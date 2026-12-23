import unittest
from contextlib import ExitStack

from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestDegreeEdits(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, _ = stack.enter_context(isolated_api_client())
        self.owner, self.other = [
            {"Authorization": "Bearer " + create_access_token(str(fx[key]))}
            for key in ("candidate_id", "other_id")
        ]
        self.data = dict(degree_type="MSc", title="Finance", institution_name="University",
                         start_year=2020, end_year=2022)
        self.old = self.create(self.data)
        self.url = f"/degrees/{self.old['id']}"

    def create(self, data):
        result = self.client.post("/degrees/", headers=self.owner, json=data)
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def stored(self):
        result = self.client.get("/degrees/me", headers=self.owner)
        self.assertEqual(result.status_code, 200, result.text)
        return next(d for d in result.json() if d["id"] == self.old["id"])

    def test_owner_edit_keeps_identity_and_can_clear_optional_field(self):
        result = self.client.patch(self.url, headers=self.owner, json={
            "title": "  Χρηματοοικονομική  ", "end_year": None,
        })
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(self.stored(), {**self.old, "title": "Χρηματοοικονομική", "end_year": None})

    def test_partial_date_conflict_is_atomic(self):
        for change in ({"start_year": 2023}, {"end_year": 2019}):
            result = self.client.patch(self.url, headers=self.owner, json={**change, "title": "Changed"})
            self.assertEqual(result.status_code, 422, result.text)
            self.assertEqual(self.stored(), self.old)

    def test_duplicate_edit_preserves_original(self):
        self.create({**self.data, "title": "Economics"})
        result = self.client.patch(self.url, headers=self.owner, json={"title": "Economics"})
        self.assertEqual(result.status_code, 400, result.text)
        self.assertEqual(self.stored(), self.old)

    def test_guest_and_other_candidate_cannot_edit(self):
        for headers, expected in (({}, (401, 403)), (self.other, (404,))):
            result = self.client.patch(self.url, headers=headers, json={"title": "Changed"})
            self.assertIn(result.status_code, expected, result.text)
            self.assertEqual(self.stored(), self.old)

    def test_invalid_changes_preserve_original(self):
        for data in ({}, {"profile_id": 1}, {"title": None}, {"title": " "},
                     {"country": "x" * 101}, {"institution_name": "x" * 256}):
            result = self.client.patch(self.url, headers=self.owner, json=data)
            self.assertEqual(result.status_code, 422, result.text)
            self.assertEqual(self.stored(), self.old)
