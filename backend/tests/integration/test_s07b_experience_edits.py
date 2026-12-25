import unittest
from contextlib import ExitStack

from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture


class TestExperienceEdits(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, _ = stack.enter_context(isolated_api_client())
        self.owner, self.other = [
            {"Authorization": "Bearer " + create_access_token(str(fx[key]))}
            for key in ("candidate_id", "other_id")
        ]

    def create(self, route, data, actor=None):
        response = self.client.post(route + "/", headers=actor or self.owner, json=data)
        self.assertEqual(response.status_code, 201, response.text)
        return route + "/" + str(response.json()["id"])

    def read(self, url):
        response = self.client.get(url, headers=self.owner)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def check_ownership(self, route, data, edit):
        url = self.create(route, data)
        before = self.read(url)
        for headers, expected in (({}, (401, 403)), (self.other, (403,))):
            response = self.client.put(url, headers=headers, json=edit)
            self.assertIn(response.status_code, expected, response.text)
            self.assertEqual(self.read(url), before)
            response = self.client.delete(url, headers=headers)
            self.assertIn(response.status_code, expected, response.text)
            self.assertEqual(self.read(url), before)
        response = self.client.put(url, headers=self.owner, json=edit)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.read(url), {**before, **edit})

    def test_project_ownership(self):
        self.check_ownership("/research-projects", {"title": "Project"}, {"role": "Researcher"})

    def test_teaching_ownership(self):
        self.check_ownership("/teaching-experience", {"course_title": "Course"}, {"semester": "Fall"})

    def test_profile_scoped_project_identifier(self):
        route = "/research-projects"
        first = dict(title="One", project_identifier="ABC")
        self.create(route, first)
        self.create(route, first, self.other)
        changed = dict(title="Changed", project_identifier=" ABC ")
        self.assertEqual(self.client.post(route + "/", headers=self.owner, json=changed).status_code, 400)
        url = self.create(route, dict(title="Two", project_identifier="DEF"))
        old = self.read(url)
        self.assertEqual(self.client.put(url, headers=self.owner, json=changed).status_code, 400)
        self.assertEqual(self.read(url), old)
        self.assertEqual(self.client.put(url, headers=self.owner,
                                         json={"project_identifier": "DEF"}).status_code, 200)

    def test_invalid_edits_are_atomic(self):
        for route, data, change in (
            ("/research-projects", {"title": "Study"}, {"title": "Changed", "funding_amount": "0.001"}),
            ("/teaching-experience", {"course_title": "Course"}, {"semester": "Fall", "hours_per_week": True}),
        ):
            url = self.create(route, data)
            before = self.read(url)
            self.assertEqual(self.client.put(url, headers=self.owner, json=change).status_code, 422)
            self.assertEqual(self.read(url), before)
