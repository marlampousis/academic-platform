import unittest

from app.ai.services.evidence_validation import validate_extraction_evidence
from s08_review_demo import LABEL, SOURCE, suggestions


class TestReviewDemo(unittest.TestCase):
    def test_synthetic_excerpts(self):
        validate_extraction_evidence(suggestions(), cv_text="\n".join(SOURCE), source_id=LABEL)

    def test_deliberate_mistakes(self):
        sample = suggestions()
        self.assertIn("talk", sample.degrees[0].evidence[0].excerpt)
        self.assertEqual(sample.publications[0].publication_year, 2021)
        self.assertIn("2024", sample.publications[0].evidence[0].excerpt)
        self.assertIn(sample.teaching_experience[0].course_title, SOURCE[2])

    def test_saved_summary_and_confirmation(self):
        import runpy
        import sys
        from pathlib import Path
        from unittest.mock import MagicMock, patch

        payload = suggestions().model_dump(mode="json")
        payload["_candidate_reviews"] = {
            "degrees:0": {"decision": "REJECT"},
            "publications:0": {"decision": "EDIT", "corrected_data": {"publication_year": 2024}},
            "teaching_experience:0": {"decision": "ACCEPT"},
        }
        st = MagicMock()
        st.session_state = {"ai_review_artifact": dict(artifact_id=1, version=2,
                            status="IN_REVIEW", extraction=payload)}
        st.checkbox.return_value = st.button.return_value = st.form_submit_button.return_value = False
        with patch.dict(sys.modules, {"streamlit": st, "requests": MagicMock()}):
            page = runpy.run_path(str(Path(__file__).resolve().parents[1] / "demo" / "ai_review.py"))
            api = MagicMock()
            page["candidate_ai_review_page"](api, MagicMock())
            api.assert_not_called()
        rows = st.table.call_args.args[0]
        self.assertEqual(rows[0]["Review result"], "Excluded")
        self.assertIn("2021", rows[1]["Original"])
        self.assertIn("2024", rows[1]["Review result"])
        self.assertEqual(rows[2]["Review result"], "Unchanged")
        self.assertTrue(st.button.call_args.kwargs["disabled"])
        self.assertEqual(st.button.call_args.args[0], "Approve and Save Academic Records")
