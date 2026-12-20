import unittest
from contextlib import ExitStack
from datetime import date, timedelta

from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.core.security import create_access_token


class TestPartialDates(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.position = self.db.execute(text("""
            SELECT position_id FROM evaluation_committees WHERE id=:cid
        """), {"cid": self.fx["committee_id"]}).scalar_one()
        self.url = f"/positions/{self.position}"

    def put(self, url, data, expected, actor="admin_id"):
        token = create_access_token(str(self.fx[actor]))
        response = self.client.put(url, json=data, headers={"Authorization": "Bearer " + token})
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def test_deadline_before_saved_start(self):
        old = self.client.get(self.url).json()
        early = date.fromisoformat(old["application_start_date"]) - timedelta(days=1)
        self.put(self.url, {"application_deadline": early.isoformat()}, 422)
        self.assertEqual(self.client.get(self.url).json(), old)

    def test_start_after_saved_deadline(self):
        old = self.client.get(self.url).json()
        late = date.fromisoformat(old["application_deadline"]) + timedelta(days=1)
        self.put(self.url, {"application_start_date": late.isoformat()}, 422)
        self.assertEqual(self.client.get(self.url).json(), old)
        self.assertIsNone(self.put(self.url, {"application_start_date": None}, 200)["application_start_date"])

    def test_vacancies_cannot_drop_below_confirmed_selections(self):
        self.put(self.url, {"positions_available": 2}, 200)
        result = self.db.execute(text("""
            UPDATE evaluation_results SET decision='SELECTED', decided_by=:admin,
                decided_at=CURRENT_TIMESTAMP WHERE committee_application_id IN (:a,:b)
        """), {"admin": self.fx["admin_id"], "a": self.fx["assignment_id"], "b": self.fx["second_id"]})
        self.assertEqual(result.rowcount, 2)
        self.put(self.url, {"positions_available": 1}, 409)
        self.assertEqual(self.client.get(self.url).json()["positions_available"], 2)

    def test_project_single_date_edits_and_clear(self):
        pid = self.db.execute(text("""
            INSERT INTO research_projects (profile_id, title, start_date, end_date)
            SELECT id, 'Date validation', DATE '2024-01-01', DATE '2024-12-31'
            FROM academic_profiles WHERE user_id=:uid RETURNING id
        """), {"uid": self.fx["candidate_id"]}).scalar_one()
        url = f"/research-projects/{pid}"
        for change in ({"start_date": "2025-01-01"}, {"end_date": "2023-12-31"}):
            self.put(url, change, 422, "candidate_id")
        stored = self.db.execute(text("""
            SELECT start_date, end_date FROM research_projects WHERE id=:pid
        """), {"pid": pid}).one()
        self.assertEqual(tuple(stored), (date(2024, 1, 1), date(2024, 12, 31)))
        ongoing = self.put(url, {"end_date": None}, 200, "candidate_id")
        self.assertIsNone(ongoing["end_date"])
