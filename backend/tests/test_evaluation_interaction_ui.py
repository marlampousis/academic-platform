import unittest

from streamlit.testing.v1 import AppTest


UI_SCRIPT = """
from copy import deepcopy

import streamlit as st

from demo.evaluation_review import committee_evaluation_review_page

APPLICATION_ID = 10
ARTIFACT_ID = 13
BASE = "/ai/committee/applications/10/evaluation-drafts/13"
REPORT_ENDPOINT = "/evaluation-committees/7/applications/6/reports/me"
REPORT_STATUS = "DRAFT"
ASSIGNMENT_STATUS = "IN_EVALUATION"
SAVE_MODE = "SUCCESS"


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return deepcopy(self.payload)


original_section = {
    "criterion_id": 21,
    "criterion_code": "RESEARCH",
    "criterion_name": "Research Experience",
    "assessment": "Original AI assessment.",
    "strengths": [],
    "weaknesses": [],
    "missing_information": ["Independent research documentation."],
    "uncertainty": "Research experience is unverified.",
    "evidence_references": [],
}

original_draft = {
    "application_id": APPLICATION_ID,
    "committee_id": 7,
    "committee_assignment_id": 6,
    "criterion_drafts": [deepcopy(original_section)],
    "overall_summary": "Human review required.",
    "requires_human_review": True,
}

if "fake_backend" not in st.session_state:
    st.session_state["fake_backend"] = {
        "version": 1,
        "reviewed_section": deepcopy(original_section),
        "events": [],
        "requests": [],
    }


def api_request(method, endpoint, json=None, timeout=None):
    backend = st.session_state["fake_backend"]
    backend["requests"].append({
        "method": method,
        "endpoint": endpoint,
        "payload": deepcopy(json),
    })

    if endpoint == REPORT_ENDPOINT:
        return FakeResponse(200, {"status": REPORT_STATUS})

    if method == "POST" and endpoint == BASE + "/edits":
        if SAVE_MODE == "CONFLICT" or json["expected_version"] != backend["version"]:
            return FakeResponse(409, {"detail": "Evaluation draft version conflict."})

        before = deepcopy(backend["reviewed_section"])
        after = deepcopy(before)
        for field in (
            "assessment", "strengths", "weaknesses",
            "missing_information", "uncertainty",
        ):
            after[field] = deepcopy(json[field])

        previous_version = backend["version"]
        backend["version"] += 1
        backend["reviewed_section"] = after
        backend["events"].append({
            "event_id": 48,
            "artifact_id": ARTIFACT_ID,
            "reviewer_id": 3,
            "criterion_id": 21,
            "action": "EDIT_CRITERION",
            "previous_version": previous_version,
            "new_version": backend["version"],
            "reason": json["reason"],
            "before_json": before,
            "after_json": deepcopy(after),
            "created_at": "2026-12-13T12:00:00",
        })
        return FakeResponse(201, {
            "artifact_id": ARTIFACT_ID,
            "new_version": backend["version"],
        })

    common = {
        "artifact_id": ARTIFACT_ID,
        "run_id": 15,
        "application_id": APPLICATION_ID,
        "source_matching_artifact_id": 12,
        "status": "IN_REVIEW" if backend["version"] > 1 else "REVIEW_REQUIRED",
    }

    if endpoint == BASE:
        return FakeResponse(200, {
            **common,
            "version": backend["version"],
            "evaluation_draft": deepcopy(original_draft),
        })

    if endpoint == BASE + "/reviewed":
        draft = deepcopy(original_draft)
        draft["criterion_drafts"] = [deepcopy(backend["reviewed_section"])]
        return FakeResponse(200, {
            **common,
            "original_version": 1,
            "current_version": backend["version"],
            "total_edits": len(backend["events"]),
            "evaluation_draft": draft,
        })

    if endpoint == BASE + "/history":
        return FakeResponse(200, {
            "artifact_id": ARTIFACT_ID,
            "original_version": 1,
            "current_version": backend["version"],
            "total_edits": len(backend["events"]),
            "events": deepcopy(backend["events"]),
        })

    return FakeResponse(404, {"detail": "Unknown test endpoint"})


def display_api_error(response):
    st.error(f"API error {response.status_code}")


committee_evaluation_review_page(
    api_request=api_request,
    display_api_error=display_api_error,
    application_id=APPLICATION_ID,
    assignment_status=ASSIGNMENT_STATUS,
)
"""


class TestEvaluationInteractionUI(unittest.TestCase):
    def start_app(self, *, report_status="DRAFT", assignment_status="IN_EVALUATION",
                  save_mode="SUCCESS"):
        script = UI_SCRIPT.replace(
            'REPORT_STATUS = "DRAFT"', f'REPORT_STATUS = "{report_status}"',
        ).replace(
            'ASSIGNMENT_STATUS = "IN_EVALUATION"',
            f'ASSIGNMENT_STATUS = "{assignment_status}"',
        ).replace(
            'SAVE_MODE = "SUCCESS"', f'SAVE_MODE = "{save_mode}"',
        )
        at = AppTest.from_string(script, default_timeout=10).run()
        self.assertEqual(len(at.exception), 0)
        at.number_input[0].set_value(13)
        self.click_button(at, "Load Evaluation")
        self.assertEqual(len(at.exception), 0)
        return at

    def click_button(self, at, label):
        button = next(button for button in at.button if button.label == label)
        button.click().run()
        self.assertEqual(len(at.exception), 0)
        return at

    def set_text_area(self, at, label, value):
        widget = next(widget for widget in at.text_area if widget.label == label)
        widget.set_value(value)

    def has_save_button(self, at):
        return any(button.label == "Save Human Correction" for button in at.button)

    def post_requests(self, at):
        backend = at.session_state["fake_backend"]
        return [r for r in backend["requests"] if r["method"] == "POST"]

    def prepare_correction(self, at):
        self.set_text_area(at, "Assessment", "Human-reviewed research assessment.")
        self.set_text_area(at, "Reason for correction (required)",
                           "Clarified the available academic evidence.")

    def test_editable_evaluation_shows_form(self):
        at = self.start_app()
        self.assertTrue(self.has_save_button(at))
        self.assertTrue(any("Current review version: 1" in x.value for x in at.caption))
        self.assertEqual(len(self.post_requests(at)), 0)

    def test_submitted_report_hides_edit_form(self):
        at = self.start_app(report_status="SUBMITTED")
        self.assertFalse(self.has_save_button(at))
        self.assertTrue(any("already been submitted" in x.value for x in at.info))
        self.assertEqual(len(self.post_requests(at)), 0)

    def test_completed_assignment_hides_edit_form(self):
        at = self.start_app(assignment_status="COMPLETED")
        self.assertFalse(self.has_save_button(at))
        self.assertTrue(any("not under evaluation" in x.value for x in at.info))

    def test_successful_correction_refreshes_version(self):
        at = self.start_app()
        self.prepare_correction(at)
        self.click_button(at, "Save Human Correction")
        backend = at.session_state["fake_backend"]
        self.assertEqual(backend["version"], 2)
        self.assertEqual(len(backend["events"]), 1)
        self.assertTrue(any("Current review version: 2" in x.value for x in at.caption))
        self.assertTrue(any("Human correction saved" in x.value for x in at.success))
        self.assertEqual(len(self.post_requests(at)), 1)
        self.assertEqual(self.post_requests(at)[0]["payload"]["expected_version"], 1)
        saved = at.session_state["evaluation_view_10"]
        self.assertEqual(saved["original"]["evaluation_draft"]["criterion_drafts"][0]["assessment"],
                         "Original AI assessment.")
        self.assertEqual(saved["reviewed"]["evaluation_draft"]["criterion_drafts"][0]["assessment"],
                         "Human-reviewed research assessment.")

    def test_missing_reason_prevents_api_submission(self):
        at = self.start_app()
        self.set_text_area(at, "Assessment", "Updated assessment.")
        self.click_button(at, "Save Human Correction")
        self.assertGreater(len(at.error), 0)
        self.assertEqual(len(self.post_requests(at)), 0)
        self.assertEqual(at.session_state["fake_backend"]["version"], 1)

    def test_conflict_rejects_correction(self):
        at = self.start_app(save_mode="CONFLICT")
        self.prepare_correction(at)
        self.click_button(at, "Save Human Correction")
        self.assertTrue(any("version has changed" in x.value for x in at.warning))
        self.assertTrue(any("409" in x.value for x in at.error))
        backend = at.session_state["fake_backend"]
        self.assertEqual(backend["version"], 1)
        self.assertEqual(len(backend["events"]), 0)
        self.assertEqual(len(self.post_requests(at)), 1)

    def test_reload_recovers_latest_version(self):
        at = self.start_app()
        backend = at.session_state["fake_backend"]
        before = backend["reviewed_section"].copy()
        after = before.copy()
        after["assessment"] = "Correction committed in another session."
        backend["reviewed_section"] = after
        backend["version"] = 2
        backend["events"].append({
            "event_id": 49,
            "artifact_id": 13,
            "reviewer_id": 3,
            "criterion_id": 21,
            "action": "EDIT_CRITERION",
            "previous_version": 1,
            "new_version": 2,
            "reason": "External session correction.",
            "before_json": before,
            "after_json": after.copy(),
            "created_at": "2026-12-13T12:01:00",
        })
        at.session_state["fake_backend"] = backend
        self.prepare_correction(at)
        self.click_button(at, "Save Human Correction")
        self.assertTrue(any("version has changed" in x.value for x in at.warning))
        self.click_button(at, "Load Evaluation")
        self.assertTrue(any("Current review version: 2" in x.value for x in at.caption))
        assessment = next(widget for widget in at.text_area if widget.label == "Assessment")
        self.assertEqual(assessment.value, "Correction committed in another session.")
        self.assertFalse(any("version has changed" in x.value for x in at.warning))

    def test_successful_edit_displays_audit_history(self):
        at = self.start_app()
        self.prepare_correction(at)
        self.click_button(at, "Save Human Correction")
        self.assertTrue(any("Edit #48" in x.label for x in at.expander))
        history = at.session_state["evaluation_view_10"]["history"]
        self.assertEqual(history["total_edits"], 1)
        event = history["events"][0]
        self.assertEqual(event["previous_version"], 1)
        self.assertEqual(event["new_version"], 2)
        self.assertEqual(event["reason"], "Clarified the available academic evidence.")


if __name__ == "__main__":
    unittest.main()
