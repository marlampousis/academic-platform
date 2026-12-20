import unittest
from uuid import uuid4

from sqlalchemy import text

from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestProfileDOI(unittest.TestCase):
    def test_create_edit_legacy_and_shared_doi(self):
        with evaluation_concurrency_fixture() as fx, isolated_api_client() as (client, db):
            owner = fx["candidate_id"]

            def headers(uid):
                return {"Authorization": "Bearer " + create_access_token(str(uid))}

            def create(uid, title, doi):
                return client.post("/publications/", headers=headers(uid),
                                   json={"title": title, "doi": doi})

            prefix = "10.1234/" + uuid4().hex
            first = create(owner, "First", "https://doi.org/" + prefix.upper())
            self.assertEqual(first.status_code, 201, first.text)
            self.assertEqual(first.json()["doi"], prefix)
            self.assertEqual(create(owner, "Duplicate", prefix).status_code, 400)
            second = create(owner, "Second", prefix + "-2")
            self.assertEqual(second.status_code, 201, second.text)
            path = "/publications/" + str(second.json()["id"])
            same = client.put(path, headers=headers(owner), json={"doi": prefix + "-2"})
            self.assertEqual(same.status_code, 200, same.text)

            # Simulate a pre-validation record that stored the full resolver URL.
            db.execute(text("UPDATE publications SET doi=:url WHERE id=:id"),
                       {"url": "https://doi.org/" + prefix.upper(), "id": first.json()["id"]})
            denied = client.put(path, headers=headers(owner), json={"doi": "doi:" + prefix})
            self.assertEqual(denied.status_code, 400, denied.text)
            self.assertEqual(client.get(path, headers=headers(owner)).json()["doi"], prefix + "-2")

            coauthor = db.execute(text("""
                INSERT INTO users (first_name, last_name, email, hashed_password, role_id)
                SELECT 'Test', 'Coauthor', :email, 'disabled', role_id FROM users WHERE id=:uid
                RETURNING id
            """), {"email": f"doi-{uuid4().hex}@example.org", "uid": owner}).scalar_one()
            db.execute(text("INSERT INTO academic_profiles (user_id) VALUES (:uid)"),
                       {"uid": coauthor})
            shared = create(coauthor, "First", prefix)
            self.assertEqual(shared.status_code, 201, shared.text)
