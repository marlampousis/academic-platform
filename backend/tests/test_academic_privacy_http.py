
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.users.router import get_current_user


PROFILE_ID = 10
OWNER_ID = 1

ENDPOINTS = [
    "/profiles/10",
    "/degrees/profile/10",
    "/publications/profile/10",
    "/publications/20",
    "/research-projects/profile/10",
    "/research-projects/20",
    "/teaching-experience/profile/10",
    "/teaching-experience/20",
    "/metrics/profile/10",
    "/summaries/profile/10",
]


class TestAcademicPrivacyHTTP(unittest.TestCase):

    def setUp(self):
        self.db = MagicMock()

        self.profile = SimpleNamespace(
            id=PROFILE_ID,
            user_id=OWNER_ID,
        )

        self.record = SimpleNamespace(
            id=20,
            profile_id=PROFILE_ID,
        )

        self.previous_overrides = dict(
            app.dependency_overrides
        )

        self.addCleanup(self.restore_overrides)

        app.dependency_overrides[get_db] = lambda: self.db

        app.dependency_overrides.pop(
            get_current_user, None
        )

        self.mock_profile_lookup = self.start_patch(
            "app.auth.profile_permissions.get_profile_by_id",
            self.profile,
        )

        self.start_patch(
            "app.publications.router.get_publication_by_id",
            self.record,
        )

        self.start_patch(
            "app.research_projects.router.get_research_project_by_id",
            self.record,
        )

        self.start_patch(
            "app.teaching_experience.router.get_teaching_experience_by_id",
            self.record,
        )

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def start_patch(self, target, result):
        patcher = patch(target, return_value=result)
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def restore_overrides(self):
        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            self.previous_overrides
        )

    def set_user(self, user_id, role):
        user = SimpleNamespace(
            id=user_id,
            role=SimpleNamespace(code=role),
        )

        app.dependency_overrides[
            get_current_user
        ] = lambda: user

    def assert_access_denied(self):
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)

                self.assertEqual(
                    response.status_code,
                    404,
                    response.text,
                )

                self.assertEqual(
                    response.json()["detail"],
                    "Academic profile not found",
                )

    def test_guest_cannot_read_academic_data(self):
        for endpoint in ENDPOINTS:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)

                self.assertIn(
                    response.status_code,
                    (401, 403),
                )

        self.mock_profile_lookup.assert_not_called()

    def test_other_candidate_cannot_read_academic_data(self):
        self.set_user(2, "CANDIDATE")
        self.assert_access_denied()

    def test_reviewer_cannot_read_generic_academic_data(self):
        self.set_user(2, "REVIEWER")
        self.assert_access_denied()

    def test_institution_admin_cannot_read_other_profile(self):
        self.set_user(2, "INSTITUTION_ADMIN")
        self.assert_access_denied()

    def test_nonexistent_profile_returns_404(self):
        self.set_user(OWNER_ID, "CANDIDATE")

        self.mock_profile_lookup.return_value = None

        self.assert_access_denied()

    def test_owner_can_read_own_profile(self):
        self.set_user(OWNER_ID, "CANDIDATE")

        response = self.client.get("/profiles/10")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], PROFILE_ID)
        self.assertEqual(response.json()["user_id"], OWNER_ID)

    def test_super_admin_can_read_other_profile(self):
        self.set_user(2, "SUPER_ADMIN")

        response = self.client.get("/profiles/10")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], PROFILE_ID)

    def test_owner_can_read_own_degree_list(self):
        self.set_user(OWNER_ID, "CANDIDATE")

        with patch(
            "app.degrees.router.get_degrees_by_profile_id",
            return_value=[],
        ) as service:

            response = self.client.get(
                "/degrees/profile/10"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        service.assert_called_once_with(
            self.db, PROFILE_ID, 0, 20
        )

    def test_super_admin_can_read_degree_list(self):
        self.set_user(2, "SUPER_ADMIN")

        with patch(
            "app.degrees.router.get_degrees_by_profile_id",
            return_value=[],
        ):

            response = self.client.get(
                "/degrees/profile/10"
            )

        self.assertEqual(response.status_code, 200)

    def test_denied_request_does_not_read_degree_list(self):
        self.set_user(2, "CANDIDATE")

        with patch(
            "app.degrees.router.get_degrees_by_profile_id"
        ) as service:

            response = self.client.get(
                "/degrees/profile/10"
            )

        self.assertEqual(response.status_code, 404)
        service.assert_not_called()

    def test_owner_can_read_all_academic_lists(self):
        self.set_user(OWNER_ID, "CANDIDATE")

        cases = [
            (
                "/publications/profile/10",
                "app.publications.router.get_publications_by_profile_id",
            ),
            (
                "/research-projects/profile/10",
                "app.research_projects.router.get_research_projects_by_profile_id",
            ),
            (
                "/teaching-experience/profile/10",
                "app.teaching_experience.router.get_teaching_experience_by_profile_id",
            ),
        ]

        for endpoint, target in cases:
            with self.subTest(endpoint=endpoint):
                with patch(target, return_value=[]) as service:
                    response = self.client.get(endpoint)

                    self.assertEqual(
                        response.status_code,
                        200,
                        response.text,
                    )

                    self.assertEqual(response.json(), [])

                    service.assert_called_once_with(
                        self.db, PROFILE_ID, 0, 20
                    )

    def test_super_admin_can_read_all_academic_lists(self):
        self.set_user(2, "SUPER_ADMIN")

        cases = [
            (
                "/publications/profile/10",
                "app.publications.router.get_publications_by_profile_id",
            ),
            (
                "/research-projects/profile/10",
                "app.research_projects.router.get_research_projects_by_profile_id",
            ),
            (
                "/teaching-experience/profile/10",
                "app.teaching_experience.router.get_teaching_experience_by_profile_id",
            ),
        ]

        for endpoint, target in cases:
            with self.subTest(endpoint=endpoint):
                with patch(target, return_value=[]) as service:
                    response = self.client.get(endpoint)

                    self.assertEqual(
                        response.status_code,
                        200,
                        response.text,
                    )

                    self.assertEqual(response.json(), [])

                    service.assert_called_once_with(
                        self.db, PROFILE_ID, 0, 20
                    )

    def test_denied_requests_do_not_execute_academic_services(self):
        self.set_user(2, "CANDIDATE")

        cases = [
            (
                "/degrees/profile/10",
                "app.degrees.router.get_degrees_by_profile_id",
            ),
            (
                "/publications/profile/10",
                "app.publications.router.get_publications_by_profile_id",
            ),
            (
                "/research-projects/profile/10",
                "app.research_projects.router.get_research_projects_by_profile_id",
            ),
            (
                "/teaching-experience/profile/10",
                "app.teaching_experience.router.get_teaching_experience_by_profile_id",
            ),
            (
                "/metrics/profile/10",
                "app.metrics.router.get_profile_metrics",
            ),
            (
                "/summaries/profile/10",
                "app.summaries.router.get_research_summary_by_profile_id",
            ),
        ]

        for endpoint, target in cases:
            with self.subTest(endpoint=endpoint):
                with patch(target) as service:
                    response = self.client.get(endpoint)

                    self.assertEqual(
                        response.status_code,
                        404,
                        response.text,
                    )

                    service.assert_not_called()

    def test_authorized_users_can_read_individual_records(self):

        cases = [
            (
                "/publications/20",
                "app.publications.router.get_publication_by_id",
                {
                    "id": 20,
                    "profile_id": PROFILE_ID,
                    "title": "Test publication",
                },
            ),
            (
                "/research-projects/20",
                "app.research_projects.router.get_research_project_by_id",
                {
                    "id": 20,
                    "profile_id": PROFILE_ID,
                    "title": "Test research project",
                },
            ),
            (
                "/teaching-experience/20",
                "app.teaching_experience.router.get_teaching_experience_by_id",
                {
                    "id": 20,
                    "profile_id": PROFILE_ID,
                    "course_title": "Test academic course",
                },
            ),
        ]

        users = [
            (OWNER_ID, "CANDIDATE"),
            (2, "SUPER_ADMIN"),
        ]

        for user_id, role in users:

            self.set_user(user_id, role)

            for endpoint, target, payload in cases:

                with self.subTest(role=role, endpoint=endpoint):

                    with patch(
                        target,
                        return_value=SimpleNamespace(**payload),
                    ) as service:

                        response = self.client.get(endpoint)

                        self.assertEqual(
                            response.status_code,
                            200,
                            response.text,
                        )

                        self.assertEqual(
                            response.json()["id"],
                            20,
                        )

                        self.assertEqual(
                            response.json()["profile_id"],
                            PROFILE_ID,
                        )

                        service.assert_called_once_with(
                            self.db, 20
                        )

    def test_authorized_users_can_read_metrics(self):

        metrics = {
            "profile_id": PROFILE_ID,
            "total_publications": 5,
            "total_citations": 50,
            "average_citations": 10.0,
            "h_index": 3,
        }

        users = [
            (OWNER_ID, "CANDIDATE"),
            (2, "SUPER_ADMIN"),
        ]

        for user_id, role in users:

            with self.subTest(role=role):

                self.set_user(user_id, role)

                with patch(
                    "app.metrics.router.get_profile_metrics",
                    return_value=metrics,
                ) as service:

                    response = self.client.get(
                        "/metrics/profile/10"
                    )

                    self.assertEqual(
                        response.status_code,
                        200,
                        response.text,
                    )

                    self.assertEqual(
                        response.json(),
                        metrics,
                    )

                    service.assert_called_once_with(
                        self.db, PROFILE_ID
                    )

    def test_authorized_users_can_read_research_summary(self):

        summary = {
            "profile": {
                "id": PROFILE_ID,
                "user_id": OWNER_ID,
            },
            "metrics": {
                "profile_id": PROFILE_ID,
                "total_publications": 0,
                "total_citations": 0,
                "average_citations": 0.0,
                "h_index": 0,
            },
            "degrees": [],
            "publications": [],
            "research_projects": [],
            "teaching_experience": [],
        }

        users = [
            (OWNER_ID, "CANDIDATE"),
            (2, "SUPER_ADMIN"),
        ]

        for user_id, role in users:

            with self.subTest(role=role):

                self.set_user(user_id, role)

                with patch(
                    "app.summaries.router.get_research_summary_by_profile_id",
                    return_value=summary,
                ) as service:

                    response = self.client.get(
                        "/summaries/profile/10"
                    )

                    self.assertEqual(
                        response.status_code,
                        200,
                        response.text,
                    )

                    self.assertEqual(
                        response.json(),
                        summary,
                    )

                    service.assert_called_once_with(
                        self.db, PROFILE_ID
                    )

    def test_other_candidate_cannot_delete_academic_records(self):

        self.set_user(2, "CANDIDATE")

        own_profile = SimpleNamespace(
            id=99,
            user_id=2,
        )

        cases = [
            (
                "/degrees/20",
                "app.degrees.router",
                "get_degree_by_id",
                "delete_degree",
            ),
            (
                "/publications/20",
                "app.publications.router",
                "get_publication_by_id",
                "delete_publication",
            ),
            (
                "/research-projects/20",
                "app.research_projects.router",
                "get_research_project_by_id",
                "delete_research_project",
            ),
            (
                "/teaching-experience/20",
                "app.teaching_experience.router",
                "get_teaching_experience_by_id",
                "delete_teaching_experience",
            ),
        ]

        for endpoint, module, lookup, delete in cases:

            with self.subTest(endpoint=endpoint):

                with (
                    patch(
                        f"{module}.get_profile_by_user_id",
                        return_value=own_profile,
                    ),
                    patch(
                        f"{module}.{lookup}",
                        return_value=self.record,
                    ),
                    patch(
                        f"{module}.{delete}"
                    ) as delete_service,
                ):

                    response = self.client.delete(endpoint)

                    self.assertEqual(
                        response.status_code,
                        403,
                        response.text,
                    )

                    delete_service.assert_not_called()

        self.db.delete.assert_not_called()
        self.db.commit.assert_not_called()

    def test_other_candidate_cannot_update_academic_records(self):

        self.set_user(2, "CANDIDATE")

        own_profile = SimpleNamespace(
            id=99,
            user_id=2,
        )

        cases = [
            (
                "/publications/20",
                "app.publications.router",
                "get_publication_by_id",
                "update_publication",
                {"title": "Unauthorized change"},
            ),
            (
                "/research-projects/20",
                "app.research_projects.router",
                "get_research_project_by_id",
                "update_research_project",
                {"title": "Unauthorized change"},
            ),
            (
                "/teaching-experience/20",
                "app.teaching_experience.router",
                "get_teaching_experience_by_id",
                "update_teaching_experience",
                {"course_title": "Unauthorized change"},
            ),
        ]

        for endpoint, module, lookup, update, payload in cases:

            with self.subTest(endpoint=endpoint):

                with (
                    patch(
                        f"{module}.get_profile_by_user_id",
                        return_value=own_profile,
                    ),
                    patch(
                        f"{module}.{lookup}",
                        return_value=self.record,
                    ),
                    patch(
                        f"{module}.{update}"
                    ) as update_service,
                ):

                    response = self.client.put(
                        endpoint,
                        json=payload,
                    )

                    self.assertEqual(
                        response.status_code,
                        403,
                        response.text,
                    )

                    update_service.assert_not_called()

        self.db.commit.assert_not_called()

    def test_ownership_fields_cannot_be_reassigned(self):

        from app.profiles.schemas import (
            AcademicProfileCreate,
            AcademicProfileUpdate,
        )
        from app.degrees.schemas import DegreeCreate
        from app.publications.schemas import (
            PublicationCreate,
            PublicationUpdate,
        )
        from app.research_projects.schemas import (
            ResearchProjectCreate,
            ResearchProjectUpdate,
        )
        from app.teaching_experience.schemas import (
            TeachingExperienceCreate,
            TeachingExperienceUpdate,
        )

        schemas = [
            AcademicProfileCreate,
            AcademicProfileUpdate,
            DegreeCreate,
            PublicationCreate,
            PublicationUpdate,
            ResearchProjectCreate,
            ResearchProjectUpdate,
            TeachingExperienceCreate,
            TeachingExperienceUpdate,
        ]

        for schema in schemas:

            with self.subTest(schema=schema.__name__):

                self.assertNotIn(
                    "user_id",
                    schema.model_fields,
                )

                self.assertNotIn(
                    "profile_id",
                    schema.model_fields,
                )

                self.assertNotIn(
                    "id",
                    schema.model_fields,
                )

if __name__ == "__main__":
    unittest.main()
