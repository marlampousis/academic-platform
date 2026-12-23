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
        self.uid = fx["candidate_id"]
        self.client, self.db = stack.enter_context(isolated_api_client())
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

    def test_create_and_read_publication_metadata(self):
        self.assertEqual(self.original["publication_status"], "UNKNOWN")
        self.assertIsNone(self.original["peer_reviewed"])
        data = dict(title="Risk", publication_status="ACCEPTED", authors=["Ανθή", "Alex"],
                    author_position=2, is_corresponding_author=False, peer_reviewed=True,
                    keywords=["Risk", "Ανάλυση"])
        result = self.client.post("/publications/", headers=self.owner, json=data)
        self.assertEqual(result.status_code, 201, result.text)
        saved = self.client.get("/publications/" + str(result.json()["id"]), headers=self.owner)
        self.assertEqual(saved.status_code, 200, saved.text)
        for key, value in data.items():
            self.assertEqual(saved.json()[key], value)

    def test_author_position_uses_stored_list(self):
        result = self.client.put(self.url, headers=self.owner, json={"authors": ["A", "B"]})
        self.assertEqual(result.status_code, 200, result.text)
        result = self.client.put(self.url, headers=self.owner, json={"author_position": 2})
        self.assertEqual(result.status_code, 200, result.text)
        old = self.read()
        for change in ({"authors": ["B", "A"]}, {"authors": None}, {"author_position": 3}):
            denied = self.client.put(self.url, headers=self.owner, json={**change, "title": "Changed"})
            self.assertEqual(denied.status_code, 422, denied.text)
            self.assertEqual(self.read(), old)

    def test_metadata_clear_and_ownership(self):
        data = dict(authors=["A"], author_position=1, keywords=["AI", "ai"],
                    publication_status="PREPRINT", peer_reviewed=False)
        response = self.client.put(self.url, headers=self.owner, json=data)
        self.assertEqual(response.status_code, 200, response.text)
        old = self.read()
        self.assertEqual(old["keywords"], ["AI"])
        self.assertIs(old["peer_reviewed"], False)
        clear = dict(authors=None, author_position=None, keywords=None, peer_reviewed=None)
        self.assertEqual(self.client.put(self.url, headers=self.other, json=clear).status_code, 403)
        self.assertEqual(self.read(), old)
        self.assertEqual(self.client.put(self.url, headers=self.owner, json=clear).status_code, 200)
        self.assertEqual(self.read(), {**old, **clear})

    def test_publication_context_uses_metadata_without_author_names(self):
        from app.ai.services.candidate_context_service import get_candidate_academic_context

        data = dict(authors=["First", "Second"], author_position=2, is_corresponding_author=False,
                    publication_status="PUBLISHED", peer_reviewed=True, keywords=["Αγορά"])
        edit = self.client.put(self.url, headers=self.owner, json=data)
        self.assertEqual(edit.status_code, 200, edit.text)
        self.db.expire_all()
        context = get_candidate_academic_context(
            self.db, profile_id=self.original["profile_id"], expected_user_id=self.uid)
        record = next(p for p in context.publications if p.id == self.original["id"])
        self.assertEqual(record.author_count, 2)
        self.assertNotIn("authors", record.model_dump())
        for key in data.keys() - {"authors"}:
            self.assertEqual(getattr(record, key), data[key])
