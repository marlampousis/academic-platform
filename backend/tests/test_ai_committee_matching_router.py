
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.core.database import get_db
from app.users.router import get_current_user
from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccess,
    CommitteeMatchingAccessDenied,
)

from app.ai.services.matching_retrieval_service import (
    MatchingArtifactNotFound,
    MatchingArtifactInvalid,
)

from datetime import datetime

from app.ai.services.committee_review_validation_service import (
    InvalidCommitteeReviewRequirement,
)

ENDPOINT = "/ai/committee/applications/11/matching-reports"
MODULE = "app.ai.committee_matching_router"


class TestAICommitteeMatchingRouter(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.clear()

    def authenticate(self, user_id=8, role="REVIEWER"):
        user = SimpleNamespace(
            id=user_id,
            role=SimpleNamespace(code=role),
        )
        app.dependency_overrides[get_current_user] = (
            lambda: user
        )

    def test_unauthenticated_request_denied(self):
        response = self.client.get(ENDPOINT)
        self.assertIn(response.status_code, (401, 403))

    def test_candidate_role_denied(self):
        self.authenticate(user_id=5, role="CANDIDATE")

        with patch(
            MODULE + ".authorize_committee_matching_access"
        ) as authorize:
            response = self.client.get(ENDPOINT)

        self.assertEqual(response.status_code, 403)
        authorize.assert_not_called()

    def test_authorized_reviewer_can_list_reports(self):
        self.authenticate()

        access = CommitteeMatchingAccess(
            committee_id=10,
            application_id=11,
            reviewer_id=8,
            assignment_id=25,
            candidate_user_id=5,
            assignment_status="IN_EVALUATION",
            committee_status="ACTIVE",
        )

        reports = [
            {
                "artifact_id": 9,
                "application_id": 11,
                "run_id": 10,
                "status": "REVIEW_REQUIRED",
            }
        ]

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=access,
            ) as authorize,
            patch(
                MODULE + ".list_saved_matching_reports",
                return_value=reports,
            ) as listing,
        ):
            response = self.client.get(ENDPOINT)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), reports)

        authorize.assert_called_once_with(
            self.db,
            application_id=11,
            reviewer_id=8,
            reviewer_role="REVIEWER",
        )

        listing.assert_called_once_with(
            self.db,
            application_id=11,
            owner_user_id=5,
        )

    def test_unassigned_reviewer_denied(self):
        self.authenticate(user_id=9)

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".list_saved_matching_reports"
            ) as listing,
        ):
            response = self.client.get(ENDPOINT)

        self.assertEqual(response.status_code, 404)
        listing.assert_not_called()

    def test_no_saved_reports_returns_empty_list(self):
        self.authenticate()

        access = CommitteeMatchingAccess(
            committee_id=10,
            application_id=11,
            reviewer_id=8,
            assignment_id=25,
            candidate_user_id=5,
            assignment_status="IN_EVALUATION",
            committee_status="ACTIVE",
        )

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=access,
            ),
            patch(
                MODULE + ".list_saved_matching_reports",
                return_value=[],
            ),
        ):
            response = self.client.get(ENDPOINT)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_invalid_application_id_denied(self):
        self.authenticate()

        with patch(
            MODULE + ".authorize_committee_matching_access"
        ) as authorize:
            response = self.client.get(
                "/ai/committee/applications/0/matching-reports"
            )

        self.assertEqual(response.status_code, 422)
        authorize.assert_not_called()


    def make_access(self):
        return CommitteeMatchingAccess(
            committee_id=10,
            application_id=11,
            reviewer_id=8,
            assignment_id=25,
            candidate_user_id=5,
            assignment_status="IN_EVALUATION",
            committee_status="ACTIVE",
        )

    def make_saved_report(self, application_id=11):
        return SimpleNamespace(
            artifact_id=9,
            run_id=10,
            status="REVIEW_REQUIRED",
            requirements=SimpleNamespace(
                model_dump=lambda **kwargs: {
                    "position_id": 18,
                    "requirements": [],
                },
            ),
            matching_draft=SimpleNamespace(
                application_id=application_id,
                model_dump=lambda **kwargs: {
                    "application_id": application_id,
                    "position_id": 18,
                    "profile_id": 2,
                    "matches": [],
                    "requires_human_review": True,
                },
            ),
        )

    def test_reviewer_can_open_assigned_matching_report(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ) as retrieve,
        ):
            response = self.client.get(
                ENDPOINT + "/9"
            )

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        payload = response.json()

        self.assertEqual(payload["artifact_id"], 9)
        self.assertEqual(payload["run_id"], 10)
        self.assertEqual(
            payload["matching_draft"]["application_id"],
            11,
        )
        self.assertTrue(payload["requires_human_review"])

        retrieve.assert_called_once_with(
            self.db,
            artifact_id=9,
            owner_user_id=5,
        )

    def test_other_committee_reviewer_cannot_open_report(self):
        self.authenticate(user_id=9)

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".get_saved_matching_report"
            ) as retrieve,
        ):
            response = self.client.get(
                ENDPOINT + "/9"
            )

        self.assertEqual(response.status_code, 404)
        retrieve.assert_not_called()

    def test_report_from_other_application_is_denied(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(
                    application_id=12
                ),
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/9"
            )

        self.assertEqual(response.status_code, 404)

    def test_missing_matching_report_returns_404(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                side_effect=MatchingArtifactNotFound(),
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/999"
            )

        self.assertEqual(response.status_code, 404)

    def test_invalid_saved_matching_report_returns_409(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                side_effect=MatchingArtifactInvalid(),
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/9"
            )

        self.assertEqual(response.status_code, 409)

    def test_candidate_cannot_open_committee_report(self):
        self.authenticate(user_id=5, role="CANDIDATE")

        with patch(
            MODULE + ".get_saved_matching_report"
        ) as retrieve:
            response = self.client.get(
                ENDPOINT + "/9"
            )

        self.assertEqual(response.status_code, 403)
        retrieve.assert_not_called()

    def test_invalid_report_id_is_rejected(self):
        self.authenticate()

        with patch(
            MODULE + ".authorize_committee_matching_access"
        ) as authorize:
            response = self.client.get(
                ENDPOINT + "/0"
            )

        self.assertEqual(response.status_code, 422)
        authorize.assert_not_called()


    def test_reviewer_can_read_matching_evidence(self):
        self.authenticate()

        evidence = {
            "artifact_id": 9,
            "application_id": 11,
            "profile_id": 2,
            "evidence_source": "CURRENT_DATABASE_RECORDS",
            "matches": [
                {
                    "requirement_id": "REQ-001",
                    "evidence": [
                        {
                            "collection": "degrees",
                            "record_id": 7,
                            "available": True,
                            "title": "PhD in Computer Science",
                            "details": {
                                "institution_name": "University of Edinburgh",
                            },
                        }
                    ],
                }
            ],
        }

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_matching_evidence_details",
                return_value=evidence,
            ) as retrieve,
        ):
            response = self.client.get(
                ENDPOINT + "/9/evidence"
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), evidence)

        retrieve.assert_called_once_with(
            self.db,
            artifact_id=9,
            owner_user_id=5,
        )

    def test_other_committee_cannot_read_evidence(self):
        self.authenticate(user_id=9)

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".get_matching_evidence_details",
            ) as retrieve,
        ):
            response = self.client.get(
                ENDPOINT + "/9/evidence"
            )

        self.assertEqual(response.status_code, 404)
        retrieve.assert_not_called()

    def test_other_application_evidence_is_denied(self):
        self.authenticate()

        evidence = {
            "artifact_id": 9,
            "application_id": 12,
            "profile_id": 4,
            "evidence_source": "CURRENT_DATABASE_RECORDS",
            "matches": [],
        }

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_matching_evidence_details",
                return_value=evidence,
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/9/evidence"
            )

        self.assertEqual(response.status_code, 404)

    def test_candidate_cannot_read_committee_evidence(self):
        self.authenticate(user_id=5, role="CANDIDATE")

        with patch(
            MODULE + ".get_matching_evidence_details"
        ) as retrieve:
            response = self.client.get(
                ENDPOINT + "/9/evidence"
            )

        self.assertEqual(response.status_code, 403)
        retrieve.assert_not_called()

    def test_missing_matching_evidence_returns_404(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_matching_evidence_details",
                side_effect=MatchingArtifactNotFound(),
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/999/evidence"
            )

        self.assertEqual(response.status_code, 404)

    def test_invalid_matching_evidence_returns_409(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_matching_evidence_details",
                side_effect=MatchingArtifactInvalid(),
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/9/evidence"
            )

        self.assertEqual(response.status_code, 409)


    def test_reviewer_can_submit_full_report_review(self):
        self.authenticate()

        event = SimpleNamespace(
            id=31,
            artifact_id=9,
            reviewer_id=8,
            action="AGREE",
            comment="The assessment is supported.",
            created_at=datetime(2026, 11, 28, 12, 0),
        )

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".create_committee_review_event",
                return_value=event,
            ) as save_event,
        ):
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={
                    "action": "AGREE",
                    "comment": "The assessment is supported.",
                },
            )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["event_id"], 31)
        self.assertEqual(response.json()["review_scope"], "FULL_REPORT")
        self.assertIsNone(response.json()["requirement_id"])

        save_event.assert_called_once()
        self.assertEqual(
            save_event.call_args.kwargs["reviewer_id"], 8
        )
        self.db.commit.assert_called_once()

    def test_valid_requirement_disagreement(self):
        self.authenticate()

        event = SimpleNamespace(
            id=32,
            artifact_id=9,
            reviewer_id=8,
            action="DISAGREE",
            comment="The publication evidence is insufficient.",
            created_at=datetime(2026, 11, 28, 12, 5),
        )

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".validate_committee_review_requirement"
            ) as validator,
            patch(
                MODULE + ".create_committee_review_event",
                return_value=event,
            ) as save_event,
        ):
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={
                    "action": "DISAGREE",
                    "requirement_id": "REQ-002",
                    "comment": "The publication evidence is insufficient.",
                },
            )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["review_scope"], "REQUIREMENT")
        self.assertEqual(response.json()["requirement_id"], "REQ-002")
        validator.assert_called_once()
        self.assertEqual(
            save_event.call_args.kwargs["request"].requirement_id,
            "REQ-002",
        )
        self.db.commit.assert_called_once()

    def test_unassigned_reviewer_cannot_submit_review(self):
        self.authenticate(user_id=99)

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".create_committee_review_event"
            ) as save_event,
        ):
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={"action": "AGREE"},
            )

        self.assertEqual(response.status_code, 404)
        save_event.assert_not_called()
        self.db.commit.assert_not_called()

    def test_candidate_cannot_submit_review(self):
        self.authenticate(user_id=5, role="CANDIDATE")

        with patch(
            MODULE + ".create_committee_review_event"
        ) as save_event:
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={"action": "AGREE"},
            )

        self.assertEqual(response.status_code, 403)
        save_event.assert_not_called()

    def test_invalid_requirement_does_not_save(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".validate_committee_review_requirement",
                side_effect=InvalidCommitteeReviewRequirement(
                    "Unknown requirement"
                ),
            ),
            patch(
                MODULE + ".create_committee_review_event"
            ) as save_event,
        ):
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={
                    "action": "AGREE",
                    "requirement_id": "REQ-999",
                },
            )

        self.assertEqual(response.status_code, 422)
        save_event.assert_not_called()
        self.db.commit.assert_not_called()

    def test_disagreement_requires_comment(self):
        self.authenticate()

        with patch(
            MODULE + ".create_committee_review_event"
        ) as save_event:
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={
                    "action": "DISAGREE",
                    "requirement_id": "REQ-002",
                    "comment": "   ",
                },
            )

        self.assertEqual(response.status_code, 422)
        save_event.assert_not_called()

    def test_other_application_report_cannot_be_reviewed(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(
                    application_id=12
                ),
            ),
            patch(
                MODULE + ".create_committee_review_event"
            ) as save_event,
        ):
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={"action": "AGREE"},
            )

        self.assertEqual(response.status_code, 404)
        save_event.assert_not_called()

    def test_database_failure_rolls_back(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".create_committee_review_event",
                side_effect=RuntimeError("Database failure"),
            ),
        ):
            with self.assertLogs(MODULE, level="ERROR") as captured_logs:
                response = self.client.post(
                    ENDPOINT + "/9/reviews",
                    json={"action": "AGREE"},
                )

            self.assertTrue(
                any(
                    "Committee review persistence failed" in message
                    for message in captured_logs.output
                )
            )

        self.assertEqual(response.status_code, 500)
        self.db.rollback.assert_called_once()
        self.db.commit.assert_not_called()


    def test_closed_report_cannot_be_reviewed(self):
        self.authenticate()

        report = self.make_saved_report()
        report.status = "APPROVED"

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=report,
            ),
            patch(
                MODULE + ".create_committee_review_event"
            ) as save_event,
        ):
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={"action": "AGREE"},
            )

        self.assertEqual(response.status_code, 409)
        save_event.assert_not_called()
        self.db.commit.assert_not_called()

    def test_invalid_action_cannot_create_review(self):
        self.authenticate()

        with patch(
            MODULE + ".create_committee_review_event"
        ) as save_event:
            response = self.client.post(
                ENDPOINT + "/9/reviews",
                json={
                    "action": "AUTOMATIC_APPROVAL",
                },
            )

        self.assertEqual(response.status_code, 422)
        save_event.assert_not_called()
        self.db.commit.assert_not_called()


    def test_reviewer_can_read_review_history(self):
        self.authenticate()

        history = [
            {
                "event_id": 31,
                "artifact_id": 9,
                "reviewer_id": 8,
                "action": "DISAGREE",
                "comment": "Publication evidence is insufficient.",
                "review_scope": "REQUIREMENT",
                "requirement_id": "REQ-002",
                "created_at": "2026-11-29T12:00:00",
            },
        ]

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".list_committee_review_history",
                return_value=history,
            ) as listing,
        ):
            response = self.client.get(
                ENDPOINT + "/9/reviews"
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), history)

        listing.assert_called_once_with(
            self.db,
            artifact_id=9,
        )

        self.db.commit.assert_not_called()
        self.db.add.assert_not_called()

    def test_empty_review_history_returns_empty_list(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".list_committee_review_history",
                return_value=[],
            ),
        ):
            response = self.client.get(
                ENDPOINT + "/9/reviews"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_unassigned_reviewer_cannot_read_history(self):
        self.authenticate(user_id=99)

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                side_effect=CommitteeMatchingAccessDenied(),
            ),
            patch(
                MODULE + ".list_committee_review_history",
            ) as listing,
        ):
            response = self.client.get(
                ENDPOINT + "/9/reviews"
            )

        self.assertEqual(response.status_code, 404)
        listing.assert_not_called()

    def test_candidate_cannot_read_review_history(self):
        self.authenticate(
            user_id=5,
            role="CANDIDATE",
        )

        with patch(
            MODULE + ".list_committee_review_history"
        ) as listing:
            response = self.client.get(
                ENDPOINT + "/9/reviews"
            )

        self.assertEqual(response.status_code, 403)
        listing.assert_not_called()

    def test_other_application_history_is_denied(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(
                    application_id=12
                ),
            ),
            patch(
                MODULE + ".list_committee_review_history",
            ) as listing,
        ):
            response = self.client.get(
                ENDPOINT + "/9/reviews"
            )

        self.assertEqual(response.status_code, 404)
        listing.assert_not_called()

    def test_missing_report_history_returns_404(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                side_effect=MatchingArtifactNotFound(),
            ),
            patch(
                MODULE + ".list_committee_review_history",
            ) as listing,
        ):
            response = self.client.get(
                ENDPOINT + "/999/reviews"
            )

        self.assertEqual(response.status_code, 404)
        listing.assert_not_called()

    def test_review_history_database_failure_returns_500(self):
        self.authenticate()

        with (
            patch(
                MODULE + ".authorize_committee_matching_access",
                return_value=self.make_access(),
            ),
            patch(
                MODULE + ".get_saved_matching_report",
                return_value=self.make_saved_report(),
            ),
            patch(
                MODULE + ".list_committee_review_history",
                side_effect=RuntimeError("Database failure"),
            ),
        ):
            with self.assertLogs(
                MODULE,
                level="ERROR",
            ) as captured_logs:
                response = self.client.get(
                    ENDPOINT + "/9/reviews"
                )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(
            response.json()["detail"],
            "Could not retrieve committee review history",
        )

        self.assertTrue(
            any(
                "Could not retrieve committee review history"
                in message
                for message in captured_logs.output
            )
        )

        self.db.commit.assert_not_called()

if __name__ == "__main__":
    unittest.main()
