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
        st.selectbox.side_effect = lambda name, options, index, **kw: options[index]
        st.text_input.side_effect = lambda name, value="", **kw: value
        st.text_area.side_effect = st.text_input.side_effect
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


class TestApprovedC08(unittest.TestCase):
    def setUp(self):
        from s08_review_demo import verify_saved
        self.check = verify_saved
        self.payload = suggestions().model_dump(mode="json")
        self.payload["_candidate_reviews"] = {
            "degrees:0": {"decision": "REJECT"},
            "publications:0": {"decision": "EDIT", "corrected_data": {"publication_year": 2024}},
            "teaching_experience:0": {"decision": "ACCEPT"},
        }
        self.counts = dict(degrees=0, publications=1, research_projects=0, teaching_experience=1)
        self.events = [(9, "RECORD_" + d, {}) for d in ("REJECT", "EDIT", "ACCEPT")]
        self.events.append((9, "FINAL_APPROVAL", dict(status="APPROVED", created_records=self.counts)))
        self.args = [self.payload, [(1, "Coastal data quality", "Synthetic Studies", 2024)],
                     [(2, "Ανάλυση δεδομένων", "Example University", "2024-2025", "Lecturer")],
                     self.counts, self.events, 9, (None, None)]

    def test_repeated_review_allowed(self):
        self.events.insert(2, self.events[1])
        self.assertEqual(self.check(*self.args)[-1], "FINAL_APPROVAL")

    def test_wrong_year(self):
        self.args[1] = [(1, "Coastal data quality", "Synthetic Studies", 2021)]
        with self.assertRaises(SystemExit):
            self.check(*self.args)

    def test_overwritten_original(self):
        self.payload["publications"][0]["publication_year"] = 2024
        with self.assertRaises(SystemExit):
            self.check(*self.args)

    def test_double_approval(self):
        self.events.append(self.events[-1])
        with self.assertRaises(SystemExit):
            self.check(*self.args)

    def test_profile_leak(self):
        self.args[-1] = ("Fictional academic record for software testing only.", None)
        with self.assertRaises(SystemExit):
            self.check(*self.args)


class TestFieldEditor(unittest.TestCase):
    def setUp(self):
        import runpy
        import sys
        from pathlib import Path
        from unittest.mock import MagicMock, patch

        self.st = MagicMock()
        with patch.dict(sys.modules, {"streamlit": self.st, "requests": MagicMock()}):
            self.page = runpy.run_path(str(Path(__file__).resolve().parents[1] / "demo" / "ai_review.py"))
        self.payload = suggestions().model_dump(mode="json")
        self.st.selectbox.side_effect = ["REJECT", "EDIT", "ACCEPT"]
        self.st.text_input.side_effect = lambda name, value="", **kw: "2024" if name == "Publication year" else value
        self.st.text_area.side_effect = self.st.text_input.side_effect

    def test_patch_only_changed_field(self):
        items, invalid = self.page["review_inputs"](self.payload, 1, 1)
        self.assertFalse(invalid)
        self.assertEqual(items[1]["corrected_data"], {"publication_year": 2024})
        self.assertNotIn("corrected_data", items[0])
        self.assertNotIn("corrected_data", items[2])
        self.assertEqual(self.payload["publications"][0]["publication_year"], 2021)
        self.assertFalse(any(c.args[0] in ("Evidence", "Degree type", "Course title")
                             for c in self.st.text_input.call_args_list))

    def test_invalid_year(self):
        self.st.text_input.side_effect = lambda name, value="", **kw: "oops" if name == "Publication year" else value
        self.assertTrue(self.page["review_inputs"](self.payload, 1, 1)[1])

    def test_hours_and_academic_year(self):
        parse = self.page["correction"]
        self.assertEqual(parse("hours_per_week", "0"), 0)
        self.assertEqual(parse("academic_year", "2024-2025"), "2024-2025")
        self.assertIsNone(parse("end_year", ""))

    def test_no_approval_with_unsaved_changes(self):
        from unittest.mock import MagicMock
        self.payload["_candidate_reviews"] = {
            "degrees:0": {"decision": "REJECT"},
            "publications:0": {"decision": "ACCEPT"},
            "teaching_experience:0": {"decision": "ACCEPT"},
        }
        self.st.session_state = {"ai_review_artifact": dict(artifact_id=1, version=2,
                                  status="IN_REVIEW", extraction=self.payload)}
        self.st.button.return_value = self.st.form_submit_button.return_value = False
        api = MagicMock()
        self.page["candidate_ai_review_page"](api, MagicMock())
        api.assert_not_called()
        self.st.checkbox.assert_not_called()


class TestLiveEditorAudit(unittest.TestCase):
    def setUp(self):
        from s08_review_demo import EDITOR_LABEL, verify_reviewed
        self.check = verify_reviewed
        payload = suggestions(EDITOR_LABEL).model_dump(mode="json")
        payload["_candidate_reviews"] = {
            "degrees:0": {"decision": "REJECT"},
            "publications:0": {"decision": "EDIT", "corrected_data": {"publication_year": 2024}},
            "teaching_experience:0": {"decision": "ACCEPT"},
        }
        events = [(7, "RECORD_" + d, {}) for d in ("REJECT", "EDIT", "ACCEPT")]
        self.args = [payload, dict(degrees=0, publications=0, teaching_experience=0,
                                  research_projects=0), events, 7, (None, None), EDITOR_LABEL]

    def test_c16_review(self):
        self.assertEqual(len(self.check(*self.args)), 3)

    def test_wrong_source(self):
        self.args[-1] = LABEL
        with self.assertRaises(SystemExit):
            self.check(*self.args)

    def test_premature_import(self):
        self.args[1]["publications"] = 1
        with self.assertRaises(SystemExit):
            self.check(*self.args)

    def test_unexpected_approval(self):
        self.args[2].append((7, "FINAL_APPROVAL", {}))
        with self.assertRaises(SystemExit):
            self.check(*self.args)

    def test_wrong_reviewer(self):
        self.args[3] = 8
        with self.assertRaises(SystemExit):
            self.check(*self.args)
