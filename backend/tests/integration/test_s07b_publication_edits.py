import unittest
from contextlib import ExitStack

from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestPublicationEdits(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, _ = stack.enter_context(isolated_api_client())
        self.owner, self.other = [
            {"Authorization": "Bearer " + create_access_token(str(fx[key]))}
            for key in ("candidate_id", "other_id")
        ]
        response = self.client.post("/publications/", headers=self.owner,
                                    json={"title": "Ανάλυση", "publisher": "Press", "citation_count": 3})
        self.assertEqual(response.status_code, 201, response.text)
        self.original = response.json()
        self.url = f"/publications/{self.original['id']}"

    def read(self):
        response = self.client.get(self.url, headers=self.owner)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_invalid_edit_is_atomic(self):
        for change in ({"publisher": "x" * 256}, {"citation_count": 2147483648},
                       {"abstract": "invalid\x00text"}):
            result = self.client.put(self.url, headers=self.owner, json={"title": "Changed", **change})
            self.assertEqual(result.status_code, 422, result.text)
            self.assertEqual(self.read(), self.original)

    def test_guest_and_other_candidate_cannot_edit_or_delete(self):
        for actor, expected in (({}, (401, 403)), (self.other, (403,))):
            edit = self.client.put(self.url, headers=actor, json={"title": "Changed"})
            self.assertIn(edit.status_code, expected, edit.text)
            self.assertEqual(self.read(), self.original)
            delete = self.client.delete(self.url, headers=actor)
            self.assertIn(delete.status_code, expected, delete.text)
            self.assertEqual(self.read(), self.original)

    def test_owner_clear_preserves_omitted_fields(self):
        edit = self.client.put(self.url, headers=self.owner,
                               json={"publisher": "  ", "journal_name": "  Έρευνα  "})
        self.assertEqual(edit.status_code, 200, edit.text)
        self.assertEqual(self.read(), {**self.original, "publisher": None, "journal_name": "Έρευνα"})
