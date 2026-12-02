
import unittest

from streamlit.testing.v1 import AppTest


UI_SCRIPT = """
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path.cwd() / "demo"))

from committee_review import committee_ai_review_page


class FakeResponse:
    status_code = 200

    def json(self):
        return []


def fake_api_request(method, endpoint, **kwargs):
    assert method == "GET"
    assert endpoint == (
        "/ai/committee/applications/9/matching-reports"
    )
    return FakeResponse()


def fake_display_api_error(response):
    st.error(f"API error: {response.status_code}")


committee_ai_review_page(
    api_request=fake_api_request,
    display_api_error=fake_display_api_error,
    application_id=9,
    assignment_status="COMPLETED",
)
"""

UI_SCRIPT_WITH_REPORT = """
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path.cwd() / "demo"))

from committee_review import committee_ai_review_page


class FakeResponse:
    def __init__(self, data, status_code=200):
        self.data = data
        self.status_code = status_code

    def json(self):
        return self.data


def fake_api_request(method, endpoint, **kwargs):
    base = "/ai/committee/applications/9/matching-reports"

    assert method == "GET", "Unexpected database write"

    if endpoint == base:
        return FakeResponse([
            {
                "artifact_id": 9,
                "status": "REVIEW_REQUIRED",
                "run_id": 10,
            }
        ])

    if endpoint == base + "/9":
        return FakeResponse({
            "artifact_id": 9,
            "run_id": 10,
            "status": "REVIEW_REQUIRED",
            "position_requirements": {
                "position_id": 16,
                "position_title": "Assistant Professor",
                "requirements": [
                    {
                        "requirement_id": "REQ-001",
                        "description": "Doctoral degree",
                        "priority": "REQUIRED",
                        "category": "DEGREE",
                        "source_excerpt": "PhD required",
                    }
                ],
            },
            "matching_draft": {
                "application_id": 9,
                "position_id": 16,
                "profile_id": 1,
                "matches": [
                    {
                        "requirement_id": "REQ-001",
                        "finding": "SUPPORTED",
                        "explanation": "Doctoral degree documented.",
                        "evidence": [],
                        "uncertainty": None,
                    }
                ],
                "summary": "Candidate meets the degree requirement.",
                "requires_human_review": True,
            },
        })

    if endpoint == base + "/9/evidence":
        return FakeResponse({
            "artifact_id": 9,
            "application_id": 9,
            "profile_id": 1,
            "evidence_source": "CURRENT_DATABASE_RECORDS",
            "matches": [],
        })

    if endpoint == base + "/9/reviews":
        return FakeResponse([])

    raise AssertionError(f"Unexpected endpoint: {endpoint}")


def fake_display_api_error(response):
    st.error(f"API error: {response.status_code}")


committee_ai_review_page(
    api_request=fake_api_request,
    display_api_error=fake_display_api_error,
    application_id=9,
    assignment_status="COMPLETED",
)
"""


UI_SCRIPT_SUCCESS = UI_SCRIPT_WITH_REPORT.replace(
    '    assert method == "GET", "Unexpected database write"',
    '''
    if method == "POST":
        assert endpoint == base + "/9/reviews"

        payload = kwargs["json"]

        event = {
            "event_id": 31,
            "artifact_id": 9,
            "reviewer_id": 8,
            "action": payload["action"],
            "comment": payload["comment"],
            "review_scope": (
                "REQUIREMENT"
                if payload["requirement_id"]
                else "FULL_REPORT"
            ),
            "requirement_id": payload["requirement_id"],
            "created_at": "2026-11-29T18:50:00",
        }

        st.session_state["fake_saved_reviews"] = [event]

        return FakeResponse(event, status_code=201)

    assert method == "GET"
'''
).replace(
    '    if endpoint == base + "/9/reviews":\n'
    '        return FakeResponse([])',
    '    if endpoint == base + "/9/reviews":\n'
    '        return FakeResponse(\n'
    '            st.session_state.get("fake_saved_reviews", [])\n'
    '        )'
).replace(
    'assignment_status="COMPLETED"',
    'assignment_status="IN_EVALUATION"',
)

class TestCommitteeReviewUI(unittest.TestCase):

    def test_completed_assignment_without_reports(self):
        at = AppTest.from_string(
            UI_SCRIPT,
            default_timeout=10,
        ).run()

        self.assertEqual(len(at.exception), 0)

        info_messages = [
            element.value
            for element in at.info
        ]

        self.assertTrue(
            any(
                "No saved academic matching reports"
                in message
                for message in info_messages
            )
        )

        # No report means no feedback form.
        self.assertEqual(len(at.button), 0)


    def test_completed_assignment_can_open_saved_report(self):
        at = AppTest.from_string(
            UI_SCRIPT_WITH_REPORT,
            default_timeout=10,
        ).run()

        self.assertEqual(len(at.exception), 0)

        open_buttons = [
            button
            for button in at.button
            if button.label == "Open AI Assessment"
        ]

        self.assertEqual(len(open_buttons), 1)

        at = open_buttons[0].click().run()

        self.assertEqual(len(at.exception), 0)

        headings = [
            element.value
            for element in at.subheader
        ]

        self.assertIn(
            "Academic Matching Report",
            headings,
        )

        self.assertIn(
            "Human Review History",
            headings,
        )

        # A completed assignment must not expose
        # the human review submission form.
        button_labels = [
            button.label
            for button in at.button
        ]

        self.assertNotIn(
            "Save Human Review",
            button_labels,
        )

    def test_active_assignment_displays_feedback_form(self):
        script = UI_SCRIPT_WITH_REPORT.replace(
            'assignment_status="COMPLETED"',
            'assignment_status="IN_EVALUATION"',
        )

        at = AppTest.from_string(
            script,
            default_timeout=10,
        ).run()

        self.assertEqual(len(at.exception), 0)

        at = next(
            button
            for button in at.button
            if button.label == "Open AI Assessment"
        ).click().run()

        self.assertEqual(len(at.exception), 0)

        headings = [
            element.value
            for element in at.subheader
        ]

        self.assertIn(
            "Human Reviewer Feedback",
            headings,
        )

        self.assertIn(
            "Human Review History",
            headings,
        )


    def test_feedback_requires_reviewer_confirmation(self):
        script = UI_SCRIPT_WITH_REPORT.replace(
            'assignment_status="COMPLETED"',
            'assignment_status="IN_EVALUATION"',
        )

        at = AppTest.from_string(
            script,
            default_timeout=10,
        ).run()

        self.assertEqual(len(at.exception), 0)

        # Open the saved AI assessment.
        open_button = next(
            button
            for button in at.button
            if button.label == "Open AI Assessment"
        )

        at = open_button.click().run()

        self.assertEqual(len(at.exception), 0)

        # Submit without checking human confirmation.
        submit_button = next(
            button
            for button in at.button
            if button.label == "Save Human Review"
        )

        at = submit_button.click().run()

        self.assertEqual(len(at.exception), 0)

        warnings = [
            element.value
            for element in at.warning
        ]

        self.assertTrue(
            any(
                "Please confirm your review"
                in message
                for message in warnings
            )
        )


    def test_successful_feedback_appears_in_history(self):
        at = AppTest.from_string(
            UI_SCRIPT_SUCCESS,
            default_timeout=10,
        ).run()

        self.assertEqual(len(at.exception), 0)

        # 1. Open the saved AI assessment.
        open_button = next(
            button for button in at.button
            if button.label == "Open AI Assessment"
        )

        at = open_button.click().run()
        self.assertEqual(len(at.exception), 0)

        # 2. Locate the confirmation checkbox.
        confirmation = next(
            checkbox for checkbox in at.checkbox
            if "independent" in checkbox.label.lower()
        )

        # 3. Set checkbox state WITHOUT rerunning.
        # Both widgets belong to the same Streamlit form.
        confirmation.check()

        # 4. Click submit, then run the app once.
        submit = next(
            button for button in at.button
            if button.label == "Save Human Review"
        )

        submit.click()
        at = at.run()

        self.assertEqual(
            len(at.exception),
            0,
            [str(e) for e in at.exception],
        )

        # 5. Verify the simulated POST actually happened.
        events = at.session_state.get(
            "fake_saved_reviews",
            [],
        )

        self.assertEqual(
            len(events),
            1,
            "The simulated POST did not save a review. "
            f"Warnings: {[w.value for w in at.warning]}; "
            f"Errors: {[e.message for e in at.exception]}",
        )

        self.assertEqual(events[0]["action"], "AGREE")
        self.assertEqual(
            events[0]["review_scope"],
            "FULL_REPORT",
        )

        # 6. Verify that history displays the saved event.
        history_labels = [
            item.label for item in at.get("expander")
        ]

        self.assertTrue(
            any(
                "Review #31" in label
                for label in history_labels
            ),
            history_labels,
        )

if __name__ == "__main__":
    unittest.main()
