
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from jose import jwt

from app.main import app
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.users.router import get_current_user


class TestJWTAuthentication(unittest.TestCase):

    def setUp(self):
        self.db = MagicMock()

        self.user = SimpleNamespace(
            id=1,
            email="candidate@example.com",
            first_name="Test",
            last_name="Candidate",
            role=SimpleNamespace(code="CANDIDATE"),
        )

        self.db.query.return_value.filter.return_value \
            .first.return_value = self.user

        self.previous_overrides = dict(
            app.dependency_overrides
        )

        app.dependency_overrides[get_db] = lambda: self.db

        app.dependency_overrides.pop(
            get_current_user, None
        )

        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

        app.dependency_overrides.clear()
        app.dependency_overrides.update(
            self.previous_overrides
        )

    def encode_token(self, payload):
        return jwt.encode(
            payload,
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )

    def future_expiration(self):
        return datetime.now(timezone.utc) + timedelta(
            minutes=10
        )

    def request_with_token(self, token):
        return self.client.get(
            "/users/me",
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

    def assert_invalid_token(self, token):
        response = self.request_with_token(token)

        self.assertEqual(response.status_code, 401)

        self.assertEqual(
            response.json()["detail"],
            "Invalid token",
        )

        self.assertEqual(
            response.headers.get("WWW-Authenticate"),
            "Bearer",
        )

    def test_valid_token_accepted(self):
        token = create_access_token(subject="1")

        response = self.request_with_token(token)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], 1)

        self.assertEqual(
            response.json()["role"]["code"],
            "CANDIDATE",
        )

    def test_missing_token_rejected(self):
        response = self.client.get("/users/me")

        self.assertIn(response.status_code, (401, 403))
        self.db.query.assert_not_called()

    def test_malformed_token_rejected(self):
        self.assert_invalid_token("invalid.jwt.token")
        self.db.query.assert_not_called()

    def test_invalid_signature_rejected(self):
        token = jwt.encode(
            {
                "sub": "1",
                "exp": self.future_expiration(),
            },
            "different-test-signing-key",
            algorithm=settings.ALGORITHM,
        )

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_expired_token_rejected(self):
        token = self.encode_token({
            "sub": "1",
            "exp": datetime.now(timezone.utc)
            - timedelta(minutes=10),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_missing_expiration_rejected(self):
        token = self.encode_token({
            "sub": "1",
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_missing_subject_rejected(self):
        token = self.encode_token({
            "exp": self.future_expiration(),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_non_numeric_subject_rejected(self):
        token = self.encode_token({
            "sub": "not-a-user-id",
            "exp": self.future_expiration(),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_integer_subject_rejected(self):
        token = self.encode_token({
            "sub": 1,
            "exp": self.future_expiration(),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_negative_subject_rejected(self):
        token = self.encode_token({
            "sub": "-1",
            "exp": self.future_expiration(),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_zero_subject_rejected(self):
        token = self.encode_token({
            "sub": "0",
            "exp": self.future_expiration(),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_oversized_subject_rejected(self):
        token = self.encode_token({
            "sub": "2147483648",
            "exp": self.future_expiration(),
        })

        self.assert_invalid_token(token)
        self.db.query.assert_not_called()

    def test_nonexistent_user_rejected(self):
        self.db.query.return_value.filter.return_value \
            .first.return_value = None

        token = create_access_token(subject="999999")

        self.assert_invalid_token(token)

        self.db.query.assert_called_once()


if __name__ == "__main__":
    unittest.main()
