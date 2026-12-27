"""HTTP review workflow using PostgreSQL and a mocked requirements provider."""
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from sqlalchemy import text

from app.ai.schemas.matching import PositionRequirements
from app.ai.services.position_requirements_service import PositionRequirementsError
from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestRequirementAPI(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.pid = self.db.execute(text(
            "SELECT position_id FROM applications WHERE id=:id"
        ), {"id": fx["application_id"]}).scalar_one()
        self.url = f"/positions/{self.pid}/requirements"
        self.admin = fx["admin_id"]
        self.headers = self.auth(self.admin)
        self.denied = [self.auth(fx[k]) for k in ("candidate_id", "reviewer_id")]
        self.provider = stack.enter_context(patch(
            "app.academic_positions.requirement_router.create_gemini_requirements_service"
        ))
        self.provider.return_value.extract.return_value = PositionRequirements(
            position_id=self.pid, position_title="Synthetic Research Position",
            requirements=[dict(requirement_id="REQ-001", priority="REQUIRED",
                               category="RESEARCH", description="Research experience",
                               source_excerpt="Research experience")],
        )

    @staticmethod
    def auth(uid):
        return {"Authorization": "Bearer " + create_access_token(str(uid))}

    def draft(self):
        response = self.client.post(self.url + "/extract", headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def approve(self, body):
        return self.client.post(self.url + "/approve", headers=self.headers, json=body)

    def latest(self):
        return self.client.get(self.url + "/latest", headers=self.headers)

    def test_extract_never_approves(self):
        self.assertEqual(self.draft()["expected_version"], 0)
        self.assertEqual(self.latest().status_code, 404)

    def test_review_edit_and_read_back(self):
        body = self.draft()
        body["position_requirements"]["requirements"][0]["priority"] = "DESIRABLE"
        result = self.approve(body)
        self.assertEqual(result.status_code, 201, result.text)
        saved = self.latest().json()
        self.assertEqual(saved, result.json())
        self.assertEqual(saved["position_requirements"], body["position_requirements"])
        self.assertEqual(saved["approved_by"], self.admin)
        self.assertTrue(saved["approved_at"])
        self.assertEqual(saved["version"], 1)

    def test_replay_and_new_review(self):
        body = self.draft()
        self.assertEqual(self.approve(body).status_code, 201)
        self.assertEqual(self.approve(body).status_code, 409)
        self.assertEqual(self.latest().json()["version"], 1)
        fresh = self.draft()
        self.assertEqual(fresh["expected_version"], 1)
        self.assertEqual(self.approve(fresh).json()["version"], 2)

    def test_changed_advert_blocks_write_even_when_quote_survives(self):
        body = self.draft()
        self.db.execute(text("UPDATE academic_positions SET description=description || ' changed' "
                             "WHERE id=:id"), {"id": self.pid})
        self.db.commit()
        self.assertEqual(self.approve(body).status_code, 409)
        self.assertEqual(self.latest().status_code, 404)

    def test_unverified_quote(self):
        body = self.draft()
        body["position_requirements"]["requirements"][0]["source_excerpt"] = "Invented"
        self.assertEqual(self.approve(body).status_code, 422)
        self.assertEqual(self.latest().status_code, 404)

    def test_cannot_supply_approver(self):
        self.assertEqual(self.approve({**self.draft(), "approved_by": 123}).status_code, 422)
        self.assertEqual(self.latest().status_code, 404)

    def test_restricted_routes(self):
        body = self.draft()
        self.provider.reset_mock()
        for headers in [{}, *self.denied]:
            for method, suffix, data in [("POST", "/extract", None), ("GET", "/latest", None),
                                         ("POST", "/approve", body)]:
                response = self.client.request(method, self.url + suffix, headers=headers, json=data)
                self.assertIn(response.status_code, (401, 403), response.text)
        self.provider.assert_not_called()
        self.assertEqual(self.latest().status_code, 404)

    def test_provider_failure_has_no_side_effect(self):
        self.provider.return_value.extract.side_effect = PositionRequirementsError("private detail")
        response = self.client.post(self.url + "/extract", headers=self.headers)
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private detail", response.text)
        self.assertEqual(self.latest().status_code, 404)
