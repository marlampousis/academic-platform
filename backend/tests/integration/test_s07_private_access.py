"""S07.6: real JWT requests against isolated PostgreSQL test records."""
import unittest
from contextlib import ExitStack
from uuid import uuid4

from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.core.security import create_access_token


class TestS07PrivateAccess(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        # Close the isolated session before removing the shared workflow fixture.
        fixture = stack.enter_context(evaluation_concurrency_fixture())
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.application = fixture["application_id"]
        self.profile = self.scalar(
            "SELECT id FROM academic_profiles WHERE user_id=:uid",
            uid=fixture["candidate_id"],
        )
        self.other = self.new_user("CANDIDATE")
        self.scalar(
            "INSERT INTO academic_profiles (user_id) VALUES (:uid) RETURNING id",
            uid=self.other,
        )
        users = {
            "owner": fixture["candidate_id"],
            "assigned": fixture["reviewer_id"],
            "other": self.other,
            "unassigned": self.new_user("REVIEWER"),
            "admin": self.new_user("SUPER_ADMIN"),
        }
        self.headers = {"guest": {}}
        for actor, uid in users.items():
            token = create_access_token(str(uid))
            self.headers[actor] = {"Authorization": f"Bearer {token}"}

    def scalar(self, sql, **params):
        return self.db.execute(text(sql), params).scalar_one()

    def new_user(self, role):
        return self.scalar(
            """INSERT INTO users (first_name, last_name, email, hashed_password, role_id)
               SELECT 'Test', 'Access', :email, 'disabled', id FROM roles
               WHERE code=:role RETURNING id""",
            email=f"s07-{uuid4().hex}@example.org", role=role,
        )

    def add_degree(self):
        return self.scalar(
            """INSERT INTO degrees (profile_id, degree_type, title, institution_name)
               VALUES (:p, 'PhD', 'Data Science', 'Example University') RETURNING id""",
            p=self.profile,
        )

    def test_direct_profile_and_credential_access(self):
        p = self.profile
        paths = {f"/profiles/{p}": (p, False)}
        for path, sql in [
            ("degrees", None),
            ("publications", "INSERT INTO publications (profile_id, title, citation_count) "
             "VALUES (:p, 'Example paper', 0) RETURNING id"),
            ("research-projects", "INSERT INTO research_projects (profile_id, title) "
             "VALUES (:p, 'Example project') RETURNING id"),
            ("teaching-experience", "INSERT INTO teaching_experience (profile_id, course_title) "
             "VALUES (:p, 'Statistics') RETURNING id"),
        ]:
            item = self.scalar(sql, p=p) if sql else self.add_degree()
            paths[f"/{path}/profile/{p}"] = (item, True)
            if sql:
                paths[f"/{path}/{item}"] = (item, False)

        for path, (expected, collection) in paths.items():
            for actor, headers in self.headers.items():
                with self.subTest(path=path, actor=actor):
                    response = self.client.get(path, headers=headers)
                    if actor == "guest":
                        self.assertIn(response.status_code, (401, 403))
                    elif actor in ("owner", "admin"):
                        self.assertEqual(response.status_code, 200, response.text)
                        body = response.json()
                        rows = body if collection else [body]
                        self.assertIn(expected, [row["id"] for row in rows])
                    else:
                        # Committee access to assigned evidence is a separate API.
                        self.assertEqual(response.status_code, 404, response.text)

    def test_other_candidate_cannot_delete_degree(self):
        degree = self.add_degree()
        sql = "SELECT to_jsonb(d) FROM degrees d WHERE id=:id"
        before = self.scalar(sql, id=degree)
        response = self.client.delete(f"/degrees/{degree}", headers=self.headers["other"])
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.scalar(sql, id=degree), before)

    def test_owner_only_application_and_document_routes(self):
        path = f"/applications/{self.application}"
        for url in (path, path + "/documents"):
            for actor, headers in self.headers.items():
                with self.subTest(url=url, actor=actor):
                    response = self.client.get(url, headers=headers)
                    if actor == "guest":
                        self.assertIn(response.status_code, (401, 403))
                    else:
                        expected = 200 if actor == "owner" else 403
                        self.assertEqual(response.status_code, expected, response.text)

    def test_denied_application_delete_preserves_row(self):
        sql = "SELECT to_jsonb(a) FROM applications a WHERE id=:id"
        before = self.scalar(sql, id=self.application)
        for actor in ("other", "assigned", "unassigned", "admin"):
            with self.subTest(actor=actor):
                response = self.client.delete(
                    f"/applications/{self.application}", headers=self.headers[actor]
                )
                self.assertEqual(response.status_code, 403, response.text)
                self.assertEqual(self.scalar(sql, id=self.application), before)
