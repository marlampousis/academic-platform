
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.users.router import get_current_user

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccessDenied,
)
from app.ai.services.evaluation_draft_review_context_service import (
    EvaluationDraftReviewContextError,
)
from app.ai.services.evaluation_draft_service import (
    EvaluationDraftGenerationError,
)
from app.ai.services.evaluation_draft_persistence_service import (
    EvaluationDraftPersistenceError,
)
from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftNotFound,
    EvaluationDraftInvalid,
)

MODULE = "app.ai.evaluation_draft_router"
ENDPOINT = "/ai/committee/applications/10/evaluation-drafts"


def make_context():
    return SimpleNamespace(
        authorized=SimpleNamespace(
            validation=SimpleNamespace(
                committee_assignment_id=6,
            ),
        ),
        matching_report=SimpleNamespace(
            artifact_id=12,
        ),
    )


class TestEvaluationDraftRouter(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        app.dependency_overrides[get_db] = lambda: self.db

        self.client = TestClient(app)

        definitions = {
            "build_evaluation_draft_review_context":
                make_context(),
            "start_evaluation_draft_run": 42,
            "complete_evaluation_draft_run": 99,
            "fail_evaluation_draft_run": None,
        }

        self.mocks = {}

        for name, result in definitions.items():
            patcher = patch(
                f"{MODULE}.{name}",
                return_value=result,
            )
            self.mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)

        self.settings_patch = patch(
            f"{MODULE}.settings"
        )
        self.settings = self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

        self.settings.GEMINI_MODEL = "test-gemini"
        self.settings.GOOGLE_API_KEY = "test-key"

        self.service_patch = patch(
            f"{MODULE}.create_evaluation_draft_service"
        )
        self.create_service = self.service_patch.start()
        self.addCleanup(self.service_patch.stop)

        self.draft = Mock()
        self.draft.model_dump.return_value = {
            "application_id": 10,
            "committee_id": 7,
            "committee_assignment_id": 6,
            "criterion_drafts": [],
        }

        self.create_service.return_value.generate.return_value = (
            self.draft
        )

        self.authenticate(3, "REVIEWER")

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def authenticate(self, user_id, role):
        user = SimpleNamespace(
            id=user_id,
            role=SimpleNamespace(code=role),
        )
        app.dependency_overrides[get_current_user] = (
            lambda: user
        )

    def test_authorized_reviewer_generates_draft(self):
        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data["artifact_id"], 99)
        self.assertEqual(data["run_id"], 42)
        self.assertEqual(
            data["source_matching_artifact_id"], 12
        )
        self.assertEqual(
            data["status"], "REVIEW_REQUIRED"
        )

        self.mocks[
            "build_evaluation_draft_review_context"
        ].assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
        )

        self.mocks[
            "complete_evaluation_draft_run"
        ].assert_called_once()

        kwargs = self.mocks[
            "complete_evaluation_draft_run"
        ].call_args.kwargs

        self.assertEqual(kwargs["reviewer_id"], 3)
        self.assertEqual(
            kwargs["committee_assignment_id"], 6
        )
        self.assertEqual(
            kwargs["source_matching_artifact_id"], 12
        )

    def test_candidate_cannot_generate(self):
        self.authenticate(1, "CANDIDATE")

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 403)

        self.mocks[
            "build_evaluation_draft_review_context"
        ].assert_not_called()

    def test_unassigned_reviewer_denied(self):
        self.mocks[
            "build_evaluation_draft_review_context"
        ].side_effect = CommitteeMatchingAccessDenied()

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 404)
        self.mocks[
            "start_evaluation_draft_run"
        ].assert_not_called()

    def test_missing_matching_report(self):
        self.mocks[
            "build_evaluation_draft_review_context"
        ].side_effect = EvaluationDraftReviewContextError(
            "Missing assessment"
        )

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 409)
        self.mocks[
            "start_evaluation_draft_run"
        ].assert_not_called()

    def test_invalid_application_id(self):
        response = self.client.post(
            "/ai/committee/applications/0/evaluation-drafts"
        )

        self.assertEqual(response.status_code, 422)
        self.mocks[
            "start_evaluation_draft_run"
        ].assert_not_called()

    def test_missing_configuration(self):
        self.settings.GOOGLE_API_KEY = None

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 503)
        self.mocks[
            "start_evaluation_draft_run"
        ].assert_not_called()

    def test_generation_failure_records_failed_run(self):
        self.create_service.return_value.generate.side_effect = (
            EvaluationDraftGenerationError(
                "Invalid model response"
            )
        )

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 502)

        self.mocks[
            "fail_evaluation_draft_run"
        ].assert_called_once()

        kwargs = self.mocks[
            "fail_evaluation_draft_run"
        ].call_args.kwargs

        self.assertEqual(kwargs["run_id"], 42)
        self.assertEqual(
            kwargs["error_code"],
            "EVALUATION_GENERATION_ERROR",
        )
        self.mocks[
            "complete_evaluation_draft_run"
        ].assert_not_called()

    def test_persistence_failure_records_failed_run(self):
        self.mocks[
            "complete_evaluation_draft_run"
        ].side_effect = EvaluationDraftPersistenceError(
            "Database failure"
        )

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 500)
        self.mocks[
            "fail_evaluation_draft_run"
        ].assert_called_once()

    def test_audit_initialization_failure(self):
        self.mocks[
            "start_evaluation_draft_run"
        ].side_effect = EvaluationDraftPersistenceError(
            "Cannot create audit"
        )

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 500)
        self.create_service.assert_not_called()

    
    def test_unauthenticated_reviewer_rejected(self):
        # Remove the authentication override entirely.
        app.dependency_overrides.pop(
            get_current_user,
            None,
        )

        response = self.client.post(ENDPOINT)

        self.assertIn(
            response.status_code,
            (401, 403),
        )

        self.mocks[
            "build_evaluation_draft_review_context"
        ].assert_not_called()

        self.mocks[
            "start_evaluation_draft_run"
        ].assert_not_called()

    def test_gemini_initialization_failure_is_audited(self):
        self.create_service.side_effect = RuntimeError(
            "Simulated Gemini initialization failure"
        )

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 502)

        self.mocks[
            "fail_evaluation_draft_run"
        ].assert_called_once()

        self.mocks[
            "complete_evaluation_draft_run"
        ].assert_not_called()

    def test_failure_audit_write_error_returns_500(self):
        self.create_service.return_value.generate.side_effect = (
            EvaluationDraftGenerationError(
                "Invalid Gemini response"
            )
        )

        self.mocks[
            "fail_evaluation_draft_run"
        ].side_effect = EvaluationDraftPersistenceError(
            "Could not update audit status"
        )

        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 500)

        self.mocks[
            "fail_evaluation_draft_run"
        ].assert_called_once()

        self.mocks[
            "complete_evaluation_draft_run"
        ].assert_not_called()

    def test_run_uses_authenticated_reviewer_identity(self):
        response = self.client.post(ENDPOINT)

        self.assertEqual(response.status_code, 200)

        self.mocks[
            "start_evaluation_draft_run"
        ].assert_called_once_with(
            self.db,
            reviewer_id=3,
            model_name="test-gemini",
        )

        kwargs = self.mocks[
            "complete_evaluation_draft_run"
        ].call_args.kwargs

        self.assertEqual(kwargs["reviewer_id"], 3)
        self.assertEqual(kwargs["application_id"], 10)
        self.assertEqual(
            kwargs["source_matching_artifact_id"],
            12,
        )
        self.assertIs(
            kwargs["validation_context"],
            self.mocks[
                "build_evaluation_draft_review_context"
            ].return_value.authorized.validation,
        )
    
    def test_get_saved_evaluation_draft_success(self):
        access = SimpleNamespace(
            application_id=10,
            committee_id=7,
            assignment_id=6,
        )

        saved = SimpleNamespace(
            artifact_id=99,
            run_id=42,
            application_id=10,
            committee_assignment_id=6,
            source_matching_artifact_id=12,
            status="REVIEW_REQUIRED",
            version=1,
            provider="gemini",
            model_name="test-gemini",
            evaluation_draft=self.draft,
        )

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=access,
            ) as authorize,
            patch(
                MODULE + ".get_saved_evaluation_draft",
                return_value=saved,
            ) as retrieve,
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/99"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["artifact_id"], 99
        )
        self.assertEqual(
            response.json()["source_matching_artifact_id"],
            12,
        )

        authorize.assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
            require_write=False,
        )
        retrieve.assert_called_once_with(
            self.db,
            artifact_id=99,
            access=access,
        )

    def test_get_foreign_application_denied(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".get_saved_evaluation_draft"
            ) as retrieve,
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/99"
            )

        self.assertEqual(response.status_code, 404)
        retrieve.assert_not_called()

    def test_get_missing_artifact_returns_404(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=SimpleNamespace(),
            ),
            patch(
                MODULE + ".get_saved_evaluation_draft",
                side_effect=EvaluationDraftNotFound(),
            ),
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/99"
            )

        self.assertEqual(response.status_code, 404)

    def test_get_invalid_artifact_returns_409(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=SimpleNamespace(),
            ),
            patch(
                MODULE + ".get_saved_evaluation_draft",
                side_effect=EvaluationDraftInvalid(
                    "Corrupted artifact"
                ),
            ),
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/99"
            )

        self.assertEqual(response.status_code, 409)

if __name__ == "__main__":
    unittest.main()
