import unittest
from contextlib import ExitStack
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import text

from db_setup import isolated_api_client


class TestUserInputs(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.db.execute(text("""
            INSERT INTO roles (code, name)
            SELECT 'CANDIDATE', 'Candidate'
            WHERE NOT EXISTS (SELECT 1 FROM roles WHERE code='CANDIDATE')
        """))
        self.email = f"s07b-{uuid4().hex}@example.com"
        self.data = dict(first_name="  Μαρία ", last_name="  Example ",
                         email=self.email, password="synthetic-only")
        # Isolate identity matching from the password hashing backend.
        stack.enter_context(patch("app.users.service.hash_password", return_value="test-hash"))
        self.verify = stack.enter_context(patch("app.auth.router.verify_password", return_value=True))

    def register(self, expected, **changes):
        response = self.client.post("/users/", json={**self.data, **changes})
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def login(self, expected, email=None):
        response = self.client.post("/auth/login", json={
            "email": email or ("  " + self.email.upper() + "  "), "password": self.data["password"]
        })
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def test_normalize_registration_and_login(self):
        user = self.register(201, email=" " + self.email.upper() + " ")
        self.assertEqual(user["first_name"], "Μαρία")
        self.assertEqual(user["last_name"], "Example")
        self.assertEqual(user["email"], self.email)
        self.assertEqual(user["role"]["code"], "CANDIDATE")
        self.assertIn("access_token", self.login(200))
        self.verify.assert_called_once_with(self.data["password"], "test-hash")
        self.register(400)

    def test_invalid_names_rejected_before_registration(self):
        for field in ("first_name", "last_name"):
            for value in ("   ", "a" * 101):
                self.register(422, **{field: value})
        self.register(201, first_name="a" * 100)

    def test_legacy_mixed_case_account(self):
        user = self.register(201)
        self.db.execute(text("UPDATE users SET email=:email WHERE id=:uid"),
                        {"email": self.email.upper(), "uid": user["id"]})
        self.register(400)
        self.assertIn("access_token", self.login(200, self.email))

    def test_ambiguous_accounts_block_login_and_registration(self):
        user = self.register(201)
        self.db.execute(text("""
            INSERT INTO users (first_name, last_name, email, hashed_password, role_id)
            SELECT first_name, last_name, :email, hashed_password, role_id
            FROM users WHERE id=:uid
        """), {"email": self.email.upper(), "uid": user["id"]})
        self.register(400)
        self.assertEqual(self.login(401)["detail"], "Invalid email or password")
        self.verify.assert_not_called()

    def account(self, uid):
        return self.db.execute(text("""
            SELECT is_active, created_at, updated_at, last_login_at
            FROM users WHERE id=:uid
        """), {"uid": uid}).one()

    def disable(self, uid):
        self.db.execute(text("UPDATE users SET is_active=false WHERE id=:uid"), {"uid": uid})
        self.db.commit()

    def test_registration_ignores_server_managed_fields(self):
        uid = self.register(201, is_active=False, last_login_at="2000-01-01T00:00:00Z")["id"]
        row = self.account(uid)
        self.assertTrue(row.is_active)
        self.assertIsNotNone(row.created_at.tzinfo)
        self.assertIsNotNone(row.updated_at.tzinfo)
        self.assertIsNone(row.last_login_at)

    def test_login_updates_only_last_login(self):
        uid = self.register(201)["id"]
        before = self.account(uid)
        self.login(200)
        after = self.account(uid)
        self.assertIsNotNone(after.last_login_at.tzinfo)
        self.assertEqual(before[:3], after[:3])

    def test_wrong_password_preserves_last_login(self):
        uid = self.register(201)["id"]
        self.login(200)
        before = self.account(uid)
        self.verify.return_value = False
        self.login(401)
        self.assertEqual(self.account(uid), before)

    def test_disabled_account_cannot_login(self):
        uid = self.register(201)["id"]
        self.disable(uid)
        before = self.account(uid)
        self.assertEqual(self.login(401)["detail"], "Invalid email or password")
        self.assertEqual(self.account(uid), before)

    def test_previously_issued_token_denied_while_disabled(self):
        uid = self.register(201)["id"]
        headers = {"Authorization": "Bearer " + self.login(200)["access_token"]}
        self.assertEqual(self.client.get("/users/me", headers=headers).status_code, 200)
        self.disable(uid)
        self.assertEqual(self.client.get("/users/me", headers=headers).status_code, 401)
        self.assertEqual(self.client.put("/profiles/me", headers=headers,
                                         json={"biography": "Blocked"}).status_code, 401)

    def test_disabled_during_password_check(self):
        uid = self.register(201)["id"]

        def disable_before_write(*args):
            self.disable(uid)
            return True

        self.verify.side_effect = disable_before_write
        self.login(401)
        self.assertIsNone(self.account(uid).last_login_at)
