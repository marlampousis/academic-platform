"""Offline Streamlit form checks. No HTTP, database or SMTP connection."""
import unittest
from unittest.mock import MagicMock

from demo.committee_decision import render_committee_decision
from app.evaluation_results.schemas import EvaluationDecisionUpdate


class TestCommitteeDecisionForm(unittest.TestCase):
    def setUp(self):
        self.st = MagicMock()
        self.api = MagicMock()
        self.error = MagicMock()
        self.api.return_value.status_code = 200
        self.st.selectbox.return_value = "RESERVE"
        self.st.text_input.return_value = "  Πρακτικό 7/2026, θέμα 4  "
        self.st.text_area.return_value = "  "
        self.st.checkbox.return_value = True
        self.st.form_submit_button.return_value = True

    def render(self, committee=7, assignment=31):
        render_committee_decision(self.st, self.api, self.error, committee, assignment)

    def test_reference_and_route_match_backend(self):
        self.render()
        payload = dict(decision="RESERVE", decision_reference="Πρακτικό 7/2026, θέμα 4",
                       final_comment=None)
        self.api.assert_called_once_with(
            "PUT", "/evaluation-committees/7/applications/31/result/decision", json=payload
        )
        EvaluationDecisionUpdate.model_validate(self.api.call_args.kwargs["json"])
        self.st.rerun.assert_called_once()

    def test_invalid_reference_never_sends(self):
        for ref in ("", "   ", "a" * 256, "a\x00b"):
            self.st.text_input.return_value = ref
            self.render()
        self.api.assert_not_called()

    def test_requires_explicit_outcome_confirmation_and_submit(self):
        for field, invalid in (("selectbox", None), ("checkbox", False),
                               ("form_submit_button", False)):
            widget = getattr(self.st, field)
            original = widget.return_value
            widget.return_value = invalid
            self.render()
            widget.return_value = original
        self.api.assert_not_called()

    def test_confirmation_and_reference_scoped_to_assignment_and_committee(self):
        self.st.form_submit_button.return_value = False
        for cid, aid in ((7, 31), (7, 32), (8, 31)):
            self.render(cid, aid)
        for widget in (self.st.checkbox, self.st.text_input, self.st.selectbox, self.st.text_area):
            self.assertEqual(len({c.kwargs["key"] for c in widget.call_args_list}), 3)
        self.api.assert_not_called()

    def test_conflict_shows_error_without_retry(self):
        self.api.return_value.status_code = 409
        self.render()
        self.api.assert_called_once()
        self.error.assert_called_once_with(self.api.return_value)
        self.st.rerun.assert_not_called()
