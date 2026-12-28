import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch


class TestProfileReview(unittest.TestCase):
    def setUp(self):
        self.st = MagicMock()
        self.st.session_state = {}
        with patch.dict(sys.modules, {"streamlit": self.st, "requests": MagicMock()}):
            page = runpy.run_path(str(Path(__file__).resolve().parents[1] / "demo" / "ai_review.py"))
        self.edit = page["profile_editor"]
        self.changes = page["profile_changes"]
        self.payload = dict(biography="Footer", research_areas="Title")
        self.current = dict(id=5, biography=None, research_areas="Existing", specialization="Other")

    def test_keep_by_default(self):
        self.assertEqual(self.changes(self.payload, self.current, {}, {}), {})

    def test_accept_only_selected(self):
        self.assertEqual(self.changes(self.payload, self.current, {"research_areas": "Accept suggestion"}, {}),
                         {"research_areas": "Title"})

    def test_blank_edit(self):
        with self.assertRaises(ValueError):
            self.changes(self.payload, self.current, {"biography": "Edit"}, {"biography": " "})

    def exercise(self, confirmed):
        api = MagicMock()
        api.return_value.status_code = 200
        api.return_value.json.side_effect = [self.current, dict(self.current, biography="Teaching")]
        self.st.checkbox.side_effect = [True, confirmed]
        self.st.selectbox.side_effect = ["Edit", "Reject suggestion"]
        self.st.text_area.return_value = "Teaching"
        self.st.button.return_value = True
        self.edit(api, MagicMock(), 1, self.payload)
        return api

    def test_no_write_without_confirmation(self):
        self.exercise(False).assert_called_once_with("GET", "/profiles/me")

    def test_only_biography_saved(self):
        api = self.exercise(True)
        api.assert_called_with("PUT", "/profiles/me", json={"biography": "Teaching"})
        self.assertEqual(self.payload["biography"], "Footer")
