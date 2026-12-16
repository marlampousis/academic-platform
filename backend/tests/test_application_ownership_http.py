
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.users.router import get_current_user


APPLICATIONS = "app.applications.router"
DOCUMENTS = "app.application_documents.router"


class TestApplicationOwnershipHTTP(unittest.TestCase):

    def setUp(self):
        self.db = MagicMock()

        self.application = SimpleNamespace(
            id=10,
            user_id=1,
            profile_id=5,
            position_id=20,
            status="DRAFT",
        )

        self.previous_overrides = dict(
            app.dependency_overrides
        )

        self.addCleanup(self.restore_overrides)

        app.dependency_overrides[get_db] = lambda: self.db

        app.dependency_overrides.pop(
            get_current_user, None
        )

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def restore_overrides(self):
        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            self.previous_overrides
        )

    def set_user(self, user_id, role):
        user = SimpleNamespace(
            id=user_id,
            email="user@example.test",
            role=SimpleNamespace(code=role),
        )

        app.dependency_overrides[
            get_current_user
        ] = lambda: user

    def test_guest_cannot_create_application(self):

        with patch(
            f"{APPLICATIONS}.get_position_by_id"
        ) as service:

            response = self.client.post(
                "/applications/",
                json={"position_id": 20},
            )

            self.assertIn(
                response.status_code,
                (401, 403),
            )

            service.assert_not_called()

    def test_non_candidate_roles_cannot_create_application(self):

        for role in (
            "REVIEWER",
            "INSTITUTION_ADMIN",
            "SUPER_ADMIN",
        ):

            with self.subTest(role=role):

                self.set_user(2, role)

                with patch(
                    f"{APPLICATIONS}.get_position_by_id"
                ) as service:

                    response = self.client.post(
                        "/applications/",
                        json={"position_id": 20},
                    )

                    self.assertEqual(
                        response.status_code,
                        403,
                        response.text,
                    )

                    service.assert_not_called()

    def test_candidate_reaches_position_lookup(self):

        self.set_user(1, "CANDIDATE")

        with patch(
            f"{APPLICATIONS}.get_position_by_id",
            return_value=None,
        ) as service:

            response = self.client.post(
                "/applications/",
                json={"position_id": 20},
            )

            self.assertEqual(response.status_code, 404)

            self.assertEqual(
                response.json()["detail"],
                "Position not found",
            )

            service.assert_called_once_with(
                self.db, 20
            )

    def test_other_candidate_cannot_read_application(self):

        self.set_user(2, "CANDIDATE")

        with patch(
            f"{APPLICATIONS}.get_application_by_id",
            return_value=self.application,
        ):

            response = self.client.get(
                "/applications/10"
            )

        self.assertEqual(response.status_code, 403)

    def test_other_candidate_cannot_validate_application(self):

        self.set_user(2, "CANDIDATE")

        with (
            patch(
                f"{APPLICATIONS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{APPLICATIONS}.validate_application"
            ) as service,
        ):

            response = self.client.get(
                "/applications/10/validation"
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_other_candidate_cannot_submit_application(self):

        self.set_user(2, "CANDIDATE")

        with (
            patch(
                f"{APPLICATIONS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{APPLICATIONS}.validate_application"
            ) as validation,
            patch(
                f"{APPLICATIONS}.submit_application"
            ) as submission,
            patch(
                f"{APPLICATIONS}.send_email"
            ) as email,
        ):

            response = self.client.post(
                "/applications/10/submit"
            )

        self.assertEqual(response.status_code, 403)

        validation.assert_not_called()
        submission.assert_not_called()
        email.assert_not_called()

    def test_other_candidate_cannot_delete_application(self):

        self.set_user(2, "CANDIDATE")

        with (
            patch(
                f"{APPLICATIONS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{APPLICATIONS}.delete_application"
            ) as service,
        ):

            response = self.client.delete(
                "/applications/10"
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_owner_cannot_delete_submitted_application(self):

        self.set_user(1, "CANDIDATE")
        self.application.status = "SUBMITTED"

        with (
            patch(
                f"{APPLICATIONS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{APPLICATIONS}.delete_application"
            ) as service,
        ):

            response = self.client.delete(
                "/applications/10"
            )

        self.assertEqual(response.status_code, 400)
        service.assert_not_called()

    def test_other_candidate_cannot_read_application_documents(self):

        self.set_user(2, "CANDIDATE")

        with (
            patch(
                f"{DOCUMENTS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{DOCUMENTS}.get_application_documents"
            ) as service,
        ):

            response = self.client.get(
                "/applications/10/documents"
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_other_candidate_cannot_attach_documents(self):

        self.set_user(2, "CANDIDATE")

        with (
            patch(
                f"{DOCUMENTS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{DOCUMENTS}.get_document_by_id"
            ) as lookup,
            patch(
                f"{DOCUMENTS}.create_application_document"
            ) as service,
        ):

            response = self.client.post(
                "/applications/10/documents",
                json={"document_id": 30},
            )

        self.assertEqual(response.status_code, 403)

        lookup.assert_not_called()
        service.assert_not_called()

    def test_owner_cannot_attach_another_users_document(self):

        self.set_user(1, "CANDIDATE")

        foreign_document = SimpleNamespace(
            id=30,
            user_id=2,
            document_type_id=1,
        )

        with (
            patch(
                f"{DOCUMENTS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{DOCUMENTS}.get_document_by_id",
                return_value=foreign_document,
            ),
            patch(
                f"{DOCUMENTS}.create_application_document"
            ) as service,
        ):

            response = self.client.post(
                "/applications/10/documents",
                json={"document_id": 30},
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_other_candidate_cannot_remove_documents(self):

        self.set_user(2, "CANDIDATE")

        with (
            patch(
                f"{DOCUMENTS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{DOCUMENTS}.delete_application_document"
            ) as service,
        ):

            response = self.client.delete(
                "/applications/10/documents/30"
            )

        self.assertEqual(response.status_code, 403)
        service.assert_not_called()

    def test_owner_cannot_remove_attachment_from_another_application(self):

        self.set_user(1, "CANDIDATE")

        foreign_attachment = SimpleNamespace(
            id=30,
            application_id=99,
        )

        with (
            patch(
                f"{DOCUMENTS}.get_application_by_id",
                return_value=self.application,
            ),
            patch(
                f"{DOCUMENTS}.get_application_document_by_id",
                return_value=foreign_attachment,
            ),
            patch(
                f"{DOCUMENTS}.delete_application_document"
            ) as service,
        ):

            response = self.client.delete(
                "/applications/10/documents/30"
            )

        self.assertEqual(response.status_code, 404)
        service.assert_not_called()


if __name__ == "__main__":
    unittest.main()
