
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

from app.ai.services.evaluation_draft_edit_validation_service import (
    EvaluationDraftVersionConflict,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftNotFound,
)

from app.ai.services.evaluation_draft_version_service import (
    EvaluationDraftHistoryError,
)
from app.ai.services.evaluation_draft_edit_eligibility_service import (
    EvaluationDraftEditLockedError,
)

MODULE = "app.ai.evaluation_draft_router"

ENDPOINT = (
    "/ai/committee/applications/10/"
    "evaluation-drafts/13/edits"
)


def valid_payload():
    return {
        "criterion_id": 21,
        "expected_version": 1,
        "assessment": (
            "The available candidate records do not "
            "contain interview evaluation evidence."
        ),
        "strengths": [],
        "weaknesses": [],
        "missing_information": [
            "Interview assessment documentation."
        ],
        "uncertainty": (
            "Interview performance cannot be assessed "
            "from the available records."
        ),
        "reason": "Corrected unsupported AI wording.",
    }


class TestEvaluationDraftEditRouter(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

        app.dependency_overrides[get_db] = (
            lambda: self.db
        )

        self.client = TestClient(app)

        self.saved_edit = SimpleNamespace(
            event_id=48,
            artifact_id=13,
            reviewer_id=3,
            criterion_id=21,
            previous_version=1,
            new_version=2,
        )

        patcher = patch(
            MODULE + ".save_evaluation_criterion_edit",
            return_value=self.saved_edit,
        )

        self.save_edit = patcher.start()
        self.addCleanup(patcher.stop)

        self.authenticate(
            user_id=3,
            role="REVIEWER",
        )

    def tearDown(self):
        app.dependency_overrides.clear()
        self.client.close()

    def authenticate(self, *, user_id, role):
        user = SimpleNamespace(
            id=user_id,
            role=SimpleNamespace(code=role),
        )

        app.dependency_overrides[get_current_user] = (
            lambda: user
        )

    def test_authorized_reviewer_saves_correction(self):
        response = self.client.post(
            ENDPOINT,
            json=valid_payload(),
        )

        self.assertEqual(response.status_code, 201)

        data = response.json()

        self.assertEqual(data["event_id"], 48)
        self.assertEqual(data["artifact_id"], 13)
        self.assertEqual(data["reviewer_id"], 3)
        self.assertEqual(data["criterion_id"], 21)
        self.assertEqual(data["previous_version"], 1)
        self.assertEqual(data["new_version"], 2)
        self.assertEqual(data["status"], "IN_REVIEW")

        self.save_edit.assert_called_once()

        kwargs = self.save_edit.call_args.kwargs

        self.assertEqual(kwargs["application_id"], 10)
        self.assertEqual(kwargs["artifact_id"], 13)
        self.assertEqual(kwargs["reviewer_id"], 3)
        self.assertEqual(
            kwargs["reviewer_role"],
            "REVIEWER",
        )

        self.assertEqual(
            kwargs["request"].criterion_id,
            21,
        )

    def test_candidate_cannot_edit(self):
        self.authenticate(
            user_id=1,
            role="CANDIDATE",
        )

        response = self.client.post(
            ENDPOINT,
            json=valid_payload(),
        )

        self.assertEqual(response.status_code, 403)
        self.save_edit.assert_not_called()

    def test_unauthorized_reviewer_cannot_edit(self):
        self.save_edit.side_effect = (
            CommitteeMatchingAccessDenied()
        )

        response = self.client.post(
            ENDPOINT,
            json=valid_payload(),
        )

        self.assertEqual(response.status_code, 404)

    def test_stale_version_returns_409(self):
        self.save_edit.side_effect = (
            EvaluationDraftVersionConflict(
                "Stale reviewed version"
            )
        )

        response = self.client.post(
            ENDPOINT,
            json=valid_payload(),
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn(
            "version conflict",
            response.json()["detail"].lower(),
        )

    def test_invalid_request_returns_422(self):
        payload = valid_payload()
        payload["expected_version"] = 0

        response = self.client.post(
            ENDPOINT,
            json=payload,
        )

        self.assertEqual(response.status_code, 422)
        self.save_edit.assert_not_called()

    def test_unexpected_error_returns_500(self):
        self.save_edit.side_effect = RuntimeError(
            "Simulated database failure"
        )

        response = self.client.post(
            ENDPOINT,
            json=valid_payload(),
        )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json()["detail"],
            "Could not save evaluation correction",
        )

    def test_get_reviewed_draft_success(self):
        access = SimpleNamespace(
            application_id=10,
            committee_id=7,
            assignment_id=6,
        )

        original = SimpleNamespace(
            artifact_id=13,
            run_id=15,
            application_id=10,
            source_matching_artifact_id=12,
            status="IN_REVIEW",
        )

        draft = Mock()
        draft.model_dump.return_value = {
            "application_id": 10,
            "committee_id": 7,
            "committee_assignment_id": 6,
            "criterion_drafts": [],
            "overall_summary": "Reviewed evaluation",
            "requires_human_review": True,
        }

        reviewed = SimpleNamespace(
            draft=draft,
            original_version=1,
            current_version=2,
            total_edits=1,
        )

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=access,
            ) as authorize,
            patch(
                MODULE + ".load_reviewed_evaluation_draft",
                return_value=SimpleNamespace(
                    original=original,
                    reviewed=reviewed,
                ),
            ) as load,
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/reviewed"
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data["artifact_id"], 13)
        self.assertEqual(data["current_version"], 2)
        self.assertEqual(data["total_edits"], 1)

        authorize.assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
            require_write=False,
        )

        load.assert_called_once_with(
            self.db,
            artifact_id=13,
            access=access,
        )

    def test_get_reviewed_draft_denies_unauthorized_user(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".load_reviewed_evaluation_draft",
            ) as load,
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/reviewed"
            )

        self.assertEqual(response.status_code, 404)
        load.assert_not_called()

    def test_get_reviewed_draft_rejects_bad_history(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=SimpleNamespace(),
            ),
            patch(
                MODULE + ".load_reviewed_evaluation_draft",
                side_effect=EvaluationDraftHistoryError(
                    "Version mismatch"
                ),
            ),
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/reviewed"
            )

        self.assertEqual(response.status_code, 409)


    def test_get_edit_history_success(self):
        access = SimpleNamespace(
            application_id=10,
            committee_id=7,
            assignment_id=6,
        )

        result = SimpleNamespace(
            artifact_id=13,
            original_version=1,
            current_version=2,
            total_edits=1,
            events=[{
                "event_id": 48,
                "artifact_id": 13,
                "reviewer_id": 3,
                "action": "EDIT_CRITERION",
                "criterion_id": 21,
                "previous_version": 1,
                "new_version": 2,
                "reason": "Corrected unsupported AI wording.",
                "before_json": {
                    "assessment": "No interview records."
                },
                "after_json": {
                    "assessment": (
                        "Interview evidence is unavailable."
                    )
                },
                "created_at": "2026-12-08T15:00:00",
            }],
        )

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=access,
            ) as authorize,
            patch(
                MODULE + ".load_evaluation_draft_edit_history",
                return_value=result,
            ) as history,
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/history"
            )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["artifact_id"], 13)
        self.assertEqual(data["current_version"], 2)
        self.assertEqual(data["total_edits"], 1)
        self.assertEqual(len(data["events"]), 1)

        self.assertEqual(
            data["events"][0]["criterion_id"],
            21,
        )

        authorize.assert_called_once_with(
            self.db,
            application_id=10,
            reviewer_id=3,
            reviewer_role="REVIEWER",
            require_write=False,
        )

        history.assert_called_once_with(
            self.db,
            artifact_id=13,
            access=access,
        )

    def test_get_edit_history_empty(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=SimpleNamespace(),
            ),
            patch(
                MODULE + ".load_evaluation_draft_edit_history",
                return_value=SimpleNamespace(
                    artifact_id=13,
                    original_version=1,
                    current_version=1,
                    total_edits=0,
                    events=[],
                ),
            ),
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/history"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["events"], [])
        self.assertEqual(
            response.json()["current_version"],
            1,
        )

    def test_get_edit_history_denies_unauthorized(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".load_evaluation_draft_edit_history",
            ) as history,
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/history"
            )

        self.assertEqual(response.status_code, 404)
        history.assert_not_called()

    def test_get_edit_history_rejects_bad_history(self):
        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=SimpleNamespace(),
            ),
            patch(
                MODULE + ".load_evaluation_draft_edit_history",
                side_effect=EvaluationDraftHistoryError(
                    "Version mismatch"
                ),
            ),
        ):
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/history"
            )

        self.assertEqual(response.status_code, 409)

    def test_candidate_cannot_read_edit_history(self):
        self.authenticate(
            user_id=1,
            role="CANDIDATE",
        )

        with patch(
            MODULE + ".load_evaluation_draft_edit_history",
        ) as history:
            response = self.client.get(
                "/ai/committee/applications/10/"
                "evaluation-drafts/13/history"
            )

        self.assertEqual(response.status_code, 403)
        history.assert_not_called()

    def test_submitted_report_blocks_edit_endpoint(self):
        self.save_edit.side_effect = (
            EvaluationDraftEditLockedError(
                "Official report already submitted"
            )
        )

        response = self.client.post(
            ENDPOINT,
            json=valid_payload(),
        )

        self.assertEqual(response.status_code, 409)

        self.assertIn(
            "submitted",
            response.json()["detail"].lower(),
        )

        self.save_edit.assert_called_once()

if __name__ == "__main__":
    unittest.main()
