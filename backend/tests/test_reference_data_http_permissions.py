
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.users.router import get_current_user


WRITE_ENDPOINTS = [
    ("POST", "/departments/"),

    ("POST", "/academic-ranks/"),
    ("PUT", "/academic-ranks/999999"),
    ("DELETE", "/academic-ranks/999999"),

    ("POST", "/employment-types/"),
    ("PUT", "/employment-types/999999"),
    ("DELETE", "/employment-types/999999"),

    ("POST", "/position-statuses/"),
    ("PUT", "/position-statuses/999999"),
    ("DELETE", "/position-statuses/999999"),

    ("POST", "/document-types/"),
    ("PUT", "/document-types/999999"),
    ("DELETE", "/document-types/999999"),
]


PUBLIC_READ_ENDPOINTS = [
    "/departments/",
    "/departments/999999",
    "/departments/institution/999999",

    "/academic-ranks/",
    "/academic-ranks/999999",

    "/employment-types/",
    "/employment-types/code/TEST_MISSING",
    "/employment-types/999999",

    "/position-statuses/",
    "/position-statuses/code/TEST_MISSING",
    "/position-statuses/999999",

    "/document-types/",
    "/document-types/active",
    "/document-types/code/TEST_MISSING",
    "/document-types/999999",
]


class TestReferenceDataHTTPPermissions(unittest.TestCase):

    def setUp(self):
        self.db = MagicMock()

        self.query = self.db.query.return_value
        self.query.filter.return_value = self.query
        self.query.order_by.return_value = self.query
        self.query.first.return_value = None
        self.query.all.return_value = []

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

    def set_user(self, role):
        user = SimpleNamespace(
            id=1,
            role=SimpleNamespace(code=role),
        )

        app.dependency_overrides[
            get_current_user
        ] = lambda: user

    def request(self, method, path):
        if method in {"POST", "PUT"}:
            return self.client.request(
                method,
                path,
                json={},
            )

        return self.client.request(method, path)

    def assert_no_database_writes(self):
        self.db.add.assert_not_called()
        self.db.delete.assert_not_called()
        self.db.commit.assert_not_called()

    def test_guest_cannot_modify_reference_data(self):

        for method, path in WRITE_ENDPOINTS:
            with self.subTest(method=method, path=path):

                response = self.request(method, path)

                self.assertIn(
                    response.status_code,
                    (401, 403),
                )

        self.assert_no_database_writes()

    def test_candidate_cannot_modify_reference_data(self):

        self.set_user("CANDIDATE")

        for method, path in WRITE_ENDPOINTS:
            with self.subTest(method=method, path=path):

                response = self.request(method, path)

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assert_no_database_writes()

    def test_reviewer_cannot_modify_reference_data(self):

        self.set_user("REVIEWER")

        for method, path in WRITE_ENDPOINTS:
            with self.subTest(method=method, path=path):

                response = self.request(method, path)

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assert_no_database_writes()

    def test_institution_admin_cannot_modify_reference_data(
        self
    ):

        self.set_user("INSTITUTION_ADMIN")

        for method, path in WRITE_ENDPOINTS:
            with self.subTest(method=method, path=path):

                response = self.request(method, path)

                self.assertEqual(
                    response.status_code,
                    403,
                )

        self.assert_no_database_writes()

    def test_super_admin_reaches_request_validation_or_lookup(
        self
    ):

        self.set_user("SUPER_ADMIN")

        for method, path in WRITE_ENDPOINTS:
            with self.subTest(method=method, path=path):

                response = self.request(method, path)

                if method == "POST":
                    self.assertEqual(
                        response.status_code,
                        422,
                    )

                elif method == "DELETE":
                    self.assertEqual(
                        response.status_code,
                        404,
                    )

                else:
                    self.assertIn(
                        response.status_code,
                        (404, 422),
                    )

        self.assert_no_database_writes()

    def test_public_reference_data_reads_remain_available(
        self
    ):

        for path in PUBLIC_READ_ENDPOINTS:
            with self.subTest(path=path):

                response = self.client.get(path)

                self.assertIn(
                    response.status_code,
                    (200, 404),
                )

        self.assert_no_database_writes()


if __name__ == "__main__":
    unittest.main()
