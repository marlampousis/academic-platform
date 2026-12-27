"""S08.2.9 — register a temporary candidate and exercise the owner APIs."""
import secrets
import unittest
from uuid import uuid4

from sqlalchemy import text

from db_setup import isolated_api_client, test_engine


class TestCandidateRegistration(unittest.TestCase):
    def test_registration_login_and_academic_edits(self):
        email = f"s08-{uuid4().hex}@example.org"
        password = secrets.token_urlsafe(24)
        with isolated_api_client() as (client, db):
            db.execute(text("""
                INSERT INTO roles (code, name) VALUES ('CANDIDATE', 'Candidate')
                ON CONFLICT (code) DO NOTHING
            """))
            account = dict(email=email, password=password, first_name="Synthetic",
                           last_name="Candidate")
            registered = client.post("/users/", json=account)
            self.assertEqual(registered.status_code, 201)
            user = registered.json()
            self.assertEqual(user["role"]["code"], "CANDIDATE")
            self.assertFalse({"password", "hashed_password"}.intersection(user))
            duplicate = client.post("/users/", json={**account, "email": email.upper()})
            self.assertEqual(duplicate.status_code, 400)
            login = client.post("/auth/login", json=dict(email=email, password=password))
            self.assertEqual(login.status_code, 200)
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}

            def request(method, path, status=200, **kwargs):
                response = client.request(method, path, headers=headers, **kwargs)
                self.assertEqual(response.status_code, status, f"{method} {path}")
                return response.json()

            me = request("GET", "/users/me")
            self.assertEqual((me["id"], me["email"]), (user["id"], email))
            profile = request("POST", "/profiles/", 201, json={"specialization": "Finance"})
            request("PUT", "/profiles/me", json={"specialization": "Χρηματοοικονομική"})
            db.expire_all()
            current = request("GET", "/profiles/me")
            self.assertEqual(current["id"], profile["id"])
            self.assertEqual(current["specialization"], "Χρηματοοικονομική")

            cases = [
                ("degrees", "PATCH", dict(degree_type="PhD", title="Finance",
                                          institution_name="Example University", end_year=2020),
                 dict(end_year=2021)),
                ("publications", "PUT", dict(title="Market study", publication_year=2022),
                 dict(title="Market study revised")),
                ("research-projects", "PUT", dict(title="Synthetic pilot", role="Researcher"),
                 dict(title="Synthetic pilot revised")),
                ("teaching-experience", "PUT", dict(course_title="Finance", academic_year="2022-2023"),
                 dict(course_title="Οικονομικά")),
            ]
            for group, method, original, changes in cases:
                with self.subTest(group=group):
                    created = request("POST", f"/{group}/", 201, json=original)
                    rid = created["id"]
                    request(method, f"/{group}/{rid}", json=changes)
                    db.expire_all()
                    records = request("GET", f"/{group}/me")
                    self.assertEqual(len(records), 1)
                    self.assertEqual(records[0]["id"], rid)
                    self.assertEqual(records[0]["profile_id"], profile["id"])
                    for key, value in {**original, **changes}.items():
                        self.assertEqual(records[0][key], value)

        with test_engine.connect() as conn:
            self.assertEqual(conn.execute(
                text("SELECT count(*) FROM users WHERE email = :email"), {"email": email}
            ).scalar_one(), 0)
